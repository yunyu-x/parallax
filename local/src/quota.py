#!/usr/bin/env python3
"""Weekly quota governance for Parallax local production.

Reads the agy-run usage cache (refreshed by agy-run on every call), decides
the production tier for today, and appends to the usage ledger.

Budget (decided 2026-11-30): Parallax may consume at most 30% of the Gemini
weekly pool and 15% of the Claude weekly pool per week. Degradation ladder
is driven by *remaining* weekly percentage of the Gemini pool (production)
with the Claude pool as a secondary gate for review.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
CACHE = Path.home() / ".gemini" / "antigravity-cli" / "agy-run-usage-cache.json"
LEDGER = BASE / "memory" / "usage_ledger.jsonl"

WEEKLY_BUDGET = {"gemini": 30, "claude": 15}  # percent points per week


def read_pools() -> dict:
    try:
        data = json.loads(CACHE.read_text(encoding="utf-8"))
        return data.get("pools", {})
    except Exception:
        return {}


def decide_tier(pools: dict) -> dict:
    """Return production tier for today based on remaining weekly quota."""
    g = pools.get("gemini", {}).get("weekly")
    c = pools.get("claude", {}).get("weekly")
    if g is None or c is None:
        return {"tier": "full", "deep_segments": 3,
                "reason": "quota unreadable; proceed full but log"}
    if g < 10 or c < 5:
        return {"tier": "skip", "deep_segments": 0,
                "reason": f"weekly too low (gemini {g}%, claude {c}%)"}
    if g < 25:
        return {"tier": "minimal", "deep_segments": 1,
                "reason": f"gemini weekly {g}% < 25%"}
    if g < 40:
        return {"tier": "reduced", "deep_segments": 2,
                "reason": f"gemini weekly {g}% < 40%"}
    return {"tier": "full", "deep_segments": 3, "reason": "weekly healthy"}


def log_usage(event: dict) -> None:
    event = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), **event,
             "pools": read_pools()}
    LEDGER.parent.mkdir(parents=True, exist_ok=True)
    with LEDGER.open("a", encoding="utf-8") as f:
        f.write(json.dumps(event, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    pools = read_pools()
    print(json.dumps({"pools": pools, "decision": decide_tier(pools)},
                     ensure_ascii=False, indent=2))
