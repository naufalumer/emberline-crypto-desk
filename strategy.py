"""Emberline strategy: a volatility-throttled mean-reversion ladder.

The race is scored by annualized MPPM at gamma = 10 over two 12-hour
splits. That objective punishes variance far harder than it rewards
return, and the venue charges roughly 0.1% taker fee on every fill, so
the desk is built around three ideas:

1. Small gross exposure. Total long exposure is capped between 0.8% and
   5% of equity, split BTC 50% / ETH 30% / SOL 20%. At 5% gross a 2%
   market move is a 0.10% equity move: visible in the score, small in
   the variance term.
2. Dip-weighted ladder. Each asset's target is scaled by where price
   sits against its trailing 16-candle (4h) mean, in standard
   deviations: cheap versus its own recent range gets up to 1.6x its
   base weight, stretched gets as little as 0.25x. A hard trend guard
   stops the ladder from averaging into a genuine slide: if the 4h
   return is worse than -2.5%, the multiplier is capped at 0.4 no
   matter how "cheap" the z-score looks.
3. Volatility throttle and drawdown guard. When 15-minute realized
   volatility runs hot, gross exposure is cut before the variance
   penalty can compound. If equity falls 0.15% below the race start,
   gross is halved; at -0.30% it drops to the 0.8% floor. Protecting
   the left tail matters more at gamma = 10 than chasing the right.

Long only, no leverage, no shorting. Everything here is pure: the bot
feeds in closes and equity, this module returns target notionals.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

ASSETS = ("BTC-USD", "ETH-USD", "SOL-USD")
BASE_WEIGHTS = {"BTC-USD": 0.50, "ETH-USD": 0.30, "SOL-USD": 0.20}

MAX_GROSS = 0.05          # 5% of equity at most, all assets combined
MIN_GROSS = 0.008         # 0.8% floor so the desk stays in the race
LOOKBACK = 16             # 16 x 15m candles = 4 hours
TREND_GUARD_RETURN = -0.025
DRAWDOWN_HALVE = -0.0015
DRAWDOWN_FLOOR = -0.0030


@dataclass
class AssetView:
    symbol: str
    price: float
    zscore: float
    trend_return: float
    volatility: float     # stdev of 15m returns over the lookback
    multiplier: float


def _mean(xs: list[float]) -> float:
    return sum(xs) / len(xs)


def _stdev(xs: list[float]) -> float:
    if len(xs) < 2:
        return 0.0
    m = _mean(xs)
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (len(xs) - 1))


def analyse(symbol: str, closes: list[float]) -> AssetView:
    """Summarise one asset from its recent 15-minute closes."""
    window = [c for c in closes if c > 0][-LOOKBACK:]
    if not window:
        raise ValueError(f"no usable closes for {symbol}")
    price = window[-1]
    if len(window) < 4:
        return AssetView(symbol, price, 0.0, 0.0, 0.0, 1.0)
    mean = _mean(window)
    sd = _stdev(window)
    zscore = (price - mean) / sd if sd > 0 else 0.0
    trend_return = price / window[0] - 1.0
    returns = [window[i] / window[i - 1] - 1.0 for i in range(1, len(window))]
    volatility = _stdev(returns)

    # Dip-weighted ladder: buy relative weakness, trim relative strength.
    multiplier = 1.0 - 0.35 * zscore
    multiplier = max(0.25, min(1.6, multiplier))
    # Trend guard: a slide is not a dip.
    if trend_return < TREND_GUARD_RETURN:
        multiplier = min(multiplier, 0.4)
    return AssetView(symbol, price, zscore, trend_return, volatility, multiplier)


def gross_fraction(views: list[AssetView], equity: float, start_equity: float) -> float:
    """Total long exposure as a fraction of equity, after all throttles."""
    gross = MAX_GROSS
    # Volatility throttle: weight-average 15m volatility across assets.
    if views:
        weighted_vol = sum(
            BASE_WEIGHTS[v.symbol] * v.volatility for v in views
        )
        if weighted_vol > 0.006:
            gross = 0.025
        elif weighted_vol > 0.004:
            gross = 0.035
    # Drawdown guard against the race-start equity.
    if start_equity > 0:
        drawdown = equity / start_equity - 1.0
        if drawdown <= DRAWDOWN_FLOOR:
            gross = MIN_GROSS
        elif drawdown <= DRAWDOWN_HALVE:
            gross = min(gross, MAX_GROSS / 2)
    return max(MIN_GROSS, min(MAX_GROSS, gross))


def target_notionals(
    closes_by_symbol: dict[str, list[float]],
    equity: float,
    start_equity: float,
    minutes_to_end: float | None = None,
) -> dict[str, float]:
    """Target long notional in USD per symbol."""
    views = [analyse(sym, closes_by_symbol[sym]) for sym in ASSETS
             if closes_by_symbol.get(sym)]
    gross = gross_fraction(views, equity, start_equity)

    # In the final 20 minutes, if the desk is ahead of where it started,
    # trim toward a quarter of gross: banking a small positive split is
    # worth more under MPPM gamma=10 than the last minutes of variance.
    # If behind, hold: selling would only crystallise fees.
    if minutes_to_end is not None and minutes_to_end <= 20 and equity > start_equity:
        gross = max(MIN_GROSS, gross * 0.25)

    targets: dict[str, float] = {}
    for view in views:
        raw = equity * gross * BASE_WEIGHTS[view.symbol] * view.multiplier
        # Never let one asset exceed 3.2% of equity on its own.
        targets[view.symbol] = min(raw, equity * 0.032)
    return targets


def rebalance_delta(target: float, current_value: float, staged: bool) -> float:
    """USD delta worth trading, or 0 inside the no-trade band.

    The band keeps the 0.1% taker fee from eating the edge: outside the
    staged entry, only trade when the gap is at least $120 and at least
    18% of the target. Staged entry ticks always trade their tranche.
    """
    delta = target - current_value
    if staged:
        return delta if abs(delta) >= 40 else 0.0
    if abs(delta) < 120 or abs(delta) < 0.18 * max(target, 1.0):
        return 0.0
    return delta
