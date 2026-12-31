# Forecast connectors

Add a package under `custom_components/energidataservice/forecasts`. The loader
uses the package name as the provider ID and lists the provider for the regions
in its `REGIONS`. Define `SOURCE_NAME` for the provider label and sensor
attribution, and `DEFAULT_CURRENCY` for its prices.

The connector receives the region handler, shared HTTP client, Home Assistant
time zone, config entry options and integration version. Its
`async_get_forecast()` returns a list of `INTERVAL` values containing spot prices
per MWh before VAT and timezone-aware timestamps, or `None` if no forecast could
be fetched. The integration drops past dates and skips tomorrow when day-ahead
prices are available.

For providers that need credentials, define `config_schema(options)` and
`CONFIG_URL`. Existing Carnot entries use their saved email and API key.

## Carnot

Carnot supports DK1 and DK2. It returns spot price predictions in DKK per MWh from
`https://whale-app-dquqw.ondigitalocean.app/openapi/get_predict`. Requests use the
`apikey` and `username` headers with credentials from [Carnot](https://www.carnot.dk).

## Spotforecast.eu

Spotforecast.eu supports AT, BE, DE, DK1, DK2, EE, FI, FR, LT, LV, NL, PL,
SE3, and SE4. It provides hourly price forecasts in EUR/MWh for up to seven
days, subject to the API key's plan.

Requests to `https://api.spotforecast.eu/v1/forecast` use the `X-API-Key`
header with a key from [Spotforecast.eu](https://spotforecast.eu/en/signup).
The connector keeps the modelled prices and skips published market prices.
[API specification](https://api.spotforecast.eu/v1/openapi.json).
