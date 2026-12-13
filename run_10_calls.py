#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Batch-check the Nebius Token Factory integration: run 10 appeal
generations through the agent's generate_appeal() and report how many
were served by Nebius.

Usage:
    export NEBIUS_API_KEY=<your key>     # from https://tokenfactory.nebius.com/
    python3 run_10_calls.py

Optional env: NEBIUS_BASE_URL (default https://api.tokenfactory.nebius.com/v1/),
NEBIUS_MODEL (default moonshotai/Kimi-K2.5).

The key is read from the environment only and is never printed or logged.
A summary is written to nebius_10_calls_log.json (timestamps, model,
per-call status — no key material).
"""

import json
import os
import sys
from datetime import datetime, timezone

from agent import generate_appeal

CASES = [
    {"waybill": "SPXTH0100000001", "dispute": "empty-box", "platform": "Shopee",
     "product": "motorcycle LED light bar", "packed_at": "2026-12-10 14:30",
     "returned_at": "2026-12-13 09:10", "sha256": "a" * 64},
    {"waybill": "SPXTH0100000002", "dispute": "swap-fake", "platform": "Shopee",
     "product": "CFMOTO side-stand enlarger", "packed_at": "2026-12-10 15:02",
     "returned_at": "2026-12-13 10:44", "sha256": "b" * 64},
    {"waybill": "SPXTH0100000003", "dispute": "wrong-item-claim", "platform": "TikTok Shop",
     "product": "Y15ZR headlight bracket", "packed_at": "2026-12-11 09:15",
     "returned_at": "", "sha256": "c" * 64},
    {"waybill": "SPXTH0100000004", "dispute": "damaged-claim", "platform": "Shopee",
     "product": "7-inch LED headlight", "packed_at": "2026-12-11 11:40",
     "returned_at": "2026-12-14 08:20", "sha256": "d" * 64},
    {"waybill": "SPXTH0100000005", "dispute": "empty-box", "platform": "TikTok Shop",
     "product": "Vespa front bag", "packed_at": "2026-12-11 16:05",
     "returned_at": "2026-12-14 12:31", "sha256": "e" * 64},
    {"waybill": "SPXTH0100000006", "dispute": "swap-fake", "platform": "Shopee",
     "product": "BMW fog-light bracket", "packed_at": "2026-12-12 10:22",
     "returned_at": "2026-12-15 09:02", "sha256": "f" * 64},
    {"waybill": "SPXTH0100000007", "dispute": "empty-box", "platform": "Shopee",
     "product": "headlight guard mesh", "packed_at": "2026-12-12 13:47",
     "returned_at": "2026-12-15 15:18", "sha256": "1" * 64},
    {"waybill": "SPXTH0100000008", "dispute": "wrong-item-claim", "platform": "TikTok Shop",
     "product": "handlebar riser 22mm", "packed_at": "2026-12-12 17:29",
     "returned_at": "", "sha256": "2" * 64},
    {"waybill": "SPXTH0100000009", "dispute": "damaged-claim", "platform": "Shopee",
     "product": "Corolla headlight bracket", "packed_at": "2026-12-13 08:51",
     "returned_at": "2026-12-16 10:07", "sha256": "3" * 64},
    {"waybill": "SPXTH0100000010", "dispute": "empty-box", "platform": "TikTok Shop",
     "product": "4.5-inch fog lights pair", "packed_at": "2026-12-13 12:16",
     "returned_at": "2026-12-16 14:55", "sha256": "4" * 64},
]


def main() -> int:
    if not os.environ.get("NEBIUS_API_KEY"):
        print(
            "NEBIUS_API_KEY is not set. Get a key at https://tokenfactory.nebius.com/ "
            "then run:\n  export NEBIUS_API_KEY=<your key>\n  python3 run_10_calls.py",
            file=sys.stderr,
        )
        return 1

    model = os.environ.get("NEBIUS_MODEL", "moonshotai/Kimi-K2.5")
    results = []
    nebius_ok = 0
    for i, case in enumerate(CASES, start=1):
        text, source = generate_appeal(case)
        ok = source == "nebius" and case["waybill"] in text
        nebius_ok += int(ok)
        results.append(
            {
                "call": i,
                "waybill": case["waybill"],
                "dispute": case["dispute"],
                "source": source,
                "nebius_success": ok,
                "chars": len(text),
                "at": datetime.now(timezone.utc).isoformat(),
            }
        )
        print(f"call {i:2d}/10  {case['waybill']}  source={source}  ok={ok}")

    log = {
        "model": model,
        "base_url": os.environ.get(
            "NEBIUS_BASE_URL", "https://api.tokenfactory.nebius.com/v1/"
        ),
        "total_calls": len(CASES),
        "nebius_successful_calls": nebius_ok,
        "results": results,
    }
    with open("nebius_10_calls_log.json", "w", encoding="utf-8") as fh:
        json.dump(log, fh, indent=2)

    print(f"\nNebius successful calls: {nebius_ok}/10")
    print("Log written to nebius_10_calls_log.json")
    return 0 if nebius_ok >= 10 else 2


if __name__ == "__main__":
    raise SystemExit(main())
