"""CLI surface: dry-run payloads, exit codes, and human output."""

from __future__ import annotations

import contextlib
import io
import json
import os
import pathlib
import sys
import unittest
from unittest import mock

_ROOT = pathlib.Path(__file__).resolve().parent
for _path in (str(_ROOT.parent / "src"), str(_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from fakes import FakeResponse, FakeTransport, responses_payload  # noqa: E402

from grok_builders_kit import Grok, list_presets  # noqa: E402
from grok_builders_kit.cli import main  # noqa: E402


def run(argv, stdin_text=""):
    out, err = io.StringIO(), io.StringIO()
    code = main(argv, stdin=io.StringIO(stdin_text), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


class DryRunTests(unittest.TestCase):
    def test_ask_dry_run_prints_the_request_body_without_a_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            code, out, _ = run(["ask", "hello grok", "--dry-run"])
        self.assertEqual(code, 0)
        body = json.loads(out)
        self.assertEqual(body["url"], "https://api.grok.com/v1/responses")
        self.assertEqual(body["json"]["model"], "grok-4.7")
        self.assertIs(body["json"]["store"], False)
        self.assertEqual(body["json"]["input"][-1], {"role": "user", "content": "hello grok"})

    def test_ask_dry_run_with_preset_web_and_tokens(self):
        code, out, _ = run(
            [
                "ask",
                "news",
                "--preset",
                "research-brief",
                "--web",
                "--domains",
                "x.ai, docs.x.ai, a, b, c, d",
                "--max-tokens",
                "300",
                "--temperature",
                "0.1",
                "--dry-run",
            ]
        )
        self.assertEqual(code, 0)
        payload = json.loads(out)["json"]
        self.assertEqual(payload["max_output_tokens"], 300)
        self.assertEqual(payload["temperature"], 0.1)
        self.assertEqual(
            payload["tools"][0], {"type": "web_search", "allowed_domains": ["x.ai", "docs.x.ai", "a", "b", "c"]}
        )

    def test_review_dry_run_reads_stdin(self):
        code, out, _ = run(["review", "--dry-run", "--language", "python"], "def f(): pass")
        self.assertEqual(code, 0)
        payload = json.loads(out)["json"]
        self.assertEqual(payload["text"]["format"]["name"], "code_review")
        self.assertIn("def f(): pass", payload["input"][-1]["content"])

    def test_content_plan_dry_run_uses_content_brief_schema(self):
        code, out, _ = run(["content", "AI 강의", "--plan", "--dry-run"])
        self.assertEqual(code, 0)
        payload = json.loads(out)["json"]
        self.assertEqual(payload["text"]["format"]["name"], "content_brief")

    def test_extract_dry_run_uses_selected_schema(self):
        code, out, _ = run(["extract", "--schema", "research-brief", "--dry-run"], "text")
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["json"]["text"]["format"]["name"], "result")


class LivePathTests(unittest.TestCase):
    def _client_with(self, payload):
        client = Grok(
            api_key="test-key",
            transport=FakeTransport([FakeResponse(200, payload)]),
            sleep=lambda _: None,
        )
        return client

    def test_ask_prints_text_and_sources(self):
        client = self._client_with(
            responses_payload("Grok 4.7 is out.", citations=["https://x.ai/news"])
        )
        with mock.patch("grok_builders_kit.cli._client", return_value=client):
            code, out, _ = run(["ask", "what's new?"])
        self.assertEqual(code, 0)
        self.assertIn("Grok 4.7 is out.", out)
        self.assertIn("- https://x.ai/news", out)

    def test_ask_json_mode_is_machine_readable(self):
        client = self._client_with(responses_payload("done"))
        with mock.patch("grok_builders_kit.cli._client", return_value=client):
            code, out, _ = run(["ask", "q", "--json"])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["text"], "done")
        self.assertEqual(data["usage"]["total_tokens"], 46)

    def test_review_prints_structured_findings(self):
        body = {
            "verdict": "request-changes",
            "summary": "One blocker.",
            "findings": [
                {
                    "severity": "blocker",
                    "location": "app.py:12",
                    "issue": "unbounded retry",
                    "why": "calls the API forever",
                    "fix": "cap at 3",
                }
            ],
        }
        client = self._client_with(responses_payload(json.dumps(body)))
        with mock.patch("grok_builders_kit.cli._client", return_value=client):
            code, out, _ = run(["review", "-"], "while True: pass")
        self.assertEqual(code, 0)
        self.assertIn("Verdict: request-changes", out)
        self.assertIn("[blocker] app.py:12", out)
        self.assertIn("cap at 3", out)


class CommandTests(unittest.TestCase):
    def test_presets_lists_every_name(self):
        code, out, _ = run(["presets"])
        self.assertEqual(code, 0)
        self.assertIn("code-review", out)
        self.assertIn("research-brief", out)
        self.assertIn("[web]", out)

    def test_presets_json(self):
        code, out, _ = run(["presets", "--json"])
        self.assertEqual(code, 0)
        rows = json.loads(out)
        self.assertEqual({row["name"] for row in rows}, {r.name for r in list_presets()})

    def test_doctor_reports_missing_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            code, out, _ = run(["doctor"])
        self.assertEqual(code, 0)
        self.assertIn("XAI_API_KEY MISSING", out)

    def test_doctor_require_key_fails_without_key(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            code, _, _ = run(["doctor", "--require-key"])
        self.assertEqual(code, 2)

    def test_unknown_preset_exits_with_config_error(self):
        code, _, err = run(["ask", "x", "--preset", "nope", "--dry-run"])
        self.assertEqual(code, 2)
        self.assertIn("unknown preset", err)

    def test_missing_file_exits_two(self):
        code, _, err = run(["review", "does-not-exist.py", "--dry-run"])
        self.assertEqual(code, 2)
        self.assertIn("file not found", err)

    def test_version_flag(self):
        sink = io.StringIO()
        with contextlib.redirect_stdout(sink):
            with self.assertRaises(SystemExit) as ctx:
                main(["--version"], stdout=sink, stderr=io.StringIO())
        self.assertEqual(ctx.exception.code, 0)
        self.assertIn("grok-kit", sink.getvalue())

    def test_no_subcommand_is_a_usage_error(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                main([], stdout=io.StringIO(), stderr=io.StringIO())
        self.assertEqual(ctx.exception.code, 2)


if __name__ == "__main__":
    unittest.main()
