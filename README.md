# RIFT Research Lab

RIFT covers the 50 NSE-listed companies in the Nifty 50 constituent file bundled with the project. The React frontend includes the animated landing page, market dashboard, watchlist, news feed and article reader. Python serves the built frontend and refreshes market and news data.

## Run locally

Requires Node.js 20 or later and Python 3.11 or later. On systems that lack the IANA timezone database, install the Python `tzdata` package.

```sh
python -m pip install -r requirements.txt
npm ci
npm run build
python -m backend.server
```

Open `http://localhost:3000`. The Python server needs outbound HTTPS access to the data providers. The app uses no API keys. For frontend development, run `python -m backend.server --port 8765` and `npm run dev` in separate terminals.

## Data and analysis

- NSE provides quotes, market status and intraday data. Python checks for quotes every 40 seconds and retains the last successful snapshot through temporary outages. The dashboard shows exchange timestamps in IST and identifies delayed quotes or the latest snapshot.
- NSE supplies intraday and daily chart history. The 5D range shows the last five trading sessions at daily resolution. Yahoo Finance provides fallback history when an NSE chart is unavailable. The chart identifies its provider.
- Daily returns compare the latest quote with the prior close. Relative performance compares percentage-point changes with the Nifty 50 and, if at least two comparable quotes exist, the median return of other tracked stocks in the same sector. Related coverage gives additional context.
- The reader shows the publisher’s headline and RSS excerpt, an outbound article link, and a rule-based assessment of the potential impact on matched stocks. The rules consider explicit earnings, guidance, order, approval, regulatory and brokerage language. The reader reports uncertainty when those signals are absent or mixed.
- The constituent list is a fixed snapshot from NSE Indices. Replace `backend/companies.csv` with the latest official file when the index changes and review the news matching aliases for new symbols.

## Next-session forecast

GET /api/stocks/RELIANCE/forecast fits CPU XGBoost on demand per stock using one year of daily prices. The Docker build targets Linux x86-64 with libgomp. Use Python 3.12 there. Results are reused while the close series stays unchanged. The UI checks every two minutes. Today's price is excluded until 16:00 IST. During trading the target is that session's close relative to the previous completed close.

At least 150 observations are required. Each row uses 1/5/20-session returns, 10-session return volatility and deviation from the 20-session mean. The label is 1 for a strictly higher following close, otherwise 0. The last 50 labels are evaluated chronologically with a frozen earlier model at a 0.5 threshold against the training majority. Then all labeled rows train the forecast. Tree SHAP contributions rank inputs by absolute log-odds effect. Scores between 45% and 55% are displayed as inconclusive. These are uncalibrated model outputs. Missing sessions, corporate actions and short histories can distort results. No news or intraday inputs are used.

Run tests with python -m unittest backend.test_forecast.


## Risk indicators and forecast audit

Market Lab adds historical risk statistics (20-session annualized volatility, 60-session downside volatility and 60-session peak drawdown) and an auditable SQLite record of forecasts, model version, date, close, features, explanation and eventual outcome. Endpoints are `/api/stocks/{symbol}/risk` and `/api/stocks/{symbol}/audit`. Records are unique per symbol, completed session and model version. The next observed daily close settles the prior record.

SQLite defaults to `/tmp/rift-forecast-audit.sqlite3`, which is ephemeral on Render. For durable records, create a Render persistent disk and set `RIFT_AUDIT_DB` to a database path under the mounted disk. Risk thresholds are descriptive heuristics and not validated financial advice. The UI reports observed audit accuracy only after outcomes settle.
