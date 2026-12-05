"""Server-sent-events streaming: delta extraction, legacy shape, error paths."""

from __future__ import annotations

import pathlib
import sys
import unittest

_ROOT = pathlib.Path(__file__).resolve().parent
for _path in (str(_ROOT.parent / "src"), str(_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from fakes import FakeResponse, FakeTransport, sse  # noqa: E402

from grok_builders_kit import Grok  # noqa: E402
from grok_builders_kit.errors import GrokServerError  # noqa: E402


def make_client(outcomes=(), **kwargs):
    slept = []
    transport = FakeTransport(outcomes)
    client = Grok(
        api_key="test-key",
        transport=transport,
        sleep=slept.append,
        base_backoff=0.01,
        **kwargs,
    )
    return client, transport, slept


def stream_body(chunks, *, close=True):
    parts = [sse("response.created", {"id": "resp_1"})]
    for chunk in chunks:
        parts.append(sse("response.output_text.delta", {"delta": chunk}))
    parts.append(sse("response.completed", {"id": "resp_1"}))
    if close:
        parts.append(b"data: [DONE]\n\n")
    return b"".join(parts)


class StreamingTests(unittest.TestCase):
    def test_stream_text_concatenates_deltas(self):
        client, transport, _ = make_client([FakeResponse(200, stream_body(["Hel", "lo", "!"]))])
        self.assertEqual("".join(client.stream_text("hi")), "Hello!")
        payload = transport.stream_calls[0]["payload"]
        self.assertIs(payload["stream"], True)
        self.assertEqual(payload["input"][-1]["content"], "hi")
        self.assertEqual(transport.stream_calls[0]["headers"]["Accept"], "text/event-stream")

    def test_stream_events_expose_type_and_delta(self):
        client, _, _ = make_client([FakeResponse(200, stream_body(["a"]))])
        events = list(client.ask_stream("hi"))
        kinds = [event.type for event in events]
        self.assertIn("response.created", kinds)
        self.assertIn("response.output_text.delta", kinds)
        self.assertEqual([e.delta for e in events if e.delta], ["a"])

    def test_stream_stops_at_done_marker(self):
        client, _, _ = make_client([FakeResponse(200, stream_body(["x"]))])
        events = list(client.ask_stream("hi"))
        self.assertEqual(events[-1].type, "response.completed")

    def test_stream_ignores_comments_and_blank_events(self):
        body = (
            b": keep-alive\n\n"
            b'data: {"type": "response.output_text.delta", "delta": "ok"}\n\n'
            b"data: [DONE]\n\n"
        )
        client, _, _ = make_client([FakeResponse(200, body)])
        self.assertEqual("".join(client.stream_text("q")), "ok")

    def test_stream_handles_legacy_chat_completion_chunks(self):
        body = (
            b'data: {"choices": [{"delta": {"content": "leg"}}]}\n\n'
            b'data: {"choices": [{"delta": {"content": "acy"}}]}\n\n'
            b"data: [DONE]\n\n"
        )
        client, _, _ = make_client([FakeResponse(200, body)])
        self.assertEqual("".join(client.stream_text("q")), "legacy")

    def test_stream_skips_unparseable_frames(self):
        body = b'data: {oops}\n\ndata: {"type": "response.output_text.delta", "delta": "v"}\n\n'
        client, _, _ = make_client([FakeResponse(200, body)])
        self.assertEqual("".join(client.stream_text("q")), "v")

    def test_stream_retries_on_rate_limit(self):
        client, transport, slept = make_client(
            [
                FakeResponse(429, {"error": {"message": "slow"}}, {"Retry-After": "1"}),
                FakeResponse(200, stream_body(["again"])),
            ]
        )
        self.assertEqual("".join(client.stream_text("q")), "again")
        self.assertEqual(len(transport.stream_calls), 2)
        self.assertEqual(slept, [1.0])

    def test_stream_raises_after_exhausted_server_errors(self):
        client, _, _ = make_client(
            [FakeResponse(502, {"error": {"message": "bad gateway"}}) for _ in range(2)],
            max_retries=1,
        )
        with self.assertRaises(GrokServerError):
            list(client.stream_text("q"))

    def test_stream_error_event_raises_api_error(self):
        body = b'data: {"type": "error", "error": {"message": "content filter"}}\n\n'
        client, _, _ = make_client([FakeResponse(200, body)])
        with self.assertRaises(Exception) as ctx:
            list(client.stream_text("q"))
        self.assertIn("content filter", str(ctx.exception))

    def test_stream_uses_preset_options(self):
        client, transport, _ = make_client([FakeResponse(200, stream_body(["x"]))])
        list(client.stream_text("q", preset="research-brief"))
        payload = transport.stream_calls[0]["payload"]
        self.assertIn({"type": "web_search"}, payload["tools"])


if __name__ == "__main__":
    unittest.main()
