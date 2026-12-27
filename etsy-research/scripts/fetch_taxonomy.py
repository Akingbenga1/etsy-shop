#!/usr/bin/env python3
"""Fetch Etsy seller taxonomy tree (public endpoint, API key optional on some tiers)."""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ENV_LOCAL = ROOT / ".env.local"
URL = "https://api.etsy.com/v3/application/seller-taxonomy/nodes"


def load_api_key() -> str:
    if ENV_LOCAL.is_file():
        for line in ENV_LOCAL.read_text(encoding="utf-8").splitlines():
            if line.startswith("ETSY_API_KEY="):
                return line.split("=", 1)[1].strip()
    return os.environ.get("ETSY_API_KEY", "")


def main() -> int:
    api_key = load_api_key()
    headers = {"x-api-key": api_key} if api_key else {}
    req = urllib.request.Request(URL, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode())
    except urllib.error.HTTPError as exc:
        print(f"FAIL: HTTP {exc.code}", file=sys.stderr)
        if exc.code in (401, 403):
            print("Set ETSY_API_KEY in etsy-research/.env.local if required.", file=sys.stderr)
        return 1
    count = len(data.get("results", data if isinstance(data, list) else []))
    print(json.dumps(data, indent=2)[:8000])
    print(f"\nOK: taxonomy nodes fetched (showing first 8000 chars; total top-level items: {count})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
