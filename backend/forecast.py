"""Next-session direction from completed daily closes only."""
from datetime import date, datetime
from functools import lru_cache
from threading import Lock
import sqlite3
import os
import json

import numpy as np
import xgboost as xgb

from . import indicators, market, training_data

training = Lock()
DB_PATH = os.environ.get("RIFT_AUDIT_DB", "/tmp/rift-forecast-audit.sqlite3")
MODEL_VERSION = "xgb-direction-v3"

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



# Fitted on an earlier, separate set of out-of-fold margins. Shrinking the
# log-odds keeps the decision boundary and scales SHAP contributions linearly.
MARGIN_SCALE = .19
BLOCK = 50


def train(x, y):
    params = {
        "objective": "binary:logistic", "base_score": .5, "max_depth": 2,
        "eta": .05, "min_child_weight": min(25, len(y)/16), "lambda": 20,
        "subsample": .8, "colsample_bytree": .7, "alpha": 1,
        "max_bin": 64, "seed": 42, "nthread": 1,
    }
    return xgb.train(params, xgb.DMatrix(x, label=y, nthread=1), num_boost_round=80)


def scores(model, x):
    raw = model.inplace_predict(x, predict_type="margin")
    return 1 / (1 + np.exp(-MARGIN_SCALE * raw))


def evaluate(x, y):
    # All labels in each training prefix are known before the first forecast
    # in that block. Later blocks can train on already completed earlier ones.
    blocks = min(5, max(1, (len(y) - 75) // BLOCK))
    folds = []
    for start in range(len(y) - blocks*BLOCK, len(y), BLOCK):
        observed = y[start:start+BLOCK]
        predicted = scores(train(x[:start], y[:start]), x[start:start+BLOCK])
        majority = y[:start].mean() > .5
        folds.append({
            "correct": int(((predicted > .5) == observed).sum()),
            "baseline": int((majority == observed).sum()),
            "always_up": int(observed.sum()),
            "brier": float(np.mean((predicted - observed)**2)),
        })
    return {
        **{key: sum(row[key] for row in folds) for key in ("correct", "baseline", "always_up")},
        "tested": blocks * BLOCK, "block_size": BLOCK, "folds": folds,
        "brier": sum(f["brier"] for f in folds)/blocks,
    }


@lru_cache(maxsize=64)
def fit(bars):
    x = indicators.features(bars)
    prices = np.asarray(bars, dtype=float)[:, 3]
    y = (np.diff(prices[indicators.WARMUP:]) > 0).astype(int)
    if len(y) < BLOCK + 49 or np.unique(y[:-BLOCK]).size < 2:
        return {"message": "Waiting for more daily history with both rising and non-rising sessions."}
    report = evaluate(x, y)
    model = train(x[:-1], y)
    latest = x[-1:]
    effects = model.predict(xgb.DMatrix(latest, nthread=1), pred_contribs=True)[0] * MARGIN_SCALE
    values = {name: float(v) if np.isfinite(v) else None
              for name, v in zip(indicators.NAMES, latest[0])}
    factors = [{"name": indicators.NAMES[i], "value": values[indicators.NAMES[i]],
                "effect": float(effects[i])}
               for i in np.argsort(-abs(effects[:-1])) if effects[i] != 0]
    return {
        **report, "up": float(scores(model, latest)[0]), "samples": len(y),
        "feature_values": values, "factors": factors, "base_margin": float(effects[-1]),
    }


def completed(history, now):
    daily = {}
    for timestamp, price in sorted(history["points"]):
        day = datetime.fromtimestamp(timestamp, market.IST).date()
        if day > now.date() or (day == now.date() and now.hour < 16):
            continue
        if price and price > 0 and np.isfinite(price):
            daily[day.isoformat()] = price
    return daily


def predict(symbol):
    history = market.history(symbol, "1Y")
    now = datetime.now(market.IST)
    daily = completed(history, now)
    if len(daily) < 150:
        return {"message": "Waiting for at least 150 daily closes."}
    last = max(daily)
    quote_time = market.state["stocks"].get(symbol, {}).get("updated_at")
    quote_date = datetime.fromtimestamp(quote_time, market.IST).date() if quote_time else None
    if (now.date() - date.fromisoformat(last)).days > 5 or (quote_date and quote_date.isoformat() > last and
            (quote_date < now.date() or now.hour >= 16)):
        return {"message": "Waiting for refreshed daily history."}
    days, bars = training_data.inputs(symbol, daily)
    with training:
        result = fit(bars)
    if "up" not in result:
        return result
    source = history["source"]
    if source != "Yahoo Finance" and any(row[0] is not None for row in bars):
        source += " + Yahoo Finance"
    answer = {**result, "symbol": symbol, "source": source,
              "as_of": last, "close": daily[last], "model_version": MODEL_VERSION,
              "history_start": days[0], "test_start": days[-result["tested"]]}
    record(symbol, answer, answer["factors"])
    settle(symbol, list(daily.items()))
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
