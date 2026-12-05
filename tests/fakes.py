"""Shared test doubles: no network, no API key, deterministic time."""

from __future__ import annotations

import json
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple


class FakeResponse:
    """Mirrors transport.HttpResponse without importing the package under test."""

    def __init__(self, status: int, payload: Any = None, headers: Optional[Mapping[str, str]] = None):
        self.status = status
        self.headers = dict(headers or {})
        if payload is None:
            self.body = b""
        elif isinstance(payload, (bytes, bytearray)):
            self.body = bytes(payload)
        else:
            self.body = json.dumps(payload).encode("utf-8")


class FakeTransport:
    """Queued transport: each call pops the next scripted outcome."""

    def __init__(self, outcomes: Sequence[Any] = ()):  # outcomes: FakeResponse | Exception
        self.outcomes: List[Any] = list(outcomes)
        self.calls: List[Dict[str, Any]] = []
        self.stream_calls: List[Dict[str, Any]] = []

    def _next(self, entry: Dict[str, Any]) -> FakeResponse:
        if not self.outcomes:
            raise AssertionError("FakeTransport ran out of scripted outcomes")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    def post(self, url: str, body: bytes, headers: Mapping[str, str], timeout: float) -> FakeResponse:
        self.calls.append(
            {
                "url": url,
                "payload": json.loads(body.decode("utf-8")),
                "headers": dict(headers),
                "timeout": timeout,
            }
        )
        return self._next(self.calls[-1])

    def get(self, url: str, headers: Mapping[str, str], timeout: float) -> FakeResponse:
        self.calls.append({"url": url, "headers": dict(headers), "method": "GET"})
        return self._next(self.calls[-1])

    def post_stream(
        self,
        url: str,
        body: bytes,
        headers: Mapping[str, str],
        timeout: float,
    ) -> Tuple[int, Mapping[str, str], Iterable[bytes]]:
        self.stream_calls.append(
            {
                "url": url,
                "payload": json.loads(body.decode("utf-8")),
                "headers": dict(headers),
            }
        )
        if not self.outcomes:
            raise AssertionError("FakeTransport ran out of scripted outcomes")
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        status = outcome.status
        return status, outcome.headers, iter(outcome.body.splitlines(keepends=True))


def responses_payload(
    text: str = "hello",
    *,
    citations: Optional[Sequence[str]] = None,
    model: str = "grok-4.7",
    response_id: str = "resp_123",
) -> Dict[str, Any]:
    """A minimal but realistic Responses API payload."""

    return {
        "id": response_id,
        "object": "response",
        "model": model,
        "output": [
            {
                "type": "message",
                "role": "assistant",
                "content": [
                    {
                        "type": "output_text",
                        "text": text,
                        "annotations": [
                            {"type": "url_citation", "url": url} for url in (citations or [])
                        ],
                    }
                ],
            }
        ],
        "citations": list(citations or []),
        "usage": {"input_tokens": 12, "output_tokens": 34, "total_tokens": 46},
    }


def sse(event_type: str, payload: Mapping[str, Any]) -> bytes:
    body = dict(payload)
    body.setdefault("type", event_type)
    return f"event: {event_type}\ndata: {json.dumps(body)}\n\n".encode("utf-8")


class StubGrok:
    """Stands in for client.Grok where the tool layer is under test."""

    def __init__(self, text: str = "stub answer", citations: Optional[Sequence[str]] = None):
        self.text = text
        self.citations = list(citations or [])
        self.calls: List[Tuple[str, Dict[str, Any]]] = []

    def ask(self, prompt: str, **options: Any):
        self.calls.append(("ask", {"prompt": prompt, **options}))
        return _StubResponse(self.text, self.citations)

    def research(self, question: str, domains: Optional[Sequence[str]] = None, **options: Any):
        self.calls.append(("research", {"question": question, "domains": domains, **options}))
        return _StubResponse(self.text, self.citations)

    def review_code(self, code: str, **options: Any):
        self.calls.append(("review_code", {"code": code, **options}))
        return {
            "verdict": "request-changes",
            "summary": "One blocker.",
            "findings": [
                {
                    "severity": "blocker",
                    "location": "a.py:1",
                    "issue": "mutable default",
                    "why": "state leaks between calls",
                    "fix": "use None",
                }
            ],
        }


class _StubResponse:
    def __init__(self, text: str, citations: Sequence[str]):
        self.text = text
        self.citations = list(citations)
        self.model = "grok-4.7"
        self.id = "stub"
        self.usage: Dict[str, Any] = {}
        self.raw: Dict[str, Any] = {}
