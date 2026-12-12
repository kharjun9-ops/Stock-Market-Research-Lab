"""Next-session direction from completed daily closes only."""
from datetime import datetime
from functools import lru_cache
from threading import Lock

import numpy as np
import xgboost as xgb

from . import market

FEATURES = ("1-day return", "5-day return", "20-day return",
            "10-day volatility", "Gap to 20-day average")
training = Lock()


def features(prices):
    rows = []
    for i in range(20, len(prices)):
        window = prices[i-20:i+1]
        returns = np.diff(window) / window[:-1]
        rows.append([returns[-1], window[-1]/window[-6]-1, window[-1]/window[0]-1,
                     returns[-10:].std(), window[-1]/window[-20:].mean()-1])
    return np.array(rows)


@lru_cache(maxsize=64)
def fit(closes):
    prices = np.asarray(closes, dtype=float)
    x = features(prices)
    # The last row has no known target. Reserve it for the actual forecast.
    y = (np.diff(prices[20:]) > 0).astype(int)
    split = len(y) - 50
    if len(set(y[:split])) < 2:
        return {"message": "Training data needs both rising and non-rising sessions."}

    def train(n):
        return xgb.train({"objective": "binary:logistic", "max_depth": 2,
                          "eta": 0.05, "min_child_weight": 5, "lambda": 3,
                          "seed": 42, "nthread": 1},
                         xgb.DMatrix(x[:n], label=y[:n], nthread=1), num_boost_round=40)

    validation = train(split).predict(xgb.DMatrix(x[split:-1], nthread=1))
    majority = y[:split].mean() > .5
    model = train(len(y))
    latest = xgb.DMatrix(x[-1:], nthread=1)
    score = float(model.predict(latest)[0])
    contributions = model.predict(latest, pred_contribs=True)[0][:-1]
    return {
        "up": score, "samples": len(y), "tested": len(validation),
        "correct": int(((validation > .5) == y[split:]).sum()),
        "baseline": int((majority == y[split:]).sum()),
        "factors": [{"name": FEATURES[i], "value": float(x[-1, i]),
                     "effect": float(contributions[i])}
                    for i in np.argsort(-abs(contributions))[:3] if contributions[i] != 0],
    }


def predict(symbol):
    history = market.history(symbol, "1Y")
    now = datetime.now(market.IST)
    daily = {}
    for timestamp, price in sorted(history["points"]):
        date = datetime.fromtimestamp(timestamp, market.IST).date()
        if date > now.date() or (date == now.date() and now.hour < 16):
            continue
        if price > 0 and np.isfinite(price):
            daily[date] = price
    if len(daily) < 150:
        return {"message": "Waiting for at least 150 daily closes."}
    last = max(daily)
    quote_time = market.state["stocks"].get(symbol, {}).get("updated_at")
    quote_date = datetime.fromtimestamp(quote_time, market.IST).date() if quote_time else None
    if (now.date() - last).days > 5 or (quote_date and quote_date > last and
            (quote_date < now.date() or now.hour >= 16)):
        return {"message": "Waiting for refreshed daily history."}
    with training:
        result = fit(tuple(daily.values()))
    return {**result, "symbol": symbol, "source": history["source"],
            "as_of": last.isoformat(), "close": daily[last]}
