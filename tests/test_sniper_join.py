import unittest

import numpy as np
import pandas as pd

from trading_engine.sniper_join import sniper_gate, sniper_join


def _frame(trigger_high=106.0):
    n = 48
    # A prior low keeps the test entry inside the allowed 24-bar location.
    open_ = np.full(n, 84.0)
    high = np.full(n, 90.0)
    low = np.full(n, 40.0)
    close = np.full(n, 84.0)
    atr = np.full(n, 10.0)

    # A bearish 3.5-ATR body in a 4.2-ATR range. The wide candle is context,
    # not an entry. The later candle must still retest its body and reject.
    open_[40], high[40], low[40], close[40] = 135.0, 137.0, 95.0, 100.0
    # Follow-through keeps the bearish impulse live before the pullback.
    for j in (41, 42, 43, 44, 45):
        open_[j], high[j], low[j], close[j] = 86.0, 89.0, 80.0, 84.0
    # Rejection bar tests the impulse body and closes back down with an upper
    # wick. Its stop remains under 1 ATR beyond that wick.
    open_[46], high[46], low[46], close[46] = 100.0, trigger_high, 96.0, 97.0
    return pd.DataFrame({
        "datetime": pd.date_range("2026-12-01", periods=n, freq="15min", tz="UTC"),
        "open": open_, "high": high, "low": low, "close": close, "atr": atr,
    })


class SniperJoinTest(unittest.TestCase):
    def test_large_displacement_range_can_join_after_wick_rejection(self):
        df = _frame()
        trade = sniper_join(df, 46)

        self.assertIsNotNone(trade)
        self.assertEqual(trade["direction"], "SHORT")
        self.assertEqual(trade["setup_path"], "SNIPER_JOIN")
        self.assertGreater(trade["displacement_range_atr"], 2.0)
        self.assertLessEqual(
            abs(trade["entry_price"] - trade["stop_loss"])
            / float(df["atr"].iloc[46]),
            1.0,
        )
        self.assertLess(trade["stop_loss"], float(df["high"].iloc[40]) + 1e-9)
        self.assertGreater(trade["stop_loss"], trade["entry_price"])

        gated = sniper_gate(trade, df, 46)
        self.assertIsNotNone(gated)

    def test_large_range_does_not_bypass_wick_stop_risk_limit(self):
        df = _frame(trigger_high=111.0)
        trade = sniper_join(df, 46)

        # The wick-defined stop is too far from the close. The path must stand
        # down; the large impulse is not permission to widen the stop.
        self.assertIsNone(trade)


if __name__ == "__main__":
    unittest.main()
