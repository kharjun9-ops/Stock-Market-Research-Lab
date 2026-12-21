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
- Market Lab displays OHLC candlesticks. 1D uses five-minute Upstox intraday bars. The 5D and 1M views combine historical and intraday data. Yahoo Finance backs up all three views. 5D shows 30-minute candles across five trading sessions. 1M shows two-hour candles. Both use Upstox with Yahoo Finance 15-minute bars grouped by IST session as backup. The final candle can be shorter at the market close. 6M and 1Y combine daily bars by calendar week, including partial weeks. Use the pointer, touch or arrow keys to inspect values. The chart API accepts &style=candles alongside the period. Close-only requests still use NSE with Yahoo Finance as backup.
- Daily returns compare the latest quote with the prior close. Relative performance compares percentage-point changes with the Nifty 50 and, if at least two comparable quotes exist, the median return of other tracked stocks in the same sector. Related coverage gives additional context.
- The reader shows the publisher’s headline and RSS excerpt, an outbound article link, and a rule-based assessment of the potential impact on matched stocks. The rules consider explicit earnings, guidance, order, approval, regulatory and brokerage language. The reader reports uncertainty when those signals are absent or mixed.
- The constituent list is a fixed snapshot from NSE Indices. Replace `backend/companies.csv` with the latest official file when the index changes and review the news matching aliases for new symbols.

## Next-session forecast

`GET /api/stocks/RELIANCE/forecast` fits a separate XGBoost v3 model for each symbol on demand. It estimates whether the next observed trading close is strictly higher than the reference close. During trading, this means today's close relative to the prior session. Only sessions through the latest completed daily price are used. Today's prices are excluded before 16:00 IST.

The forecast combines recent NSE closes with up to five years of daily Yahoo Finance open, high, low, close and volume data and Nifty 50 history. The backend caches extended data for six hours, refreshes on a new completed date and retries missing data after 15 minutes. Confirmed NSE closes take precedence on overlaps, including special sessions. Missing auxiliary fields go to XGBoost as missing values. When only NSE is available the model can work with recent closing prices alone. It requires 150 recent closes. Check the displayed date range and sample count.

The first 50 prices warm up 19 inputs, including multi-day returns, volatility, moving averages, 14-session RSI with simple sums, normalized MACD, intraday range, volume relative to the prior median and Nifty-relative returns. The final feature row has no known label and is reserved for inference. Models refit when the series changes. Scores are shrunk toward 50% and displayed as inconclusive between 45% and 55%. Tree SHAP values explain changes to the scaled log-odds. The dashboard ranks them by absolute effect. Missing inputs can also influence a decision. No news or live intraday quotes enter the model.

### Evaluation

Run `python -m unittest discover` for offline tests. With internet access run `python -m backend.benchmark > comparison.csv` to replay V1 and V3 on the latest five blocks for all 50 symbols without creating audit records. The optional `--through YYYY-MM-DD` caps dates within the available rolling feeds. Providers can revise history and older dates roll out, so reruns may differ. The CPU Docker build targets Linux x86-64.

### XGBoost v3

We compared 16 configurations (four combinations of depth, sampling and L1 penalty at 10, 20, 40 and 80 rounds) on the 250 sessions ending 8 December 2025. The highest directional accuracy was 51.48%. V3 uses 80 depth-two trees, 80% row sampling, 70% column sampling per tree and an L1 penalty of 1. The score multiplier of 0.19 estimates the slope near 50% from the earlier validation margins. It reduces extreme scores. The app keeps one XGBoost predictor per stock.

[The V3 replay](reports/xgboost-v3.csv) uses the same later dates as V2 below. V3 got 6,369 of 12,500 correct (50.95%, Brier 0.24984), up 13 calls from V2. In the final 50 sessions it got 1,236 of 2,500 correct (49.44%), down 10 calls. These dates were previously reviewed for V2. Fresh forward results are needed to establish a reliable gain. Forecast records are separated by model version.

### Previous V2 results

For [the saved comparison](reports/xgboost-v2.csv), we tried four pooled and two per-stock parameter configurations on five earlier 50-session blocks ending 8 December 2025. The selected per-stock model uses 40 depth-two trees, a minimum child weight of 25 on full histories and L2 regularization of 20. A shrinkage estimate of 0.27 from those earlier predictions is applied to the raw margins. It is an approximation, not a guarantee of calibration.

We then froze these settings. The comparison used 50 current constituents and five consecutive blocks from 9 December 2025 to 11 December 2026. Both models refit at the start of each block. V1 uses 175 labeled rows per fit (the prior one-year setup), v2 uses expanding history. Each prediction only uses inputs available by its reference close. The 50% threshold scores every row including weak signals. The majority baseline uses the most common label in each v2 training prefix.

| 12,500 forecasts | V1 | V2 | Training majority | Always higher |
| --- | ---: | ---: | ---: | ---: |
| Correct direction | 50.56% | 50.85% | 49.82% | 49.18% |
| Final 50 sessions | 50.80% | 49.84% | 49.76% | 51.28% |
| Mean squared score error (Brier) | 0.25939 | 0.24990 | | |

A constant 50% score has Brier error 0.25. V2 was more accurate on 27 stocks, tied on one and less accurate on 22. The average gain is small and inconsistent. Stocks share market conditions, current constituents introduce survivorship bias, and missing sessions or corporate actions can distort results. This historical check does not establish trading profitability.

## Regime and risk detection

In Market Lab, choose a company and find **Regime & risk** below its chart. Drag the timeline or use the arrow keys to compare the stock and Nifty 50 across up to 60 completed trading sessions. **Back to latest** restores the current view. The selected date applies to this panel alone.

The stock uses daily NSE closes with a Yahoo Finance fallback. The Nifty 50 uses Yahoo Finance index history with Upstox daily closes filling gaps. For each instrument, the rule uses at least 50 closes available through the displayed date. Today's data is excluded before 16:00 IST. The 20-session return compares the close with the close 20 observations earlier. Both simple moving averages include the displayed close.

| Regime | Rule |
| --- | --- |
| Bullish | Gain of at least 1%, with the close and 20-session average both above the 50-session average |
| Bearish | Loss of at least 1%, with both below the 50-session average |
| Sideways | Absolute 20-session return below 1% |
| Mixed | A move of 1% or more without confirmation from both comparisons |

These descriptive thresholds are independent of XGBoost. A bullish stock can still have high risk. Risk remains available from 30 closes, with shorter windows when necessary. The panel refreshes every two minutes. Missing index dates remain unavailable without substituting another session.

The existing `/api/stocks/{symbol}/risk` endpoint returns stock `regime`, Nifty `market_regime`, existing risk fields and an `earlier` list ordered oldest first. Each regime contains a label, closing price, 20- and 50-session averages and a fractional return. A null regime indicates insufficient or missing data.

## Forecast audit

Market Lab adds historical risk statistics (20-session annualized volatility, 60-session downside volatility and 60-session peak drawdown) and an auditable SQLite record of forecasts, model version, date, close, features, explanation and eventual outcome. Endpoints are `/api/stocks/{symbol}/risk` and `/api/stocks/{symbol}/audit`. Records are unique per symbol, completed session and model version. The next observed daily close settles the prior record.

SQLite defaults to `/tmp/rift-forecast-audit.sqlite3`, which is ephemeral on Render. For durable records, create a Render persistent disk and set `RIFT_AUDIT_DB` to a database path under the mounted disk. Risk thresholds are descriptive heuristics and not validated financial advice. Forecast records remain available through the audit API. Market Lab displays the next-session estimate and its SHAP explanations.
