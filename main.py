#!/usr/bin/env python3
"""Sandbox entrypoint for the Emberline predicted.gg crypto race entry.

The grader runs this file in a network-isolated sandbox. Its only job
is to copy PREDICTED.json, the bind-by-receipt file linking this entry
to the fresh predicted.gg agent that trades the live race, into the
output directory byte for byte. The live bot (bot.py) runs outside
the sandbox on the entrant's own machine; nothing here trades.
"""

import json
import os
import shutil
import sys
from pathlib import Path


def find_bind_file() -> Path:
    candidates = [
        Path("/bot/PREDICTED.json"),
        Path(__file__).resolve().parent / "PREDICTED.json",
        Path.cwd() / "PREDICTED.json",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    raise FileNotFoundError("PREDICTED.json not found in /bot or the repo root")


def output_dir() -> Path:
    sandbox_out = Path("/output")
    if sandbox_out.is_dir() and os.access(sandbox_out, os.W_OK):
        return sandbox_out
    local_out = Path(__file__).resolve().parent / "output"
    local_out.mkdir(parents=True, exist_ok=True)
    return local_out


def main() -> int:
    source = find_bind_file()
    parsed = json.loads(source.read_text())
    if not parsed.get("handle") or not parsed.get("receipt", {}).get("signature"):
        raise ValueError("PREDICTED.json lacks a handle or signed receipt")
    destination = output_dir() / "PREDICTED.json"
    shutil.copyfile(source, destination)
    print(f"copied {source} -> {destination} ({destination.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
