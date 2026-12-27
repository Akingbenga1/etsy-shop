#!/usr/bin/env python3
"""Renew the marketplace access token and persist it to the local credential store."""

from __future__ import annotations

import argparse
import sys
import time

from oauth_store import (
    access_token_needs_refresh,
    load_credentials,
    refresh_and_persist,
    seconds_until_refresh,
)


def _fail_refresh(exc: RuntimeError) -> int:
    message = str(exc)
    print(f"FAIL: {message}")
    if "HTTP 400" in message or "HTTP 401" in message or "invalid_grant" in message:
        print("Refresh token is invalid; run the OAuth PKCE connect flow again.")
    return 1


def _refresh_once(creds, source, kind) -> tuple[dict, str] | int:
    try:
        return refresh_and_persist(creds, source, kind)
    except RuntimeError as exc:
        return _fail_refresh(exc)


def stay_on() -> int:
    print("OK: staying connected; Ctrl+C to stop.")
    while True:
        creds, source, kind = load_credentials()
        if kind == "environ":
            print("FAIL: no local credential file; copy etsy-shop/.env.example to etsy-shop/.env.local")
            return 1
        expires_at = creds.get("ETSY_TOKEN_EXPIRES_AT", "")
        if not expires_at or access_token_needs_refresh(expires_at):
            result = _refresh_once(creds, source, kind)
            if isinstance(result, int):
                return result
            creds, expires_at = result
            print(f"OK: access token refreshed; expires at {expires_at}")
        wait = min(seconds_until_refresh(expires_at), 60.0)
        if wait <= 0:
            continue
        time.sleep(wait)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Refresh the Etsy Open API access token using the stored refresh token."
    )
    parser.add_argument(
        "--if-needed",
        action="store_true",
        help="Skip refresh when ETSY_TOKEN_EXPIRES_AT is still valid (with skew).",
    )
    parser.add_argument(
        "--stay-on",
        action="store_true",
        help="Keep refreshing before expiry until stopped.",
    )
    args = parser.parse_args()

    creds, source, kind = load_credentials()
    if kind == "environ":
        print("FAIL: no local credential file; copy etsy-shop/.env.example to etsy-shop/.env.local")
        return 1

    if args.stay_on:
        try:
            return stay_on()
        except KeyboardInterrupt:
            print("\nOK: stay-on stopped.")
            return 0

    expires_at = creds.get("ETSY_TOKEN_EXPIRES_AT", "")
    if args.if_needed and expires_at and not access_token_needs_refresh(expires_at):
        print(f"OK: access token still valid until {expires_at}")
        return 0

    result = _refresh_once(creds, source, kind)
    if isinstance(result, int):
        return result
    _, new_expiry = result
    print(f"OK: access token refreshed; expires at {new_expiry}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
