"""Bounded HTTP requests with retries for safe operations."""

from __future__ import annotations

import http.client
import json
import random
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any

RETRYABLE = {408, 429, 500, 502, 503, 504}


class RequestError(RuntimeError):
    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        transient: bool = False,
        ambiguous: bool = False,
        code: str = "",
    ) -> None:
        super().__init__(message)
        self.status = status
        self.transient = transient
        self.ambiguous = ambiguous
        self.code = code


def retry_after(headers: Any) -> float | None:
    if not headers:
        return None
    value = headers.get("Retry-After")
    if not value:
        return None
    try:
        return max(0.0, float(value))
    except ValueError:
        try:
            date = parsedate_to_datetime(value)
            if date.tzinfo is None:
                date = date.replace(tzinfo=timezone.utc)
            return max(0.0, (date - datetime.now(timezone.utc)).total_seconds())
        except (TypeError, ValueError, OverflowError):
            return None


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Avoid forwarding credentials to another destination.
        return None


def request_json(
    request: urllib.request.Request,
    *,
    timeout: float = 30,
    attempts: int = 4,
    max_delay: float = 60,
) -> Any:
    method = request.get_method().upper()
    safe = method in {"GET", "HEAD", "OPTIONS"}
    opener = urllib.request.build_opener(_NoRedirect())
    for attempt in range(attempts):
        headers = None
        try:
            with opener.open(request, timeout=timeout) as response:
                body = response.read()
            try:
                return json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                error = RequestError(
                    "Service returned an invalid JSON response.",
                    transient=safe,
                    ambiguous=not safe,
                )
                error.__cause__ = exc
        except urllib.error.HTTPError as exc:
            headers = exc.headers
            code = ""
            try:
                payload = json.loads(exc.read(65536).decode("utf-8", errors="replace"))
                if isinstance(payload, dict):
                    candidate = payload.get("code") or payload.get("error") or ""
                    if isinstance(candidate, str) and len(candidate) <= 80 and candidate.replace("_", "").isalnum():
                        code = candidate
            except (OSError, ValueError, http.client.HTTPException):
                pass
            finally:
                exc.close()
            status = exc.code
            transient = status in RETRYABLE
            error = RequestError(
                f"HTTP {status}" + (f" ({code})" if code else ""),
                status=status,
                transient=transient,
                ambiguous=not safe and (status == 408 or status >= 500),
                code=code,
            )
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError, http.client.HTTPException) as exc:
            error = RequestError(
                f"Network error ({type(exc).__name__}).",
                transient=True,
                ambiguous=not safe,
            )

        # A 429 response means the service rejected the request before processing it.
        can_retry = (safe and error.transient) or (not safe and error.status == 429)
        if not can_retry or attempt + 1 >= attempts:
            raise error
        delay = retry_after(headers)
        if delay is not None and delay > max_delay:
            raise error
        if delay is None:
            delay = min(max_delay, (2**attempt) + random.uniform(0, 0.5))
        time.sleep(delay)
    raise RequestError("Request attempts exhausted.")
