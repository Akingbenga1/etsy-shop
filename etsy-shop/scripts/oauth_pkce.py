#!/usr/bin/env python3
"""Generate PKCE values for an authorization request."""

import base64
import hashlib
import json
import secrets


def generate() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def main() -> None:
    # The integrated connection script stores these values privately.
    # This standalone command prints only the public challenge.
    verifier, challenge = generate()
    from oauth_store import config
    from shared.storage import now, write_json

    path = config().token_file.parent / "etsy-pkce.json"
    write_json(path, {"code_verifier": verifier, "created_at": now()})
    print(json.dumps({
        "code_challenge": challenge,
        "code_challenge_method": "S256",
        "private_session_file": str(path),
    }, indent=2))


if __name__ == "__main__":
    main()
