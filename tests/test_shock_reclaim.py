import unittest

import numpy as np
import pandas as pd

from fast_parity import simulate
from trading_engine.shock_reclaim import build, gate


def _frame(trigger_reclaim=True):
    n = 40
    open_ = np.full(n, 100.0)
    high = np.full(n, 140.0)
    low = np.full(n, 90.0)
    close = np.full(n, 100.0)
    atr = np.full(n, 10.0)

    # Large bearish impulse: 3.5 ATR body and a 4.2 ATR range.
    open_[30], high[30], low[30], close[30] = 120.0, 122.0, 84.0, 85.0
    # Price continues to form a local low, then sweeps it and reclaims with
    # a bullish close and a lower rejection wick.
    open_[31], high[31], low[31], close[31] = 85.0, 90.0, 82.0, 85.0
    if trigger_reclaim:
        open_[32], high[32], low[32], close[32] = 88.0, 100.0, 79.0, 95.0
    else:
        # A lower-wick bullish candle that does not take the prior low.
        # Size alone must not enter.
        open_[32], high[32], low[32], close[32] = 88.0, 105.0, 82.1, 95.0

    return pd.DataFrame({
        "datetime": pd.date_range("2026-12-01", periods=n, freq="15min", tz="UTC"),
        "open": open_, "high": high, "low": low, "close": close, "atr": atr,
    })


class ShockReclaimTest(unittest.TestCase):
    def test_large_shock_needs_reclaim_and_keeps_wick_stop(self):
        df = _frame()
        trade = build(df, 32)

        self.assertIsNotNone(trade)
        self.assertEqual(trade["setup_path"], "SHOCK_RECLAIM")
        self.assertEqual(trade["direction"], "LONG")
        self.assertEqual(trade["shock_size_atr"], 3.5)
        risk = trade["entry_price"] - trade["stop_loss"]
        self.assertAlmostEqual(risk / df["atr"].iloc[32], 1.7, places=2)
        self.assertLess(trade["stop_loss"], df["low"].iloc[32])
        self.assertLessEqual(trade["position_size"], 1.0)

        approved = gate(trade, df, 32)
        self.assertIsNotNone(approved)
        result = simulate(
            32, "LONG", trade["entry_price"], trade["stop_loss"],
            trade["take_profit"], df.high.to_numpy(float),
            df.low.to_numpy(float), df.close.to_numpy(float),
            ledger_window=8, kind="MARKET")
        self.assertEqual(result["outcome"], "TP")
        self.assertAlmostEqual(result["r_multiple"], 1.0, places=2)

    def test_large_shock_without_reclaim_stays_flat(self):
        self.assertIsNone(build(_frame(trigger_reclaim=False), 32))


if __name__ == "__main__":
    unittest.main()
