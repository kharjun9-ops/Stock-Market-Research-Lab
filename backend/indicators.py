"""Daily inputs. Row i describes the information at close i + WARMUP."""
import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

WARMUP = 50
NAMES = ("1-day return", "5-day return", "20-day return", "10-day volatility",
         "Gap to 20-day average", "2-day return", "Gap to 50-day average",
         "14-day RSI", "MACD / price", "Distance from 20-day high",
         "Intraday return", "Overnight gap", "Daily range", "Close in day's range",
         "Volume vs 20-day median", "Nifty 1-day return", "Nifty 5-day return",
         "5-day excess return", "20-day excess return")


def ratio(a, b):
    return np.divide(a, b, out=np.full_like(a, np.nan), where=b != 0)


def ema(prices, period):
    result = prices.copy()
    for i in range(1, len(prices)):
        result[i] = result[i-1] + 2 / (period + 1) * (prices[i] - result[i-1])
    return result


def features(bars):
    # Optional fields remain missing for NSE-only sessions. XGBoost handles NaN.
    opening, high, low, close, volume, index = np.asarray(bars, dtype=float).T
    size = len(close) - WARMUP

    def tail(series):
        return series[-size:]

    def change(prices, period):
        return tail(prices[period:] / prices[:-period] - 1)

    prices = tail(close)
    last20 = tail(sliding_window_view(close, 20))
    moves = tail(sliding_window_view(np.diff(close), 14))
    rsi = ratio(np.maximum(moves, 0).sum(axis=1), np.abs(moves).sum(axis=1))
    previous_volume = tail(sliding_window_view(volume[:-1], 20))
    return np.column_stack([
        change(close, 1), change(close, 5), change(close, 20),
        tail(sliding_window_view(np.diff(close)/close[:-1], 10)).std(axis=1),
        prices / last20.mean(axis=1) - 1, change(close, 2),
        prices / tail(sliding_window_view(close, 50)).mean(axis=1) - 1,
        np.nan_to_num(rsi, nan=.5), tail(ema(close, 12) - ema(close, 26)) / prices,
        prices / last20.max(axis=1) - 1,
        tail(close / opening - 1), tail(opening[1:] / close[:-1] - 1),
        tail((high - low) / close), tail(ratio(close - low, high - low)),
        ratio(tail(volume), np.median(previous_volume, axis=1)) - 1,
        change(index, 1), change(index, 5), change(close, 5) - change(index, 5),
        change(close, 20) - change(index, 20),
    ])
