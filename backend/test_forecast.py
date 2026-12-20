import json
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

import numpy as np
from . import forecast as f, indicators, training_data


def bars(prices):
    return tuple((p, p + 1, p - 1, p, 1000, 20000) for p in prices)


class ForecastTests(unittest.TestCase):
    def test_future_prices_do_not_change_past_inputs(self):
        prices = np.arange(1., 160.)
        past = indicators.features(bars(prices))[:-1]
        prices[-1] *= 3
        np.testing.assert_array_equal(past, indicators.features(bars(prices))[:-1])

    def test_holdout_and_target_alignment(self):
        result = f.fit(bars([100 + i % 2 for i in range(180)]))
        self.assertEqual(result["samples"], 129)
        self.assertEqual(result["baseline"], 25)
        self.assertEqual(result["correct"], 50)
        self.assertLess(result["up"], .5)
        margin = result["base_margin"] + sum(v["effect"] for v in result["factors"])
        self.assertAlmostEqual(result["up"], 1 / (1 + np.exp(-margin)), places=6)

    def test_walk_forward_only_trains_on_previous_labels(self):
        x = np.arange(401).reshape(-1, 1)
        y = np.arange(400) % 2
        with patch.object(f, 'train', wraps=f.train) as train:
            report = f.evaluate(x, y)
        self.assertEqual(report["tested"], 250)
        self.assertEqual([len(c.args[1]) for c in train.call_args_list], [150, 200, 250, 300, 350])
        for call in train.call_args_list:
            np.testing.assert_array_equal(call.args[0][:, 0], np.arange(len(call.args[1])))

    def test_overlap_special_sessions_and_partial_day(self):
        daily = {"2026-11-06": 98, "2026-11-08": 99}
        extended = {"2026-11-05": (100, 100, 100, 100, 0),
                    "2026-11-06": (100, 101, 99, 100, 20),
                    "2026-11-09": (101, 102, 100, 101, 100)}
        days, rows = training_data.merge(daily, extended, {})
        self.assertEqual(days, list(daily))
        self.assertEqual([r[3] for r in rows], [98, 99])
        self.assertIsNone(rows[0][0])

    def test_intraday_exclusion_and_close_only_fallback(self):
        now = datetime(2026, 12, 11, 14, tzinfo=f.market.IST)
        points = [((now - timedelta(days=i)).timestamp(), 100 + i % 2) for i in range(180)]
        with tempfile.TemporaryDirectory() as tmp, patch.object(f, 'DB_PATH', tmp+'/audit.db'), \
                patch.object(f, 'datetime', wraps=datetime) as clock, patch.object(
                    f.market, 'history', return_value={'points': points, 'source': 'NSE'}):
            clock.now.return_value = now
            result = f.predict('TEST')
            self.assertEqual(result['as_of'], '2026-12-10')
            self.assertIsNone(result['feature_values']['Nifty 1-day return'])
            self.assertEqual(f.history('TEST')[0]['model_version'], 'xgb-direction-v3')
            json.dumps(result, allow_nan=False)

    def test_no_history(self):
        with patch.object(f.market, 'history', return_value={'points': []}):
            self.assertNotIn('up', f.predict('TEST'))
