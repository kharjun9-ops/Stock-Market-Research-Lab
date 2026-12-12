import unittest
from unittest.mock import patch
from datetime import datetime, timedelta

from . import forecast as f


class ForecastTests(unittest.TestCase):
    def test_future_prices_do_not_change_past_inputs(self):
        prices = f.np.arange(1., 160.)
        past = f.features(prices)[:-1]
        prices[-1] *= 3
        f.np.testing.assert_array_equal(past, f.features(prices)[:-1])

    def test_holdout_and_target_alignment(self):
        result = f.fit(tuple(100 + i % 2 for i in range(180)))
        self.assertEqual(result["samples"], 159)
        self.assertEqual(result["baseline"], 25)
        self.assertEqual(result["correct"], 50)
        self.assertLess(result["up"], .5)

    def test_intraday_exclusion(self):
        now = datetime(2026, 12, 11, 14, tzinfo=f.market.IST)
        points = [((now - timedelta(days=i)).timestamp(), 100 + i % 2) for i in range(180)]
        with patch.object(f, 'datetime', wraps=datetime) as clock, patch.object(
                f.market, 'history', return_value={'points': points, 'source': 'test'}):
            clock.now.return_value = now
            self.assertEqual(f.predict('TEST')['as_of'], '2026-12-10')

    def test_no_history(self):
        with patch.object(f.market, 'history', return_value={'points': []}):
            self.assertNotIn('up', f.predict('TEST'))
