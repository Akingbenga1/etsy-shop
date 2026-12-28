#!/usr/bin/env python3
"""Capture a verified OAuth callback without exposing authorization codes."""

from __future__ import annotations

import argparse
import html
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

from oauth_connect import capture, load_session, session_path
from shared.storage import read_json


class CallbackHandler(BaseHTTPRequestHandler):
    server_version = "OAuthCallback"
    sys_version = ""

    def respond(self, status: int, message: str) -> None:
        body = (
            "<!doctype html><html><head><meta charset=\"utf-8\">"
            "<title>Authorization</title></head><body><p>"
            + html.escape(message)
            + "</p></body></html>"
        ).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        try:
            session = load_session()
            expected = urllib.parse.urlsplit(session["redirect_uri"]).path or "/"
            if parsed.path != expected:
                self.respond(404, "Not found.")
                return
            capture(parsed.query)
        except (RuntimeError, ValueError, OSError):
            self.respond(400, "Invalid or expired authorization callback. Return to the agent to start again.")
            return
        self.server.received = True  # type: ignore[attr-defined]
        self.respond(200, "Authorization response received. You can close this tab and return to the agent.")

    def log_message(self, fmt: str, *args) -> None:
        return


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=3003)
    args = parser.parse_args()
    try:
        session = load_session()
        with HTTPServer(("127.0.0.1", args.port), CallbackHandler) as server:
            server.timeout = 1
            server.received = False  # type: ignore[attr-defined]
            print(f"Listening on http://127.0.0.1:{args.port} for the registered authorization callback.", flush=True)
            while not server.received and time.time() < float(session["expires_at"]):  # type: ignore[attr-defined]
                server.handle_request()
            if not server.received:  # type: ignore[attr-defined]
                print("FAIL: authorization callback timed out.", file=sys.stderr)
                return 1
        if session_path().is_file() and read_json(session_path()).get("error"):
            print("FAIL: authorization was denied.", file=sys.stderr)
            return 1
        print("OK: authorization response saved privately. Run oauth_connect.py complete.")
        return 0
    except KeyboardInterrupt:
        return 130
    except (RuntimeError, ValueError, OSError) as exc:
        print(f"FAIL: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
