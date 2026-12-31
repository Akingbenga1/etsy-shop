#!/usr/bin/env python3
"""Connect a marketplace account using OAuth 2.0 authorization code with PKCE."""

from __future__ import annotations

import argparse
import hmac
import secrets
import sys
import time
import urllib.parse
from pathlib import Path

from oauth_pkce import generate
from oauth_store import API_BASE, api_key_header, config, load_credentials, token_request
from shared import credentials
from shared.http_client import request_json
from shared.storage import read_json, write_json
import urllib.request

SESSION_TTL = 600


def session_path() -> Path:
    return config().token_file.parent / "etsy-oauth-session.json"


def load_session() -> dict:
    path = session_path()
    if not path.is_file():
        raise RuntimeError("No authorization is pending; run oauth_connect.py start.")
    session = read_json(path)
    if time.time() > float(session.get("expires_at", 0)):
        path.unlink(missing_ok=True)
        raise RuntimeError("Authorization expired; run oauth_connect.py start.")
    return session


def validate_redirect(uri: str) -> urllib.parse.ParseResult:
    parsed = urllib.parse.urlparse(uri)
    if parsed.scheme != "https" or not parsed.netloc or parsed.fragment or parsed.query:
        raise ValueError("ETSY_REDIRECT_URI must be a registered HTTPS URL without a query or fragment.")
    return parsed


def start() -> int:
    cfg = config()
    with cfg.lock():
        creds, _, _ = load_credentials()
        missing = [key for key in ("ETSY_API_KEY", "ETSY_SHARED_SECRET", "ETSY_REDIRECT_URI") if not creds.get(key)]
        if missing:
            raise RuntimeError("missing credentials: " + ", ".join(missing))
        api_key_header(creds["ETSY_API_KEY"], creds["ETSY_SHARED_SECRET"])
        redirect = creds["ETSY_REDIRECT_URI"]
        validate_redirect(redirect)
        credentials.prepare(cfg)
        verifier, challenge = generate()
        state = secrets.token_urlsafe(32)
        write_json(session_path(), {
            "state": state,
            "code_verifier": verifier,
            "redirect_uri": redirect,
            "client_id": creds["ETSY_API_KEY"],
            "expires_at": time.time() + SESSION_TTL,
        })
    query = urllib.parse.urlencode({
        "response_type": "code",
        "client_id": creds["ETSY_API_KEY"],
        "redirect_uri": redirect,
        "scope": "listings_r listings_w shops_r",
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    })
    print("https://www.etsy.com/oauth/connect?" + query)
    return 0


def capture(query: str) -> None:
    cfg = config()
    with cfg.lock():
        session = load_session()
        params = urllib.parse.parse_qs(query, keep_blank_values=True)
        states = params.get("state", [])
        if len(states) != 1 or not hmac.compare_digest(
            states[0].encode("utf-8"), str(session["state"]).encode("utf-8")
        ):
            raise ValueError("Authorization state does not match.")
        if session.get("code") or session.get("error"):
            raise ValueError("Authorization callback was already received.")
        if params.get("error"):
            session["error"] = "access_denied"
        else:
            codes = params.get("code", [])
            if len(codes) != 1 or not codes[0]:
                raise ValueError("Authorization callback has no code.")
            session["code"] = codes[0]
        write_json(session_path(), session)


def get(path: str, creds: dict[str, str], token: str) -> dict:
    request = urllib.request.Request(
        API_BASE + path,
        headers={
            "x-api-key": api_key_header(creds["ETSY_API_KEY"], creds.get("ETSY_SHARED_SECRET", "")),
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
        },
    )
    result = request_json(request)
    if not isinstance(result, dict):
        raise RuntimeError("Marketplace returned an unexpected account response.")
    return result


def complete(redirect_input: str | None = None) -> int:
    if redirect_input is not None:
        session = load_session()
        supplied = urllib.parse.urlparse(redirect_input.strip())
        expected = urllib.parse.urlparse(session["redirect_uri"])
        supplied_origin = (supplied.scheme.lower(), supplied.netloc.lower(), supplied.path or "/")
        expected_origin = (expected.scheme.lower(), expected.netloc.lower(), expected.path or "/")
        if supplied_origin != expected_origin:
            raise ValueError("The supplied URL does not match the registered redirect URI.")
        capture(supplied.query)

    cfg = config()
    with cfg.lock():
        session = load_session()
        if session.get("error"):
            session_path().unlink(missing_ok=True)
            raise RuntimeError("The user did not grant authorization.")
        if not session.get("code"):
            raise RuntimeError("Authorization callback has not been received.")
        creds, _, _ = load_credentials()
        if creds.get("ETSY_API_KEY") != session["client_id"]:
            raise RuntimeError("The application credentials changed during authorization.")
        credentials.prepare(cfg)
        # Authorization codes are single-use. Remove the session before exchanging.
        session_path().unlink()
        tokens = token_request({
            "grant_type": "authorization_code",
            "client_id": session["client_id"],
            "redirect_uri": session["redirect_uri"],
            "code": session["code"],
            "code_verifier": session["code_verifier"],
        })
        credentials.save(cfg, tokens, replace_grant=True)

    creds, _, _ = load_credentials()
    me = get("/users/me", creds, tokens["ETSY_ACCESS_TOKEN"])
    shop_id = me.get("shop_id")
    if not shop_id and me.get("user_id"):
        user_id = urllib.parse.quote(str(me["user_id"]), safe="")
        shop = get(f"/users/{user_id}/shops", creds, tokens["ETSY_ACCESS_TOKEN"])
        shop_id = shop.get("shop_id")
    if not shop_id:
        raise RuntimeError("Authorization was saved, but no shop was found for this account.")
    with cfg.lock():
        credentials.save(cfg, {"ETSY_SHOP_ID": str(shop_id)})
    print(f"OK: marketplace authorization saved for shop {shop_id}.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("start", help="Create an authorization session and print its URL.")
    finish = sub.add_parser("complete", help="Exchange the captured code and discover the shop.")
    finish.add_argument("--redirect-stdin", action="store_true", help="Read the full redirect URL from standard input.")
    args = parser.parse_args()
    try:
        if args.command == "start":
            return start()
        return complete(sys.stdin.readline() if args.redirect_stdin else None)
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
