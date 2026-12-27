"""Offline interactive CLI tests."""

from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fakes import FakeResponse, FakeTransport, responses_payload, sse
from test_cli import run

from grok_builders_kit import Grok
from grok_builders_kit._chat import MAX_HISTORY_MESSAGES, _trim_history
from grok_builders_kit.cli import main


def answer(text):
    return FakeResponse(200, responses_payload(text))


class ChatTests(unittest.TestCase):
    def chat(self, lines, responses, *flags):
        self.transport = FakeTransport(responses)
        client = Grok(api_key="xai-test", transport=self.transport)
        with mock.patch("grok_builders_kit.cli._client", return_value=client):
            return run(["chat", *flags], lines)

    def payload(self, index=-1):
        return self.transport.calls[index]["payload"]

    def test_preview(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            code, out, err = run(["--model", "demo", "chat", "--dry-run", "--web",
                                  "--x-search", "--temperature", "0", "--max-tokens", "9"],
                                 "안녕\n  \n다음")
        self.assertEqual((code, err), (0, ""))
        first, second = map(json.loads, out.splitlines())
        self.assertEqual(first["url"], "https://api.grok.com/v1/responses")
        body = second["json"]
        self.assertEqual(body["input"], [{"role": "user", "content": "안녕"},
                                         {"role": "assistant", "content": "(dry-run)"},
                                         {"role": "user", "content": "다음"}])
        self.assertEqual((body["model"], body["temperature"], body["max_output_tokens"],
                          len(body["tools"])), ("demo", 0, 9, 2))

    def test_two_turns(self):
        first = FakeResponse(200, responses_payload("A", citations=["https://example.org"]))
        code, out, err = self.chat("a\nb", [first, answer("B")], "--system", "S")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, "A\n\nSources:\n- https://example.org\nB\n")
        self.assertEqual([m["content"] for m in self.payload()["input"]], ["S", "a", "A", "b"])

    def test_reset(self):
        for cmd in ("/reset", "/new"):
            _, out, _ = self.chat(f"a\n/history\n{cmd}\nb", [answer("A"), answer("B")])
            self.assertIn("1 turn", out)
            self.assertEqual(self.payload()["input"], [{"role": "user", "content": "b"}])

    def test_exit(self):
        for end in ("/quit", "/exit"):
            self.assertEqual(self.chat(f"\n{end}\nignored", []), (0, "", ""))

    def test_help(self):
        code, out, err = self.chat("/bad\n/help", [])
        self.assertEqual(code, 0)
        self.assertIn("unknown command", err)
        self.assertIn("/save", out)

    def test_settings(self):
        _, out, err = self.chat('/model X\n/model\n/preset code-review\n/preset bogus\n'
                                '/preset\n/system be brief\n/system\na\n/system ""\nb',
                                [answer("A"), answer("B")])
        self.assertIn("bogus", err)
        self.assertIn("X\nX\ncode-review\ncode-review", out)
        self.assertIn("(none)", out)
        self.assertEqual(self.payload()["model"], "X")
        self.assertEqual(self.payload(0)["input"][0]["content"], "be brief")
        self.assertEqual(self.payload()["input"][0]["role"], "system")
        self.assertNotEqual(self.payload()["input"][0]["content"], "be brief")

    def test_stream(self):
        body = b"".join(sse("response.output_text.delta", {"delta": t}) for t in "AB")
        result = self.chat("a\nb", [FakeResponse(200, body)] * 2, "--stream")
        self.assertEqual(result, (0, "AB\nAB\n", ""))
        items = self.transport.stream_calls[1]["payload"]["input"]
        self.assertEqual(items[1], {"role": "assistant", "content": "AB"})

    def test_recovery(self):
        denied = FakeResponse(401, {"error": {"message": "invalid key xai-test"}})
        code, out, err = self.chat("a\nb", [denied, answer("B")])
        self.assertEqual((code, out), (0, "B\n"))
        self.assertIn("grok-kit:", err)
        self.assertNotIn("xai-test", err)
        self.assertEqual(len(self.payload()["input"]), 1)

    def test_failure(self):
        self.assertEqual(self.chat("a", [FakeResponse(401)])[0], 1)
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(run(["chat"], "a")[0], 2)

    def test_save(self):
        with tempfile.TemporaryDirectory() as directory:
            full = Path(directory, "all.md")
            part = Path(directory, "one turn.md")
            self.chat(f"질문\n/save {part}\nb", [answer("답"), answer("B")], "--save", str(full))
            for count, path in enumerate((part, full), 1):
                data = path.read_text(encoding="utf-8")
                self.assertTrue(data.startswith("# Grok chat\n\n- model: "))
                self.assertIn(f"- turns: {count}\n\n## You\n질문\n\n## Grok\n답", data)
                self.assertNotIn("xai-test", data)
                self.assertNotIn("Authorization", data)

    def test_save_errors(self):
        code, out, err = self.chat("/save\n/save .\na", [answer("A")])
        self.assertEqual((code, out), (0, "A\n"))
        self.assertIn("--save", err)
        self.assertIn("cannot save", err)

    def test_trim(self):
        items = [{"role": role, "content": str(i)} for i in range(24)
                 for role in ("user", "assistant")]
        self.assertEqual(MAX_HISTORY_MESSAGES, 40)
        self.assertEqual(_trim_history(items), items[8:])
        self.assertEqual(_trim_history(items[:2]), items[:2])

    def test_long_line(self):
        code, out, err = self.chat("x" * 90000 + "\na", [answer("A")])
        self.assertEqual((code, out), (0, "A\n"))
        self.assertEqual(err.count("32768"), 1)
        self.assertEqual(self.payload()["input"][0]["content"], "a")

    def test_tty(self):
        stdin = io.StringIO("/quit")
        stdin.isatty = lambda: True
        err = io.StringIO()
        main(["chat"], stdin=stdin, stdout=io.StringIO(), stderr=err)
        self.assertEqual(err.getvalue(), "you> ")
