import time
import requests
import pandas as pd
from datetime import datetime as dt
from datetime import date, timedelta, timezone
import plotly.graph_objects as go

URL = 'https://history.deribit.com/api/v2/public/get_last_trades_by_currency_and_time'
EPOCH = dt(1970, 1, 1, tzinfo=timezone.utc)
RATE_LIMIT_CODE = 10028  # Deribit's "too_many_requests" error
MAX_ATTEMPTS = 5         # tries per page before giving up on a rate-limited request
EXPIRY_HOUR_UTC = 8      # Deribit options expire at 08:00 UTC on their maturity date

#Time-related functions. Everything is UTC, because that is what Deribit's timestamps are.
def datetime_to_timestamp(moment, end_of_day: bool = False) -> int:
    """Converts a date or datetime object to a Unix timestamp in milliseconds (UTC).

    A plain date becomes the first millisecond of that UTC day, or the last one when
    end_of_day is True. A datetime is used as the exact instant; without tzinfo it is read as UTC.
    """
    if isinstance(moment, dt):
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
    else:
        moment = dt.combine(moment, dt.max.time() if end_of_day else dt.min.time(), tzinfo=timezone.utc)
    # Integer division of timedeltas keeps this exact; going through a float can round 23:59:59.999999 up into the next day.
    return (moment - EPOCH) // timedelta(milliseconds=1)

def timestamp_to_datetime(timestamp):
    """Converts a Unix timestamp in milliseconds to a (naive) UTC datetime object."""
    return (EPOCH + timedelta(milliseconds=timestamp)).replace(tzinfo=None)

#Data gathering
def request_page(session, params) -> dict:
    """Requests one page of trades and returns the "result" part of the response.

    A rate-limit reply is retried with an increasing pause. Any other problem raises an
    error that carries Deribit's own message.
    """
    for attempt in range(MAX_ATTEMPTS):
        if attempt > 0:
            time.sleep(2 ** (attempt - 1))  # wait 1, 2, 4, 8 seconds before the 2nd to 5th try
        response = session.get(URL, params=params, timeout=30)
        try:
            response_data = response.json()
        except ValueError:  # the body is not JSON, e.g. a proxy or gateway error page
            response_data = {}
        error = response_data.get("error")
        if response.status_code == 429 or (error and error.get("code") == RATE_LIMIT_CODE):
            continue
        if error:
            raise RuntimeError(f"Deribit API error: {error}")
        response.raise_for_status()
        return response_data["result"]
    raise RuntimeError(f"Deribit kept rate-limiting the request after {MAX_ATTEMPTS} attempts")

def fetch_trades(currency: str, kind: str, start_timestamp: int, end_timestamp: int, count: int = 10000) -> list:
    """Returns every trade between two millisecond timestamps (both inclusive), oldest first.

    The API returns at most `count` trades per request, so the window is walked page by page.
    """
    params = {
        "currency": currency,
        "kind": kind,
        "count": count,
        "include_old": True,
        "sorting": "asc",  # oldest first. The API's default is newest first, which cannot be paged forward.
        "start_timestamp": start_timestamp,
        "end_timestamp": end_timestamp
    }
    trades = []
    seen_trade_ids = set()

    # Use a session object to make requests to the API endpoint in a loop, paging through results until all data has been retrieved
    with requests.Session() as session:
        while True:
            result = request_page(session, params)
            page = result["trades"]
            for trade in page:
                if trade["trade_id"] not in seen_trade_ids:
                    seen_trade_ids.add(trade["trade_id"])
                    trades.append(trade)
            if len(page) == 0 or not result["has_more"]:
                break
            # Continue from the last timestamp itself rather than one millisecond later: several trades can share
            # a millisecond, and a page may end halfway through such a group. The ones already collected come back
            # again and are skipped through seen_trade_ids.
            last_timestamp = page[-1]["timestamp"]
            if last_timestamp > params["start_timestamp"]:
                params["start_timestamp"] = last_timestamp
            else:
                # A whole page within one millisecond: step past it, otherwise the same page would repeat forever.
                params["start_timestamp"] = last_timestamp + 1
    return trades

