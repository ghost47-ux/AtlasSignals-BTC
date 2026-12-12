import unittest

import pandas as pd

from trading_engine.market_read import _htf_read


def _row(dir_bias):
    return pd.Series({
        "dir_bias": dir_bias,
        "sp_b4h": 0.0,
        "sp_b1h": 0.0,
        "mkt_mode": "RANGE",
        "mtf_4h_lr_slope_z": 0.0,
        "mtf_1h_lr_slope_z": 0.0,
    })


class MarketReadBiasTest(unittest.TestCase):
    def test_neutral_trend_spine_bias_stays_neutral(self):
        direction, strength, score = _htf_read(_row(0.5))
        self.assertEqual(direction, "NEUTRAL")
        self.assertEqual(strength, 0.0)
        self.assertEqual(score, 0.0)

    def test_trend_spine_bias_keeps_both_directions_symmetric(self):
        long = _htf_read(_row(1.0))
        short = _htf_read(_row(0.0))
        self.assertEqual(long[0], "LONG")
        self.assertEqual(short[0], "SHORT")
        self.assertEqual(long[2], -short[2])


if __name__ == "__main__":
    unittest.main()
