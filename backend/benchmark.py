"""Replay both generations over identical next-close dates. No audit writes."""
import argparse
import csv
import sys
from datetime import date, datetime

import numpy as np
import xgboost as xgb
from numpy.lib.stride_tricks import sliding_window_view

from . import forecast, market, training_data


def legacy_scores(closes, start):
    # v1 took roughly 246 sessions, spent 20 on warmup and held out 50.
    prices = closes[start-195:start+50]
    windows = sliding_window_view(prices, 21)
    x = np.column_stack([
        *(windows[:, -1] / windows[:, -k-1] - 1 for k in (1, 5, 20)),
        (np.diff(windows, axis=1) / windows[:, :-1])[:, -10:].std(axis=1),
        windows[:, -1] / windows[:, -20:].mean(axis=1) - 1,
    ])
    y = np.diff(prices[20:]) > 0
    model = xgb.train({"objective": "binary:logistic", "max_depth": 2,
                       "eta": .05, "min_child_weight": 5, "lambda": 3,
                       "seed": 42, "nthread": 1},
                      xgb.DMatrix(x[:175], label=y[:175].astype(int), nthread=1),
                      num_boost_round=40)
    return model.inplace_predict(x[175:])


def compare(symbol, days, bars):
    if len(days) < 600:
        raise ValueError(f"{symbol} has too little extended history for comparison")
    result = forecast.fit(bars)
    closes = np.asarray(bars, dtype=float)[:, 3]
    for i, row in enumerate(result["folds"]):
        start = len(days) - result["tested"] + i * forecast.BLOCK
        stop = start + forecast.BLOCK
        old = legacy_scores(closes, start-1)
        actual = (np.diff(closes[start-1:stop]) > 0).astype(int)
        yield [symbol, days[start], days[stop-1], len(actual), int(((old > .5) == actual).sum()),
               row["correct"], row["baseline"], row["always_up"],
               float(np.mean((old-actual)**2)), row["brier"]]


HEADER = ["symbol", "first_target", "last_target", "calls", "v1_correct", "v2_correct",
          "v2_majority_correct", "always_up_correct", "v1_brier", "v2_brier"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--through", type=date.fromisoformat, default=datetime.now(market.IST).date())
    args = parser.parse_args()
    writer = csv.writer(sys.stdout, lineterminator="\n")
    writer.writerow(HEADER)
    for symbol in market.COMPANIES:
        recent = forecast.completed(market.history(symbol, "1Y"), datetime.now(market.IST))
        recent = {d: p for d, p in recent.items() if d <= args.through.isoformat()}
        if not recent:
            raise ValueError(f"No recent prices for {symbol}")
        days, bars = training_data.inputs(symbol, recent)
        if len(days) < 250 or days[-250] <= "2025-12-08":
            raise ValueError("Comparison overlaps the tuning period")
        writer.writerows(compare(symbol, days, bars))


if __name__ == "__main__":
    main()
