# RIFT Research Lab

RIFT covers the 50 NSE-listed companies in the Nifty 50 constituent file bundled with the project. The React frontend includes the animated landing page, market dashboard, watchlist, news feed and article reader. Python serves the built frontend and refreshes market and news data.

## Run locally

Requires Node.js 20 or later and Python 3.11 or later. On systems that lack the IANA timezone database, install the Python `tzdata` package.

```sh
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
