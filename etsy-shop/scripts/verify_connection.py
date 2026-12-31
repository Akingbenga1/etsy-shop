#!/usr/bin/env python3
"""Verify marketplace credentials and print shop and listing information."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.parse
import urllib.request

from oauth_store import (
    API_BASE,
    access_token_needs_refresh,
    api_key_header,
    load_credentials,
    parse_expires_at,
    refresh_and_persist,
)
from shared.http_client import RequestError, request_json


def api_get(path: str, api_key: str, token: str, shared_secret: str = "") -> dict:
    request = urllib.request.Request(
        f"{API_BASE}{path}",
        headers={
            "x-api-key": api_key_header(api_key, shared_secret),
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
    )
    data = request_json(request)
    if not isinstance(data, dict):
        raise RuntimeError("Marketplace returned an unexpected response.")
    return data


class Client:
    def __init__(self) -> None:
        self.creds, _, _ = load_credentials()
        self.refreshed = False

    def refresh(self) -> None:
        self.creds, _ = refresh_and_persist(self.creds)
        self.refreshed = True

    def get(self, path: str) -> dict:
        expiry = self.creds.get("ETSY_TOKEN_EXPIRES_AT", "")
        parse_expires_at(expiry)
        if (not self.creds.get("ETSY_ACCESS_TOKEN") or access_token_needs_refresh(expiry)) and not self.refreshed:
            if self.creds.get("ETSY_REFRESH_TOKEN"):
                self.refresh()
        try:
            return self._get(path)
        except RequestError as exc:
            if exc.status == 401 and not self.refreshed and self.creds.get("ETSY_REFRESH_TOKEN"):
                self.refresh()
                return self._get(path)
            raise

    def _get(self, path: str) -> dict:
        return api_get(
            path,
            self.creds.get("ETSY_API_KEY", ""),
            self.creds.get("ETSY_ACCESS_TOKEN", ""),
            self.creds.get("ETSY_SHARED_SECRET", ""),
        )


def list_listings(client: Client, shop_id: str, state: str) -> list[dict]:
    listings: list[dict] = []
    offset = 0
    limit = 100
    while True:
        query = urllib.parse.urlencode(
            {"state": state, "limit": limit, "offset": offset, "includes": "Images"}
        )
        page = client.get(f"/shops/{urllib.parse.quote(shop_id, safe='')}/listings?{query}")
        results = page.get("results")
        if not isinstance(results, list):
            raise RuntimeError("Marketplace returned an invalid listings response.")
        listings.extend(results)
        offset += len(results)
        count = page.get("count")
        if not results or (isinstance(count, int) and offset >= count) or len(results) < limit:
            return listings
        if offset > 12000:
            raise RuntimeError("Listing pagination exceeded the marketplace offset limit.")


def main() -> int:
    parser = argparse.ArgumentParser(description="Verify the marketplace connection or list shop products.")
    parser.add_argument("--list-listings", action="store_true", help="Print all listings as JSON.")
    parser.add_argument("--state", choices=("active", "draft", "expired", "sold_out"), default="active")
    args = parser.parse_args()
    try:
        client = Client()
        creds = client.creds
        missing = [
            name
            for name in ("ETSY_API_KEY", "ETSY_SHOP_ID")
            if not creds.get(name)
        ]
        if not creds.get("ETSY_ACCESS_TOKEN") and not creds.get("ETSY_REFRESH_TOKEN"):
            missing.append("ETSY_ACCESS_TOKEN or ETSY_REFRESH_TOKEN")
        if missing:
            raise RuntimeError("missing credentials: " + ", ".join(missing))
        api_key_header(creds["ETSY_API_KEY"], creds.get("ETSY_SHARED_SECRET", ""))
        shop_id = creds["ETSY_SHOP_ID"]
        quoted = urllib.parse.quote(shop_id, safe="")
        if args.list_listings:
            print(json.dumps({"results": list_listings(client, shop_id, args.state)}, indent=2, ensure_ascii=False))
            return 0
        shop = client.get(f"/shops/{quoted}")
        listings = client.get(f"/shops/{quoted}/listings?state=active&limit=1")
        shop_name = shop.get("shop_name") or shop.get("title") or "(unknown)"
        print(f"OK: connected to shop '{shop_name}' (id={shop_id})")
        print(f"OK: active listing count={listings.get('count', 0)}")
        return 0
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
