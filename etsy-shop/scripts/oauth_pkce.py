#!/usr/bin/env python3
"""Generate PKCE code_verifier and code_challenge for Etsy OAuth."""

import base64
import hashlib
import secrets


def main() -> None:
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(32)).rstrip(b"=").decode()
    digest = hashlib.sha256(verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    print("code_verifier:", verifier)
    print("code_challenge:", challenge)
    print("code_challenge_method: S256")


if __name__ == "__main__":
    main()
