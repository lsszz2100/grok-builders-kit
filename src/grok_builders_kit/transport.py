"""HTTP transport used by the client.

The package ships with a stdlib transport (``UrllibTransport``) so it runs
anywhere Python runs, and exposes the :class:`Transport` protocol so tests,
proxies, or corporate egress layers can substitute their own without touching
client logic.
"""

from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Iterator, Mapping, Protocol, Tuple

from .errors import GrokNetworkError, GrokTimeout


@dataclass(frozen=True)
class HttpResponse:
    """A fully buffered HTTP response."""

    status: int
    headers: Mapping[str, str] = field(default_factory=dict)
    body: bytes = b""

    def json(self):
        if not self.body:
            return None
        return json.loads(self.body.decode("utf-8"))


class Transport(Protocol):  # pragma: no cover - structural typing only
    def post(
        self,
        url: str,
        body: bytes,
        headers: Mapping[str, str],
        timeout: float,
    ) -> HttpResponse:
        ...

    def get(
        self,
        url: str,
        headers: Mapping[str, str],
        timeout: float,
    ) -> HttpResponse:
        ...

    def post_stream(
        self,
        url: str,
        body: bytes,
        headers: Mapping[str, str],
        timeout: float,
    ) -> Tuple[int, Mapping[str, str], Iterator[bytes]]:
        ...


def _headers_map(headers) -> Mapping[str, str]:
    if headers is None:
        return {}
    return {str(k): str(v) for k, v in headers.items()}


class UrllibTransport:
    """Default transport built only on the Python standard library."""

    def __init__(self) -> None:
        self._opener = urllib.request.build_opener()

    # -- helpers ---------------------------------------------------------
    def _request(self, request: urllib.request.Request, timeout: float):
        try:
            return self._opener.open(request, timeout=timeout)
        except urllib.error.HTTPError as exc:  # a real response with an error status
            try:
                body = exc.read()
            finally:
                exc.close()
            return HttpResponse(
                status=exc.code, headers=_headers_map(exc.headers), body=body
            )
        except urllib.error.URLError as exc:
            reason = exc.reason
            if isinstance(reason, (socket.timeout, TimeoutError)):
                raise GrokTimeout(f"request timed out after {timeout}s") from exc
            raise GrokNetworkError(f"network error: {reason}") from exc
        except (socket.timeout, TimeoutError) as exc:
            raise GrokTimeout(f"request timed out after {timeout}s") from exc
        except OSError as exc:
            raise GrokNetworkError(f"network error: {exc}") from exc

    @staticmethod
    def _to_response(raw) -> HttpResponse:
        if isinstance(raw, HttpResponse):
            return raw
        try:
            body = raw.read()
        finally:
            raw.close()
        return HttpResponse(
            status=getattr(raw, "status", 200),
            headers=_headers_map(getattr(raw, "headers", None)),
            body=body,
        )

    # -- Transport -------------------------------------------------------
    def get(self, url: str, headers: Mapping[str, str], timeout: float) -> HttpResponse:
        request = urllib.request.Request(url, headers=dict(headers), method="GET")
        return self._to_response(self._request(request, timeout))

    def post(
        self,
        url: str,
        body: bytes,
        headers: Mapping[str, str],
        timeout: float,
    ) -> HttpResponse:
        request = urllib.request.Request(
            url, data=body, headers=dict(headers), method="POST"
        )
        return self._to_response(self._request(request, timeout))

    def post_stream(
        self,
        url: str,
        body: bytes,
        headers: Mapping[str, str],
        timeout: float,
    ) -> Tuple[int, Mapping[str, str], Iterator[bytes]]:
        request = urllib.request.Request(
            url, data=body, headers=dict(headers), method="POST"
        )
        raw = self._request(request, timeout)
        if isinstance(raw, HttpResponse):
            # An error status came back; hand the buffered body to the caller.
            return raw.status, raw.headers, iter([raw.body])

        status = getattr(raw, "status", 200)
        response_headers = _headers_map(getattr(raw, "headers", None))

        def lines() -> Iterator[bytes]:
            try:
                for line in raw:
                    yield line
            finally:
                raw.close()

        return status, response_headers, lines()
