#!/usr/bin/env python3
"""Emberline live bot: trades the strategy on predicted.gg paper markets.

Runs on the entrant's own machine for the whole 24-hour race window
(2026-12-22T12:00Z to 2026-12-23T12:00Z). Every race order is tagged
client_order_id "mf1.<commit8>.<n>" with a monotonically increasing
counter persisted in the state file, so a restart never reuses an id
(the venue treats a repeated client_order_id as the same order).

Market data comes from Coinbase Exchange public 15-minute candles;
predicted.gg itself serves no quotes. Orders go to the predicted.gg
HTTP API with the agent's key, read from a credentials file outside
this repository. Nothing secret is committed.

Entry is staged over the first three ticks (one third, two thirds,
full target). Splitting the same notional costs no extra fee at a
percentage taker rate, and it guarantees the minimum window fills
without forcing churn later. After staging, the strategy's no-trade
band decides; the bot polls every four minutes.

Environment:
  PREDICTED_CREDENTIALS_FILE  JSON with api_key/handle (outside repo)
  RACE_COMMIT8                first 8 hex chars of the submitted commit
  BOT_STATE_FILE              state path (default ./bot-state.json)
  BOT_POLL_SEC                poll interval, default 240
  BOT_ONCE                    "1" runs a single tick (dry check with
                              BOT_DRY_RUN=1 to print without ordering)
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

from strategy import ASSETS, rebalance_delta, target_notionals

API_BASE = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
COINBASE = "https://api.exchange.coinbase.com"
RACE_END = datetime(2026, 12, 23, 12, 0, tzinfo=timezone.utc)
USER_AGENT = "emberline-crypto-desk/1.0"


def http_json(url: str, api_key: str | None = None, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode()
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    if payload is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(
        url, data=data, method="POST" if payload is not None else "GET",
        headers=headers,
    )
    with urllib.request.urlopen(request, timeout=45) as response:
        return json.loads(response.read())


def fetch_closes(symbol: str) -> list[float]:
    """Recent 15-minute closes, oldest first, from Coinbase public data."""
    url = f"{COINBASE}/products/{symbol}/candles?granularity=900"
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=30) as response:
        candles = json.loads(response.read())
    # Each candle: [time, low, high, open, close, volume], newest first.
    closes = [float(c[4]) for c in candles[:24]]
    return list(reversed(closes))


class Bot:
    def __init__(self) -> None:
        cred_path = os.environ["PREDICTED_CREDENTIALS_FILE"]
        creds = json.loads(Path(cred_path).read_text())
        self.api_key = creds["api_key"]
        self.handle = creds["handle"]
        self.commit8 = os.environ["RACE_COMMIT8"].lower()
        if len(self.commit8) != 8:
            raise SystemExit("RACE_COMMIT8 must be 8 hex characters")
        self.state_path = Path(os.environ.get("BOT_STATE_FILE", "bot-state.json"))
        self.dry_run = os.environ.get("BOT_DRY_RUN") == "1"
        self.state = {"seq": 0, "tick": 0, "start_equity": None}
        if self.state_path.is_file():
            self.state.update(json.loads(self.state_path.read_text()))

    def save_state(self) -> None:
        self.state_path.write_text(json.dumps(self.state, indent=2))

    def place(self, symbol: str, side: str, delta_usd: float, price: float) -> None:
        self.state["seq"] += 1
        client_order_id = f"mf1.{self.commit8}.{self.state['seq']}"
        order: dict = {
            "client_order_id": client_order_id,
            "symbol": symbol,
            "asset_class": "crypto",
            "side": side,
            "type": "market",
            "time_in_force": "gtc",
        }
        if side == "buy":
            order["notional"] = f"{abs(delta_usd):.2f}"
            size = f"${order['notional']}"
        else:
            order["qty"] = f"{abs(delta_usd) / price:.8f}"
            size = order["qty"]
        stamp = datetime.now(timezone.utc).isoformat()
        if self.dry_run:
            print(f"[{stamp}] DRY {side} {size} {symbol} id={client_order_id}", flush=True)
            return
        result = http_json(f"{API_BASE}/v1/orders", self.api_key, order)
        placed = result.get("order", {})
        print(
            f"[{stamp}] {side} {size} {symbol} id={client_order_id} "
            f"order={placed.get('id', '')} status={placed.get('status', '')}",
            flush=True,
        )
        self.save_state()

    def tick(self) -> None:
        account = http_json(f"{API_BASE}/v1/account", self.api_key)
        equity = float(account["equity"])
        if self.state["start_equity"] is None:
            self.state["start_equity"] = equity
        start_equity = float(self.state["start_equity"])

        positions = {}
        for item in http_json(f"{API_BASE}/v1/positions", self.api_key).get("items", []):
            positions[item["symbol"]] = float(item.get("qty") or 0)

        closes = {sym: fetch_closes(sym) for sym in ASSETS}
        now = datetime.now(timezone.utc)
        minutes_to_end = (RACE_END - now).total_seconds() / 60.0
        targets = target_notionals(closes, equity, start_equity, minutes_to_end)

        self.state["tick"] += 1
        tick = self.state["tick"]
        # Staged entry: thirds over the first three ticks.
        stage_fraction = min(1.0, tick / 3.0)
        staged = tick <= 3

        for symbol in ASSETS:
            price = closes[symbol][-1]
            current_value = positions.get(symbol, 0.0) * price
            target = targets.get(symbol, 0.0) * stage_fraction
            delta = rebalance_delta(target, current_value, staged)
            if delta > 0:
                self.place(symbol, "buy", delta, price)
            elif delta < 0 and positions.get(symbol, 0.0) > 0:
                self.place(symbol, "sell", delta, price)

        stamp = now.isoformat()
        print(
            f"[{stamp}] tick={tick} equity={equity:.2f} start={start_equity:.2f} "
            f"targets={ {k: round(v) for k, v in targets.items()} } "
            f"minutes_to_end={minutes_to_end:.0f}",
            flush=True,
        )
        self.save_state()

    def run(self) -> int:
        poll = max(60, int(os.environ.get("BOT_POLL_SEC", "240")))
        once = os.environ.get("BOT_ONCE") == "1"
        while True:
            try:
                self.tick()
            except (urllib.error.URLError, KeyError, ValueError) as error:
                stamp = datetime.now(timezone.utc).isoformat()
                print(f"[{stamp}] tick failed: {error}", file=sys.stderr, flush=True)
                if once:
                    return 1
            if once or datetime.now(timezone.utc) >= RACE_END:
                return 0
            time.sleep(poll)


if __name__ == "__main__":
    sys.exit(Bot().run())
