"""Next-session direction from completed daily closes only."""
from datetime import datetime
from functools import lru_cache
from threading import Lock
import sqlite3
import os
import json
import hashlib

import numpy as np
import xgboost as xgb

from . import market

FEATURES = ("1-day return", "5-day return", "20-day return",
            "10-day volatility", "Gap to 20-day average")
training = Lock()
DB_PATH = os.environ.get("RIFT_AUDIT_DB", "/tmp/rift-forecast-audit.sqlite3")
MODEL_VERSION = "xgb-direction-v1"

def audit_connection():
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.execute("""CREATE TABLE IF NOT EXISTS forecasts (
      id INTEGER PRIMARY KEY, symbol TEXT, as_of TEXT, created_at TEXT,
      model_version TEXT, close REAL, probability REAL, features TEXT,
      explanation TEXT, actual_close REAL, actual_up INTEGER,
      UNIQUE(symbol, as_of, model_version))""")
    return con

def record(symbol, result, factors):
    with audit_connection() as con:
        con.execute("INSERT OR IGNORE INTO forecasts(symbol,as_of,created_at,model_version,close,probability,features,explanation) VALUES(?,?,?,?,?,?,?,?)",
                    (symbol, result["as_of"], datetime.now(market.IST).isoformat(), MODEL_VERSION,
                     result["close"], result["up"], json.dumps(result["feature_values"], sort_keys=True), json.dumps(factors, sort_keys=True)))

def history(symbol, limit=30):
    with audit_connection() as con:
        rows=con.execute("SELECT id,as_of,created_at,model_version,close,probability,features,explanation,actual_close,actual_up FROM forecasts WHERE symbol=? ORDER BY id DESC LIMIT ?",(symbol,limit)).fetchall()
    fields=("id","as_of","created_at","model_version","close","probability","features","explanation","actual_close","actual_up")
    return [dict(zip(fields,row)) for row in rows]

def settle(symbol, closes):
    with audit_connection() as con:
        rows=con.execute("SELECT id,as_of,close FROM forecasts WHERE symbol=? AND actual_up IS NULL",(symbol,)).fetchall()
        for row_id, as_of, close in rows:
            next_close=next((price for day,price in closes if day > as_of),None)
            if next_close is not None:
                con.execute("UPDATE forecasts SET actual_close=?,actual_up=? WHERE id=?",(next_close,int(next_close>close),row_id))



def features(prices):
    prices = np.asarray(prices, dtype=float)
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
    answer = {**result, "symbol": symbol, "source": history["source"],
              "as_of": last.isoformat(), "close": daily[last], "model_version": MODEL_VERSION,
              "feature_values": dict(zip(FEATURES, [float(v) for v in features(tuple(daily.values()))[-1]]))}
    if "up" in answer:
        record(symbol, answer, answer["factors"])
        settle(symbol, [(day.isoformat(), price) for day, price in daily.items()])
    return answer


def risk(symbol):
    history_data = market.history(symbol, "1Y")
    points = sorted(history_data.get("points", []))
    prices = np.asarray([p for _, p in points if p and p > 0], dtype=float)
    if len(prices) < 30:
        return {"message": "Need at least 30 daily prices to assess risk."}
    returns=np.diff(prices)/prices[:-1]
    vol=float(returns[-20:].std()*np.sqrt(252))
    downside=float(np.sqrt(np.mean(np.minimum(returns[-60:],0)**2))*np.sqrt(252))
    drawdown=float(prices[-1]/np.max(prices[-60:])-1)
    level="High" if vol >= .45 or drawdown <= -.15 else "Elevated" if vol >= .30 or drawdown <= -.08 else "Moderate" if vol >= .18 else "Lower"
    return {"symbol":symbol,"level":level,"annualized_volatility":vol,"downside_volatility":downside,
            "drawdown_60_sessions":drawdown,"observations":len(prices),"source":history_data.get("source"),
            "as_of":datetime.fromtimestamp(points[-1][0],market.IST).date().isoformat(),
            "method":"20-session annualized volatility, 60-session downside volatility and drawdown"}
