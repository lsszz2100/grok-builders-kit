"""Exception taxonomy for the Grok API client.

Every failure the client can raise derives from :class:`GrokError`, so callers
can wrap a whole call site in one ``except`` and still branch on the specific
class when they need to (retry, prompt the user, fail the build, ...).
"""

from __future__ import annotations

import json
from typing import Any, Mapping, Optional


class GrokError(Exception):
    """Base class for every error raised by this package."""


class GrokConfigError(GrokError):
    """The client is misconfigured (missing API key, bad base URL, ...)."""


class GrokNetworkError(GrokError):
    """The request never produced an HTTP response."""


class GrokTimeout(GrokNetworkError):
    """The request timed out before a response arrived."""


class GrokParseError(GrokError):
    """A response arrived but could not be decoded into the expected shape."""


class GrokAPIError(GrokError):
    """The API answered with a non-2xx status."""

    def __init__(
        self,
        message: str,
        *,
        status: Optional[int] = None,
        code: Optional[str] = None,
        payload: Any = None,
        retry_after: Optional[float] = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.payload = payload
        self.retry_after = retry_after

    def __str__(self) -> str:  # pragma: no cover - trivial formatting
        if self.status is None:
            return self.message
        return f"[{self.status}] {self.message}"


class GrokAuthError(GrokAPIError):
    """401/403 - the API key is missing, invalid, or lacks access."""


class GrokBadRequest(GrokAPIError):
    """400/404/422 - the request itself was rejected."""


class GrokRateLimitError(GrokAPIError):
    """429 - too many requests; ``retry_after`` carries the server's hint."""


class GrokServerError(GrokAPIError):
    """5xx - the API failed while handling a valid request."""


_RETRY_AFTER_HEADERS = ("retry-after", "x-ratelimit-reset-requests")


def _header(headers: Optional[Mapping[str, str]], name: str) -> Optional[str]:
    if not headers:
        return None
    for key, value in headers.items():
        if key.lower() == name:
            return value
    return None


def parse_retry_after(headers: Optional[Mapping[str, str]]) -> Optional[float]:
    """Return the server's requested back-off in seconds, if it sent one."""

    for name in _RETRY_AFTER_HEADERS:
        raw = _header(headers, name)
        if not raw:
            continue
        try:
            return max(0.0, float(raw))
        except (TypeError, ValueError):
            # Some servers send an HTTP date; we do not need that precision.
            continue
    return None


def _decode(body: bytes) -> Any:
    if not body:
        return None
    try:
        return json.loads(body.decode("utf-8", errors="replace"))
    except (ValueError, UnicodeDecodeError):
        return None


def extract_error_message(payload: Any, fallback: str) -> str:
    """Pull a human readable message out of the API's error envelope."""

    if isinstance(payload, Mapping):
        error = payload.get("error")
        if isinstance(error, Mapping):
            for key in ("message", "detail", "code"):
                value = error.get(key)
                if isinstance(value, str) and value.strip():
                    return value.strip()
        if isinstance(error, str) and error.strip():
            return error.strip()
        for key in ("message", "detail"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value.strip()
    if isinstance(payload, list) and payload:
        first = payload[0]
        if isinstance(first, Mapping):
            return extract_error_message(first, fallback)
    return fallback


def error_from_response(
    status: int,
    body: bytes,
    headers: Optional[Mapping[str, str]] = None,
) -> GrokAPIError:
    """Map an HTTP status onto the matching exception class."""

    payload = _decode(body)
    message = extract_error_message(payload, f"request failed with status {status}")
    code = None
    if isinstance(payload, Mapping):
        error = payload.get("error")
        if isinstance(error, Mapping) and isinstance(error.get("code"), str):
            code = error["code"]
        elif isinstance(payload.get("code"), str):
            code = payload["code"]

    kwargs = dict(status=status, code=code, payload=payload)
    if status in (401, 403):
        return GrokAuthError(message, **kwargs)
    if status == 429:
        return GrokRateLimitError(
            message, retry_after=parse_retry_after(headers), **kwargs
        )
    if 500 <= status <= 599:
        return GrokServerError(message, **kwargs)
    return GrokBadRequest(message, **kwargs)
