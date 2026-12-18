<a name="readme-top"></a>
<br />

<div align="center">
  <a href="https://github.com/BarendPotijk/visualize_crypto_options/">
    <img src="Images/deribit.png" alt="Logo" width="80" height="80">
  </a>
<h3 align="center">Visualize Crypto Option trades</h3>
  <p align="center">
    A Python script for visualizing cryptocurrency option trades using the Deribit API v2
    <br />
    <a href="https://github.com/BarendPotijk/visualize_crypto_options/"><strong>Explore the docs »</strong></a>
  </p>
</div>

## Introduction ##
The visualize_crypto_options repository provides a Python script for visualizing cryptocurrency (BTC, ETH and USDC-settled) options traded on the Deribit cryptocurrency derivative platform. The script uses the publicly available Deribit API v2.1.1 to gather option trade data and create interactive visualizations using the Plotly library.

## Project details ##
Historical crypto option trades are publicly available in the Deribit API v2.1.1 under https://history.deribit.com/api/v2/public/get_last_trades_by_currency_and_time. The history server does not go back indefinitely: when checked on 18 December 2026, the oldest BTC option trade it returned was from 21 November 2024. A period before that gives an empty result, not an error. For further information and the documentations see https://docs.deribit.com/#public-get_last_trades_by_currency_and_time.

The script provides two functions for visualizing option trade data:

```python
iv_smile(option_data, start_date=None, end_date=None, underlying=None): #displays the implied volatility smile for a given time period.
iv_surface(option_data, start_date=None, end_date=None, underlying=None): #displays the volatility surface of all trades given the specified time period.
```

Both functions plot trades with more than one day to maturity and raise a `ValueError` that says why when there is nothing to plot.

## Getting started ##
To use this script, you will need to have Python 3 and the following libraries installed:

* requests
* pandas
* plotly

To gather and visualize cryptocurrency option data using the script, follow these steps:

  1. Open the script (<a href="https://github.com/BarendPotijk/visualize_crypto_options//blob/main/Option_visualization.py">Option_visualization.py</a>) in your preferred Python editor.
  2. Ensure that the required libraries are installed.
  3. Call OptionData().option_data() to gather option data for the desired time period : <br /> 
     
     ```python
     OptionData(currency, start_date, end_date).option_data() 
     ```
  4. Visualize the gathered option data using one of the two visualization functions, passing in the option data and any desired time filters.

For example:

```python
from datetime import date
from Option_visualization import OptionData, iv_smile, iv_surface

option_data = OptionData("BTC", date(2026, 12, 15), date(2026, 12, 17)).option_data()
iv_smile(option_data).show()
iv_surface(option_data, start_date=date(2026, 12, 16)).show()
```

Running the script itself (`python Option_visualization.py`) shows both figures for the BTC trades of the last two days.
  
## Parameters ##

| Parameter | Required | Type | Enum | Description |
| --- | --- | --- | --- | --- |
| currency | true | string | `BTC`<br /> `ETH` <br /> `USDC`| The currency symbol|
| start_date | true | date or datetime object | | The start of the period (inclusive). A date means 00:00 UTC on that day, a datetime is the exact moment|
| end_date | true | date or datetime object | | The end of the period (inclusive). A date means the whole of that UTC day, a datetime is the exact moment|

The two figure functions take these optional parameters:

| Parameter | Required | Type | Description |
| --- | --- | --- | --- |
| start_date | false | date or datetime object | Only plot trades made on or after this date |
| end_date | false | date or datetime object | Only plot trades made on or before this date |
| underlying | false | string | Which underlying to plot, e.g. `SOL_USDC`. Needed when the data holds more than one, as with currency `USDC` |

## Notes ##

* All times are UTC. A datetime without a time zone is read as UTC, and the `date_time` column of the result is UTC as well.
* Time to maturity is in days and is counted to the expiry moment, 08:00 UTC on the maturity date.
* The currency `USDC` returns the USDC-settled options of several underlyings at once (for example `BTC_USDC`, `ETH_USDC`, `SOL_USDC`, `XRP_USDC`). The underlying is in the column `kind`. Their prices are already in USDC; the prices of BTC and ETH options are converted from the coin to USD.
* The currency `SOL` returns no trades on the history server; SOL options are found under `USDC` as `SOL_USDC`.


## Examples ##
Here are some examples of the visualizations that can be created using the script:

* Implied volatility smiles: 

  The iv_smile function displays the implied volatility smile for a given time period.

  <div align="center">
  
    <a href="https://github.com/BarendPotijk/visualize_crypto_options/blob/main/Images/volatility_smile.png">
      <img src="Images/volatility_smile.png" width="65%", height = "65%">
    </a>
  </div>
  
* Implied volatility surface:

  The iv_surface function displays the volatility surface of all trades given the specified time period.

<div align="center">
  <a href="https://github.com/BarendPotijk/visualize_crypto_options/blob/main/Images/volatility_surface.png">
    <img src="Images/volatility_surface.png" width="65%", height = "65%">
  </a>
</div>

## Contributing ##
If you find a bug or would like to suggest an enhancement, please create an issue or submit a pull request. We welcome any contributions or feedback to make this script more useful and user-friendly for the cryptocurrency community.
