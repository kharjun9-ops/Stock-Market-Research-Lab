import unittest
from datetime import datetime

from .market import IST, candle_series


class IntradayChartTests(unittest.TestCase):
    def test_grouping_across_sessions(self):
        # Six complete sessions of 15-minute bars, including a weekend gap.
        starts = [int(datetime(2024, 1, day, 9, 15, tzinfo=IST).timestamp())
                  for day in (2, 3, 4, 5, 8, 9)]
        rows = [(start + i * 900, 100 + i, 102 + i, 99 + i, 101 + i)
                for start in starts for i in range(25)]
        rows.append((starts[-1] + 25 * 900, 120, 120, 120, 120))  # Closing tick
        for period, interval, days, count, size in [
            ("5D", "30 min", 5, 13, 2), ("1M", "2 hr", 6, 4, 8)
        ]:
            with self.subTest(period=period):
                series = candle_series("RELIANCE", period, reversed(rows), "Yahoo Finance")
                bars = series["candles"]
                self.assertEqual(series["interval"], interval)
                self.assertEqual(len(bars), days * count)
                for start, first, last in zip(starts[-days:], bars[::count], bars[count-1::count]):
                    self.assertEqual(first, [start, 100, 101 + size, 99, 100 + size])
                    self.assertEqual(last, [start + 24 * 900, 124, 126, 123, 125])
