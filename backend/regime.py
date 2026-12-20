"""Descriptive trend and risk statistics for completed trading sessions."""
from bisect import bisect_left

import numpy as np

MIN_MOVE = .01
HISTORY = 60


def classify(prices):
    """Require agreement between momentum, the close and the moving averages."""
    if len(prices) < 50:
        return None
    close = float(prices[-1])
    fast = float(np.mean(prices[-20:]))
    slow = float(np.mean(prices[-50:]))
    move = close / float(prices[-21]) - 1
    if move >= MIN_MOVE and min(close, fast) > slow:
        label = "Bullish"
    elif move <= -MIN_MOVE and max(close, fast) < slow:
        label = "Bearish"
    elif abs(move) < MIN_MOVE:
        label = "Sideways"
    else:
        label = "Mixed"
    return {"label": label, "close": close, "sma20": fast, "sma50": slow, "return_20": move}


def risk_metrics(prices):
    returns = np.diff(prices) / prices[:-1]
    vol = float(returns[-20:].std() * np.sqrt(252))
    downside = float(np.sqrt(np.mean(np.minimum(returns[-60:], 0)**2)) * np.sqrt(252))
    drawdown = float(prices[-1] / np.max(prices[-60:]) - 1)
    if vol >= .45 or drawdown <= -.15:
        level = "High"
    elif vol >= .30 or drawdown <= -.08:
        level = "Elevated"
    elif vol >= .18:
        level = "Moderate"
    else:
        level = "Lower"
    return {"level": level, "annualized_volatility": vol, "downside_volatility": downside,
            "drawdown_60_sessions": drawdown, "observations": len(prices)}


def snapshot(daily, benchmark):
    """Align by IST date. A missing benchmark session must never borrow a later close."""
    if len(daily) < 30:
        return {"message": "Waiting for at least 30 completed daily closes."}
    days = sorted(daily)
    prices = np.array([daily[day] for day in days], dtype=float)
    index_days = sorted(day for day in benchmark if day <= days[-1])
    index = np.array([benchmark[day][3] for day in index_days], dtype=float)
    history = []
    for i in range(max(29, len(days) - HISTORY), len(days)):
        day = days[i]
        j = bisect_left(index_days, day)
        aligned = j < len(index_days) and index_days[j] == day
        history.append({
            "as_of": day,
            "regime": classify(prices[:i+1]),
            "market_regime": classify(index[:j+1]) if aligned else None,
            **risk_metrics(prices[:i+1]),
        })
    return {**history[-1], "earlier": history[:-1], "min_move": MIN_MOVE}
