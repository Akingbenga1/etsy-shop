#!/usr/bin/env python3
"""Fetch and save the complete marketplace seller taxonomy."""

from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))

from shared.http_client import request_json
from shared.storage import now, parse_dotenv, state_root, write_json

ENV_LOCAL = ROOT / ".env.local"
URL = "https://api.etsy.com/v3/application/seller-taxonomy/nodes"


def load_api_key() -> str:
    local = parse_dotenv(ENV_LOCAL)
    key = local.get("ETSY_API_KEY") or os.environ.get("ETSY_API_KEY", "")
    if not key:
        raise RuntimeError("missing credentials: ETSY_API_KEY and ETSY_SHARED_SECRET")
    if ":" in key:
        first, _, second = key.partition(":")
        if first and second:
            return key
        raise RuntimeError("ETSY_API_KEY contains an incomplete keystring/shared-secret pair.")
    secret = local.get("ETSY_SHARED_SECRET", "")
    if not secret and (not local.get("ETSY_API_KEY") or local.get("ETSY_API_KEY") == os.environ.get("ETSY_API_KEY")):
        secret = os.environ.get("ETSY_SHARED_SECRET", "")
    if not secret:
        raise RuntimeError("missing credentials: ETSY_SHARED_SECRET")
    return f"{key}:{secret}"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="Write the complete JSON to this file.")
    parser.add_argument("--stdout", action="store_true", help="Print the complete JSON to standard output.")
    args = parser.parse_args()
    try:
        request = urllib.request.Request(
            URL,
            headers={"x-api-key": load_api_key(), "Accept": "application/json"},
        )
        data = request_json(request)
        if isinstance(data, dict):
            results = data.get("results")
        else:
            results = data
        if not isinstance(results, list):
            raise RuntimeError("Marketplace returned an invalid taxonomy response.")
        if args.stdout:
            print(json.dumps(data, indent=2, ensure_ascii=False))
        else:
            stamp = now()[:10]
            output = args.output or state_root() / "research" / f"{stamp}-taxonomy-{uuid.uuid4().hex[:12]}.json"
            write_json(output, data)
            print(json.dumps({"path": str(output.resolve()), "top_level_items": len(results), "complete": True}))
        return 0
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
