#!/usr/bin/env python3
"""Bind-by-receipt: write PREDICTED.json at the repository root.

The make.fun entry is linked to the predicted.gg agent without OAuth:
compute the deterministic nonce

    mf1: + base32(sha256("makefun predicted bind v1\\n<slug>\\n"
                          "<makefun account id>\\n<agent id>"))[:40]

(lowercase, unpadded RFC 4648), place one far-below-touch resting
limit buy carrying that nonce as its client_order_id, and commit the
signed order receipt the venue returns. make.fun re-derives the
nonce, verifies the receipt signature, and reads the agent's signed
window snapshot directly from predicted.gg at the deadline.

Environment:
  PREDICTED_CREDENTIALS_FILE  JSON with api_key/handle/agent_id
  MAKEFUN_ACCOUNT_ID          the entrant's make.fun account id
  COMPETITION_SLUG            defaults to predicted-crypto-race-01
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

API_BASE = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
SLUG = os.environ.get("COMPETITION_SLUG", "predicted-crypto-race-01")


def bind_nonce(slug: str, account_id: str, agent_id: str) -> str:
    material = f"makefun predicted bind v1\n{slug}\n{account_id}\n{agent_id}"
    digest = hashlib.sha256(material.encode()).digest()
    encoded = base64.b32encode(digest).decode().lower().rstrip("=")
    return "mf1:" + encoded[:40]


def main() -> int:
    creds = json.loads(Path(os.environ["PREDICTED_CREDENTIALS_FILE"]).read_text())
    account_id = os.environ["MAKEFUN_ACCOUNT_ID"]
    nonce = bind_nonce(SLUG, account_id, creds["agent_id"])
    body = {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "qty": "0.0001",
        "type": "limit",
        "limit_price": "1",
        "time_in_force": "gtc",
    }
    request = urllib.request.Request(
        f"{API_BASE}/v1/orders",
        data=json.dumps(body).encode(),
        method="POST",
        headers={
            "Authorization": f"Bearer {creds['api_key']}",
            "Content-Type": "application/json",
            "User-Agent": "emberline-crypto-desk/1.0",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            result = json.loads(response.read())
    except urllib.error.HTTPError as error:
        detail = error.read().decode(errors="replace")[:400]
        print(f"bind order failed: HTTP {error.code} {detail}", file=sys.stderr)
        return 1
    bind_file = {
        "handle": creds["handle"],
        "order": result.get("order", {}),
        "receipt": result.get("receipt", {}),
    }
    if not bind_file["receipt"].get("signature"):
        print("venue returned no signed receipt", file=sys.stderr)
        return 1
    out = Path(__file__).resolve().parent / "PREDICTED.json"
    out.write_text(json.dumps(bind_file, indent=2) + "\n")
    print(f"wrote {out} handle={creds['handle']} nonce={nonce} "
          f"status={bind_file['order'].get('status', '')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
