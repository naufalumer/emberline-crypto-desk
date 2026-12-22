#!/usr/bin/env python3
"""Unit tests for the Emberline strategy logic. Run: python3 test_strategy.py"""

import unittest

from strategy import analyse, gross_fraction, rebalance_delta, target_notionals

FLAT = {sym: [100.0] * 16 for sym in ("BTC-USD", "ETH-USD", "SOL-USD")}


class AnalyseTests(unittest.TestCase):
    def test_flat_market_is_neutral(self):
        view = analyse("BTC-USD", [100.0] * 16)
        self.assertEqual(view.multiplier, 1.0)
        self.assertEqual(view.zscore, 0.0)

    def test_dip_gets_more_weight(self):
        closes = [100.0] * 15 + [98.2]
        view = analyse("BTC-USD", closes)
        self.assertGreater(view.multiplier, 1.0)

    def test_stretched_gets_less_weight(self):
        closes = [100.0] * 15 + [103.0]
        view = analyse("BTC-USD", closes)
        self.assertLess(view.multiplier, 1.0)

    def test_trend_guard_caps_a_slide(self):
        closes = [100.0 - i * 0.4 for i in range(16)]  # steady -6% slide
        view = analyse("BTC-USD", closes)
        self.assertLessEqual(view.multiplier, 0.4)


class GrossTests(unittest.TestCase):
    def test_calm_market_full_gross(self):
        views = [analyse(sym, FLAT[sym]) for sym in FLAT]
        self.assertEqual(gross_fraction(views, 100_000, 100_000), 0.05)

    def test_drawdown_halves_then_floors(self):
        views = [analyse(sym, FLAT[sym]) for sym in FLAT]
        self.assertEqual(gross_fraction(views, 99_840, 100_000), 0.025)
        self.assertEqual(gross_fraction(views, 99_690, 100_000), 0.008)

    def test_hot_volatility_throttles(self):
        wild = [100.0, 101.5] * 8
        views = [analyse(sym, wild) for sym in FLAT]
        self.assertLess(gross_fraction(views, 100_000, 100_000), 0.05)


class TargetTests(unittest.TestCase):
    def test_targets_respect_weights_and_cap(self):
        targets = target_notionals(FLAT, 100_000, 100_000)
        self.assertAlmostEqual(targets["BTC-USD"], 2500.0)
        self.assertAlmostEqual(targets["ETH-USD"], 1500.0)
        self.assertAlmostEqual(targets["SOL-USD"], 1000.0)

    def test_final_minutes_trim_when_ahead(self):
        ahead = target_notionals(FLAT, 100_100, 100_000, minutes_to_end=10)
        behind = target_notionals(FLAT, 99_950, 100_000, minutes_to_end=10)
        self.assertLess(sum(ahead.values()), sum(behind.values()))


class BandTests(unittest.TestCase):
    def test_small_gap_inside_band(self):
        self.assertEqual(rebalance_delta(2500, 2450, staged=False), 0.0)

    def test_large_gap_trades(self):
        self.assertEqual(rebalance_delta(2500, 1000, staged=False), 1500.0)

    def test_staged_tranche_always_trades(self):
        self.assertAlmostEqual(rebalance_delta(833, 0, staged=True), 833.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
