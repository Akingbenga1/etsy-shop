#!/usr/bin/env python3
"""Minimal OAuth callback server — captures Etsy authorization code from redirect."""

from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlparse

CAPTURED: dict[str, str] = {}


class CallbackHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        params = parse_qs(parsed.query)
        code = params.get("code", [""])[0]
        error = params.get("error", [""])[0]

        if code:
            CAPTURED["code"] = code
            body = f"<h1>Authorization code captured</h1><p><code>{code}</code></p><p>You can close this tab and return to Cursor.</p>"
            print(f"\nOK: authorization code = {code}\n")
        elif error:
            CAPTURED["error"] = error
            body = f"<h1>OAuth error</h1><p>{error}</p>"
            print(f"\nFAIL: OAuth error = {error}\n")
        else:
            body = "<h1>Waiting for Etsy redirect</h1><p>No code in URL yet.</p>"

        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(body.encode())

    def log_message(self, fmt: str, *args) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser(description="Etsy OAuth callback listener")
    parser.add_argument("--port", type=int, default=3003)
    args = parser.parse_args()
    server = HTTPServer(("127.0.0.1", args.port), CallbackHandler)
    print(f"Listening on http://127.0.0.1:{args.port}/oauth/redirect")
    print("Expose with ngrok: ngrok http", args.port)
    print("Register in Etsy: https://YOUR-SUBDOMAIN.ngrok-free.app/oauth/redirect")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