class OptionData():

    COLUMNS = ['instrument_name','date_time','price', 'index_price', 'direction', 'amount', 'kind', 'time_to_maturity','strike_price', 'moneyness' ,'option_type', 'iv', 'maturity_date']

    def __init__(self, currency:str, start_date:date, end_date:date):
        """
        OptionData class constructor that initializes currency, start_date and end_date parameters.

        Parameters:
            currency (str): currency code e.g. BTC
            start_date (date): The start of the time range (inclusive). A date means 00:00 UTC on that day;
                a datetime is used as the exact instant (read as UTC when it has no tzinfo).
            end_date (date): The end of the time range (inclusive). A date means the whole of that UTC day;
                a datetime is used as the exact instant.
        """

        self.currency = currency
        self.start_date = start_date
        self.end_date = end_date

        # Validate input arguments
        assert isinstance(currency, str), "currency must be a string"
        assert isinstance(start_date, date), "start_date must be a date or datetime object"
        assert isinstance(end_date, date), "end_date must be a date or datetime object"
        assert datetime_to_timestamp(start_date) <= datetime_to_timestamp(end_date, end_of_day=True), "start_date must be before or equal to end_date"

    def option_data(self) -> pd.DataFrame:
        """
        Retrieves option data from Deribit API within the specified date range and currency.

        Returns:
            pd.DataFrame: DataFrame containing option data, oldest trade first, with all times in UTC.
                It has the columns of OptionData.COLUMNS and no rows if there were no trades.
        """
        option_list = fetch_trades(
            self.currency,
            "option",
            datetime_to_timestamp(self.start_date),
            datetime_to_timestamp(self.end_date, end_of_day=True)
        )
        if len(option_list) == 0:
            return pd.DataFrame(columns=self.COLUMNS)

        option_data = pd.DataFrame(option_list)
        option_data = option_data[["timestamp", "price", "instrument_name", "index_price", "direction", "amount", 'iv']].copy()
        # An instrument name reads UNDERLYING-MATURITY-STRIKE-TYPE, e.g. BTC-27DEC24-100000-C or XRP_USDC-29JAN27-1d2-C
        option_data["kind"] = option_data["instrument_name"].apply(lambda x: str(x).split("-")[0])
        option_data["maturity_date"] = option_data["instrument_name"].apply(lambda x: str(x).split("-")[1])
        option_data["maturity_date"] = option_data["maturity_date"].apply(lambda x: dt.strptime(x, "%d%b%y"))
        # Strikes below 1 or with decimals use "d" as the decimal point: 1d2 is 1.2
        option_data["strike_price"] = option_data["instrument_name"].apply(lambda x: float(str(x).split("-")[2].replace("d", ".")))
        option_data["moneyness"] = option_data["index_price"]/option_data["strike_price"]
        option_data["option_type"] = option_data["instrument_name"].apply(lambda x: str(x).split("-")[3])
        # Coin-settled options (BTC-..., ETH-...) quote their price in the coin, so multiply by the index to get USD.
        # USDC-settled options (BTC_USDC-..., XRP_USDC-...) already quote in USDC and are left as they are.
        usdc_settled = option_data["kind"].str.contains("_")
        option_data["price"] = option_data["price"].where(usdc_settled, (option_data["price"]*option_data["index_price"]).round(2))
        option_data["date_time"] = pd.to_datetime(option_data["timestamp"], unit='ms')
        # Time to maturity in days, counted to the actual expiry moment
        expiry = option_data["maturity_date"] + timedelta(hours=EXPIRY_HOUR_UTC)
        option_data["time_to_maturity"] = ((expiry - option_data["date_time"]).dt.total_seconds()/86400).clip(lower=0).round(4)
        option_data['option_type'] = option_data['option_type'].apply(lambda x: str(x).lower())
        option_data["iv"] = round(option_data["iv"]/100,3)
        option_data.drop(['timestamp'], axis=1, inplace = True)
        return option_data[self.COLUMNS]

