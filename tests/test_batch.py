"""Offline batch CLI tests."""

import io
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fakes import FakeResponse, FakeTransport, responses_payload

from grok_builders_kit.cli import main


class BatchTests(unittest.TestCase):
    def invoke(self, data, *flags, outcomes=(), path="-", key="test"):
        self.transport = FakeTransport(outcomes)
        out, err = io.StringIO(), io.StringIO()
        argv = [
            "--model",
            "demo",
            "--base-url",
            "https://example.test",
            "--timeout",
            "7",
            "--retries",
            "0",
            "batch",
            path,
            *flags,
        ]
        with (
            patch.dict(os.environ, {"XAI_API_KEY": key}),
            patch("grok_builders_kit.client.UrllibTransport", return_value=self.transport),
        ):
            code = main(argv, stdin=io.StringIO(data), stdout=out, stderr=err)
        return code, [json.loads(line) for line in out.getvalue().splitlines()], err.getvalue()

    def test_stdin_success(self):
        first = responses_payload("one")
        data = '# comment\n\n{"id":"a","prompt":"first"}\n{"prompt":"second"}'
        code, rows, err = self.invoke(
            data, outcomes=[FakeResponse(200, first), FakeResponse(200, {"output_text": "two"})]
        )
        self.assertEqual((code, err), (0, "2 ok, 0 failed\n"))
        self.assertEqual(
            rows,
            [
                {"id": "a", "ok": True, "text": "one", "usage": first["usage"]},
                {"id": None, "ok": True, "text": "two"},
            ],
        )
        calls = self.transport.calls
        self.assertEqual([c["payload"]["input"][-1]["content"] for c in calls], ["first", "second"])
        self.assertEqual(calls[0]["url"], "https://example.test/responses")
        self.assertEqual(calls[0]["timeout"], 7)

    def test_bad_lines_keep_physical_numbers(self):
        data = '\n# skip\n{\n{"id":"b"}\n{"prompt":"valid"}'
        code, rows, err = self.invoke(data, outcomes=[FakeResponse(200, responses_payload())])
        self.assertEqual((code, err), (1, "1 ok, 2 failed\n"))
        self.assertIn("line 3", rows[0]["error"])
        self.assertEqual(rows[0]["error_type"], "GrokParseError")
        self.assertEqual(rows[1]["id"], "b")
        self.assertIn("line 4: missing prompt", rows[1]["error"])
        self.assertTrue(rows[2]["ok"])

    def test_api_failure_and_fail_fast(self):
        for fast in (False, True):
            with self.subTest(fast=fast):
                flags = ["--fail-fast"] if fast else []
                code, rows, err = self.invoke(
                    '{"prompt":"x","id":"a"}\n{"prompt":"y"}',
                    *flags,
                    outcomes=[
                        FakeResponse(503, {"error": "busy"}),
                        FakeResponse(200, responses_payload()),
                    ],
                )
                self.assertEqual(code, 1)
                self.assertEqual(
                    rows[0],
                    {
                        "id": "a",
                        "ok": False,
                        "error": "line 1: [503] busy",
                        "error_type": "GrokServerError",
                    },
                )
                self.assertEqual(len(self.transport.calls), 1 if fast else 2)
                self.assertEqual(err, f"{int(not fast)} ok, 1 failed\n")

    def test_dry_run_without_key(self):
        data = "\n".join(
            json.dumps(
                dict(
                    prompt="q",
                    web=True,
                    domains=domains,
                    preset="research-brief",
                    system="custom",
                    x_search=True,
                    temperature=0,
                    max_tokens=16,
                )
            )
            for domains in ("a, b", ["a", "b"])
        )
        code, bodies, err = self.invoke(data, "--dry-run", key="")
        self.assertEqual((code, err), (0, "2 ok, 0 failed\n"))
        self.assertEqual(self.transport.calls, [])
        self.assertEqual(bodies[0], bodies[1])
        body = bodies[0]
        self.assertEqual(body["model"], "demo")
        self.assertEqual(body["input"][0]["content"], "custom")
        self.assertEqual(body["max_output_tokens"], 16)
        self.assertEqual(body["temperature"], 0)
        self.assertEqual(
            body["tools"],
            [{"type": "web_search", "allowed_domains": ["a", "b"]}, {"type": "x_search"}],
        )

    def test_global_dry_run(self):
        out = io.StringIO()
        code = main(
            ["--dry-run", "batch", "-"],
            stdin=io.StringIO('{"prompt":"test"}'),
            stdout=out,
            stderr=io.StringIO(),
        )
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out.getvalue())["input"][-1]["content"], "test")

    def test_files(self):
        with tempfile.TemporaryDirectory(dir=".") as directory:
            source = Path(directory) / "input"
            target = Path(directory) / "output"
            source.write_text('{"prompt":"q"}', encoding="utf-8")
            code, rows, err = self.invoke(
                "",
                "--out",
                str(target),
                path=str(source),
                outcomes=[FakeResponse(200, responses_payload())],
            )
            self.assertEqual((code, rows, err), (0, [], "1 ok, 0 failed\n"))
            self.assertEqual(json.loads(target.read_text(encoding="utf-8"))["text"], "hello")
            self.assertEqual(self.invoke("", "--out", str(source), path=str(source))[0], 2)
            self.assertEqual(json.loads(source.read_text(encoding="utf-8"))["prompt"], "q")

    def test_malformed_and_oversized_records(self):
        data = "\n".join(
            [
                "x" * 2200000,
                "[" * 2000,
                "null",
                '{"prompt":"q","max_tokens":true}',
                '{"prompt":"q","temperature":1e999}',
                '{"prompt":"q","domains":[1]}',
                '{"prompt":"ok"}',
            ]
        )
        code, rows, err = self.invoke(data, outcomes=[FakeResponse(200, responses_payload())])
        self.assertEqual((code, err), (1, "1 ok, 6 failed\n"))
        self.assertTrue(rows[-1]["ok"])
