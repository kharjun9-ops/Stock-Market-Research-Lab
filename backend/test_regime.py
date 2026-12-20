import json
import unittest
from datetime import date, datetime, timedelta
from unittest.mock import patch

from . import forecast, market, regime


class RegimeTests(unittest.TestCase):
    def test_trend_requires_momentum_and_confirmation(self):
        for end, label in [(101, "Bullish"), (99, "Bearish"), (100.9, "Sideways"),
                           (99.1, "Sideways"), (100, "Sideways")]:
            with self.subTest(end=end):
                self.assertEqual(regime.classify([100] * 49 + [end])["label"], label)
        # Recent selloff while the fast average is still above the slow one.
        self.assertEqual(regime.classify([80] * 29 + [100] * 20 + [90])["label"], "Mixed")

    def test_earlier_regimes_and_risk_use_no_later_prices(self):
        days = [(date(2026, 1, 1) + timedelta(days=i)).isoformat() for i in range(120)]
        stock = {day: 100 + i for i, day in enumerate(days)}
        index = {day: (None, None, None, 500 - i, None) for i, day in enumerate(days)}
        before = regime.snapshot(stock, index)
        self.assertEqual(len(before["earlier"]), 59)
        self.assertEqual(before["regime"]["label"], "Bullish")
        self.assertEqual(before["market_regime"]["label"], "Bearish")
        stock[days[-1]] = 50
        del index[days[-1]]
        after = regime.snapshot(stock, index)
        self.assertEqual(before["earlier"], after["earlier"])
        self.assertIsNone(after["market_regime"])
        self.assertEqual(after["level"], "High")
        json.dumps(after, allow_nan=False)

    def test_short_history_preserves_risk_without_guessing_a_regime(self):
        days = {(date(2026, 1, 1) + timedelta(days=i)).isoformat(): 100 for i in range(49)}
        result = regime.snapshot(days, {})
        self.assertIsNone(result["regime"])
        self.assertEqual(result["level"], "Lower")
        self.assertIn("message", regime.snapshot({}, {}))

    def test_partial_close_and_future_index_data_are_excluded(self):
        now = datetime(2026, 12, 11, 14, tzinfo=market.IST)
        points = [((now - timedelta(days=i)).timestamp(), 100) for i in range(1, 61)]
        points.append((now.timestamp(), 50))
        index = {now.date().isoformat(): (50,) * 5}
        with patch.object(forecast, "datetime", wraps=datetime) as clock, \
                patch.object(market, "history", return_value={"points": points, "source": "NSE"}), \
                patch.object(forecast.training_data, "regime_index", return_value=(index, "Yahoo Finance")):
            clock.now.return_value = now
            result = forecast.risk("RELIANCE")
        self.assertEqual(result["as_of"], "2026-12-10")
        self.assertEqual(result["regime"]["label"], "Sideways")
        self.assertEqual(result["drawdown_60_sessions"], 0)
        self.assertIsNone(result["market_regime"])

    def test_regime_uses_upstox_when_yahoo_index_is_missing(self):
        now = datetime(2026, 12, 11, 17, tzinfo=market.IST)
        points = [((now - timedelta(days=i)).timestamp(), 100) for i in range(120)]
        index = {datetime.fromtimestamp(stamp, market.IST).date().isoformat():
                 (None, None, None, 25000, None) for stamp, _ in points}
        with patch.object(forecast, "datetime", wraps=datetime) as clock, \
                patch.object(market, "history", return_value={"points": points}), \
                patch.object(forecast.training_data, "_cache", {}), \
                patch.object(forecast.training_data, "cached", return_value={}), \
                patch.object(forecast.training_data, "download_index_backup", return_value=index) as backup:
            clock.now.return_value = now
            for symbol in ("INFY", "RELIANCE"):
                result = forecast.risk(symbol)
                self.assertEqual(result["market_source"], "Upstox")
                self.assertEqual(result["market_regime"]["label"], "Sideways")
                self.assertTrue(all(row["market_regime"] for row in result["earlier"]))
            backup.assert_called_once_with("2026-12-11")
