#!/usr/bin/env python3
"""Renew the marketplace access token and persist it to the credential store."""

from __future__ import annotations

import argparse
import random
import sys
import time

from oauth_store import (
    access_token_needs_refresh,
    load_credentials,
    parse_expires_at,
    refresh_and_persist,
    seconds_until_refresh,
)
from shared.http_client import RequestError


def _fail_refresh(exc: Exception) -> int:
    print(f"FAIL: {exc}", file=sys.stderr)
    if isinstance(exc, RequestError) and (exc.status in (400, 401) or exc.code == "invalid_grant"):
        print("Authorization was rejected; run the OAuth PKCE connect flow again.", file=sys.stderr)
    return 1


def stay_on() -> int:
    print("OK: staying connected; Ctrl+C to stop.")
    failures = 0
    while True:
        try:
            creds, _, _ = load_credentials()
            expires_at = creds.get("ETSY_TOKEN_EXPIRES_AT", "")
            parsed = parse_expires_at(expires_at)
            if not creds.get("ETSY_ACCESS_TOKEN") or parsed is None or access_token_needs_refresh(expires_at):
                creds, expires_at = refresh_and_persist(if_needed=True)
                print(f"OK: access token available; expires at {expires_at}")
            failures = 0
            wait = seconds_until_refresh(expires_at)
            time.sleep(min(max(wait, 1.0), 60.0))
        except RequestError as exc:
            if not exc.transient or exc.ambiguous:
                return _fail_refresh(exc)
            failures += 1
            if failures >= 5:
                print("FAIL: temporary refresh failures persisted; resume later.", file=sys.stderr)
                return 1
            delay = min(300.0, 5.0 * (2 ** (failures - 1)) + random.uniform(0, 1))
            print(f"Temporary refresh failure; retrying in {delay:.0f} seconds.", file=sys.stderr)
            time.sleep(delay)
        except (RuntimeError, ValueError, OSError) as exc:
            return _fail_refresh(exc)


def main() -> int:
    parser = argparse.ArgumentParser(description="Renew the marketplace access token.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--if-needed", action="store_true", help="Refresh only when the access token needs renewal.")
    group.add_argument("--stay-on", action="store_true", help="Keep renewing before expiry until stopped.")
    args = parser.parse_args()
    try:
        if args.stay_on:
            return stay_on()
        _, expires_at = refresh_and_persist(if_needed=args.if_needed)
        print(f"OK: access token available; expires at {expires_at}")
        return 0
    except KeyboardInterrupt:
        print("Stopped.")
        return 0 if args.stay_on else 130
    except (RuntimeError, ValueError, OSError) as exc:
        return _fail_refresh(exc)


if __name__ == "__main__":
    sys.exit(main())