#Figures
def select_trades(option_data, start_date = None, end_date = None, underlying = None):
    """
    Returns the trades both figures plot: one underlying, more than a day to maturity, traded between
    start_date and end_date (inclusive, both optional, each a date or a datetime of which the date is used).
    Raises a ValueError with an explanation when there is nothing to plot.
    """
    if len(option_data) == 0:
        raise ValueError("option_data is empty: no trades were found for that currency and period")
    underlyings = sorted(set(option_data["kind"]))
    if underlying is None:
        if len(underlyings) > 1:
            raise ValueError(f"option_data holds several underlyings {underlyings}; pass underlying=... to plot one of them")
        underlying = underlyings[0]
    selected = (option_data["kind"] == underlying) & (option_data["time_to_maturity"] > 1)
    trade_dates = option_data["date_time"].apply(lambda x: x.date())
    if start_date is not None:
        selected = selected & (trade_dates >= (start_date.date() if isinstance(start_date, dt) else start_date))
    if end_date is not None:
        selected = selected & (trade_dates <= (end_date.date() if isinstance(end_date, dt) else end_date))
    option_data = option_data[selected].reset_index(drop = True)
    if len(option_data) == 0:
        raise ValueError(f"No {underlying} trades with more than a day to maturity are left to plot for the chosen dates")
    return option_data

def iv_smile(option_data, start_date = None, end_date = None, underlying = None):
    option_data = select_trades(option_data, start_date, end_date, underlying)
    fig = go.Figure()
    for maturity_date in sorted(set(option_data["maturity_date"])):
        _data = option_data[option_data["maturity_date"] == maturity_date]
        fig.add_trace(go.Scatter(
            x=_data["moneyness"],
            y=_data["iv"],
            text = _data["instrument_name"],
            customdata = _data["time_to_maturity"],
            hovertemplate=
                "<b>%{text}</b><br><br>" +
                "Implied volatility: %{y:.3f}<br>" +
                "Time to maturity: %{customdata:.1f} days <br>" +
                "Moneyness: %{x:.3f}<br>" +
                "<extra></extra>",
            mode='markers',
            marker=dict(
                size=4,
                opacity=0.8
            ),
        name = f"{maturity_date.date()}"))
    fig.update_layout(
        title = f"{option_data['kind'][0]} Volatility Smiles from {min(option_data['date_time']).date()} to {max(option_data['date_time']).date()}",
        title_x=0.5,
        legend_title_text='Maturity dates',
        xaxis_title = "Moneyness",
        yaxis_title = "Implied Volatility",
        template = 'seaborn',
        hoverlabel = dict(
            bgcolor="white",
            font_size=16,
            font_family="Rockwell"))
    return fig

def iv_surface(option_data, start_date = None, end_date = None, underlying = None):
    option_data = select_trades(option_data, start_date, end_date, underlying)
    fig = go.Figure()
    for maturity_date in sorted(set(option_data["maturity_date"])):
        _data = option_data[option_data["maturity_date"] == maturity_date]
        fig.add_trace(go.Scatter3d(
            x=_data["moneyness"],
            y=_data["time_to_maturity"],
            z=_data["iv"],
            text = _data["instrument_name"],
            customdata = _data["date_time"],
            hovertemplate=
                "<b>%{text}</b><br><br>" +
                "Implied volatility: %{z:.3f}<br>" +
                "Time to maturity: %{y:.1f} days <br>" +
                "Moneyness: %{x:.3f}<br>" +
                "Date: %{customdata}<br>"+
                "<extra></extra>",
            mode='markers',
            marker=dict(
                size=4,
                opacity=0.8
            ),
        name = f"{maturity_date.date()}"))
    fig.update_layout(
        title = f"{option_data['kind'][0]} Volatility Surface from {min(option_data['date_time']).date()} to {max(option_data['date_time']).date()}",
        title_x=0.5,
        scene = dict(
            xaxis_title = "Moneyness",
            yaxis_title = "Time to maturity (days)",
            zaxis_title = "Implied Volatility"),
        autosize=False,
        width=1000,
        height=1000,
        template = 'seaborn',
        hoverlabel = dict(
            bgcolor="white",
            font_size=16,
            font_family="Rockwell")
    )

    return fig

if __name__ == "__main__":
    # Example: the BTC smile and surface of the last two days (UTC)
    today = dt.now(timezone.utc).date()
    example = OptionData("BTC", today - timedelta(days=2), today).option_data()
    iv_smile(example).show()
    iv_surface(example).show()
