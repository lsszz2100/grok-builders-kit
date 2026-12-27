"""API host change, API-key variables, and image understanding (input_image parts)."""

from __future__ import annotations

import base64
import io
import json
import os
import pathlib
import sys
import tempfile
import unittest
from unittest import mock

_ROOT = pathlib.Path(__file__).resolve().parent
for _path in (str(_ROOT.parent / "src"), str(_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from fakes import FakeResponse, FakeTransport, StubGrok, responses_payload  # noqa: E402

from grok_builders_kit import ALT_API_KEY_ENV, DEFAULT_BASE_URL, Grok, image_part  # noqa: E402
from grok_builders_kit.cli import main  # noqa: E402
from grok_builders_kit.client import IMAGE_MAX_BYTES  # noqa: E402
from grok_builders_kit.errors import GrokConfigError  # noqa: E402
from grok_builders_kit.mcp_server import MCPServer  # noqa: E402

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
JPEG_BYTES = b"\xff\xd8\xff\xe0" + b"\x00" * 16


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    code = main(argv, stdin=io.StringIO(""), stdout=out, stderr=err)
    return code, out.getvalue(), err.getvalue()


class HostAndKeyTests(unittest.TestCase):
    def test_default_base_url_is_api_grok_com(self):
        self.assertEqual(DEFAULT_BASE_URL, "https://api.grok.com/v1")
        self.assertEqual(Grok(api_key="k").base_url, "https://api.grok.com/v1")

    def test_previous_api_x_ai_host_still_works_when_chosen_explicitly(self):
        transport = FakeTransport([FakeResponse(200, responses_payload("ok"))])
        client = Grok(api_key="k", base_url="https://api.x.ai/v1", transport=transport)
        client.ask("hi")
        self.assertEqual(transport.calls[0]["url"], "https://api.x.ai/v1/responses")

    def test_xai_api_key_is_read_from_the_environment(self):
        with mock.patch.dict(os.environ, {"XAI_API_KEY": "xai-primary"}, clear=True):
            self.assertEqual(Grok().api_key, "xai-primary")

    def test_grok_api_key_is_used_when_xai_api_key_is_unset(self):
        with mock.patch.dict(os.environ, {"GROK_API_KEY": "xai-alternate"}, clear=True):
            self.assertEqual(Grok().api_key, "xai-alternate")
        with mock.patch.dict(os.environ, {"XAI_API_KEY": "", "GROK_API_KEY": "xai-alt"}, clear=True):
            self.assertEqual(Grok().api_key, "xai-alt")

    def test_xai_api_key_wins_when_both_are_set(self):
        env = {"XAI_API_KEY": "xai-primary", "GROK_API_KEY": "xai-alternate"}
        with mock.patch.dict(os.environ, env, clear=True):
            self.assertEqual(Grok().api_key, "xai-primary")

    def test_explicit_api_key_overrides_environment(self):
        with mock.patch.dict(os.environ, {"XAI_API_KEY": "xai-primary"}, clear=True):
            self.assertEqual(Grok(api_key="explicit").api_key, "explicit")

    def test_missing_key_error_names_both_variables(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            client = Grok(api_key="")
        with self.assertRaises(GrokConfigError) as ctx:
            client.ask("hi")
        message = str(ctx.exception)
        self.assertIn("XAI_API_KEY", message)
        self.assertIn(ALT_API_KEY_ENV, message)


class ImagePartTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.png = self.dir / "shot.png"
        self.png.write_bytes(PNG_BYTES)

    def tearDown(self):
        self.tmp.cleanup()

    def test_local_png_becomes_a_base64_data_url(self):
        part = image_part(str(self.png))
        self.assertEqual(part["type"], "input_image")
        prefix = "data:image/png;base64,"
        self.assertTrue(part["image_url"].startswith(prefix), part["image_url"][:40])
        decoded = base64.b64decode(part["image_url"][len(prefix):])
        self.assertEqual(decoded, PNG_BYTES)
        self.assertNotIn("detail", part)

    def test_path_objects_are_accepted_and_suffix_sets_the_mime_type(self):
        jpg = self.dir / "photo.JPG"
        jpg.write_bytes(JPEG_BYTES)
        part = image_part(jpg)
        self.assertTrue(part["image_url"].startswith("data:image/jpeg;base64,"))

    def test_mime_is_sniffed_when_the_extension_is_unusual(self):
        blob = self.dir / "capture.bin"
        blob.write_bytes(PNG_BYTES)
        part = image_part(str(blob))
        self.assertTrue(part["image_url"].startswith("data:image/png;base64,"))

    def test_https_url_and_data_url_pass_through(self):
        url = "https://example.org/chart.png"
        self.assertEqual(image_part(url)["image_url"], url)
        data_url = "data:image/webp;base64,UklGRg=="
        self.assertEqual(image_part(data_url)["image_url"], data_url)

    def test_detail_is_added_and_validated(self):
        part = image_part(str(self.png), "high")
        self.assertEqual(part["detail"], "high")
        with self.assertRaises(GrokConfigError):
            image_part(str(self.png), "ultra")

    def test_mapping_form_takes_url_and_detail(self):
        part = image_part({"url": "https://example.org/a.png", "detail": "low"})
        self.assertEqual(part["image_url"], "https://example.org/a.png")
        self.assertEqual(part["detail"], "low")
        with self.assertRaises(GrokConfigError):
            image_part({"detail": "high"})

    def test_missing_file_raises_config_error(self):
        with self.assertRaises(GrokConfigError) as ctx:
            image_part(str(self.dir / "nope.png"))
        self.assertIn("image file not found", str(ctx.exception))

    def test_unsupported_image_type_raises_config_error(self):
        gif = self.dir / "anim.gif"
        gif.write_bytes(b"GIF89a" + b"\x00" * 10)
        with self.assertRaises(GrokConfigError) as ctx:
            image_part(str(gif))
        self.assertIn("unsupported image type", str(ctx.exception))

    def test_oversize_file_raises_config_error(self):
        big = self.dir / "big.png"
        big.write_bytes(PNG_BYTES)
        with open(big, "r+b") as handle:
            handle.truncate(IMAGE_MAX_BYTES + 1)
        with self.assertRaises(GrokConfigError) as ctx:
            image_part(str(big))
        self.assertIn("25 MiB", str(ctx.exception))

    def test_non_string_input_is_rejected(self):
        with self.assertRaises(GrokConfigError):
            image_part(123)  # type: ignore[arg-type]


class VisionRequestTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = pathlib.Path(self.tmp.name)
        self.png = self.dir / "shot.png"
        self.png.write_bytes(PNG_BYTES)
        self.transport = FakeTransport([FakeResponse(200, responses_payload("a chart"))])
        self.client = Grok(api_key="test-key", transport=self.transport)

    def tearDown(self):
        self.tmp.cleanup()

    def test_build_request_puts_images_before_the_text_in_the_user_turn(self):
        payload = self.client.build_request(
            "What is this chart?", system="be terse", images=[str(self.png)], image_detail="high"
        )
        self.assertIs(payload["store"], False)
        last = payload["input"][-1]
        self.assertEqual(last["role"], "user")
        content = last["content"]
        self.assertEqual(content[0]["type"], "input_image")
        self.assertTrue(content[0]["image_url"].startswith("data:image/png;base64,"))
        self.assertEqual(content[0]["detail"], "high")
        self.assertEqual(content[1], {"type": "input_text", "text": "What is this chart?"})
        self.assertEqual(payload["input"][0], {"role": "system", "content": "be terse"})

    def test_multiple_images_keep_their_order(self):
        payload = self.client.build_request(
            "compare", images=["https://example.org/a.png", str(self.png)]
        )
        parts = payload["input"][-1]["content"]
        self.assertEqual(len(parts), 3)
        self.assertEqual(parts[0]["image_url"], "https://example.org/a.png")
        self.assertTrue(parts[1]["image_url"].startswith("data:image/png;base64,"))
        self.assertEqual(parts[2]["type"], "input_text")

    def test_ask_sends_the_image_payload_over_the_transport(self):
        response = self.client.ask("describe", images=["https://example.org/a.png"])
        self.assertEqual(response.text, "a chart")
        call = self.transport.calls[0]
        self.assertEqual(call["url"], "https://api.grok.com/v1/responses")
        content = call["payload"]["input"][-1]["content"]
        self.assertEqual(content[0], {"type": "input_image", "image_url": "https://example.org/a.png"})

    def test_text_only_requests_are_unchanged(self):
        payload = self.client.build_request("hi")
        self.assertEqual(payload["input"][-1], {"role": "user", "content": "hi"})

    def test_history_still_precedes_the_image_turn(self):
        payload = self.client.build_request(
            "and now?",
            history=[{"role": "user", "content": "earlier"}, {"role": "assistant", "content": "reply"}],
            images=["https://example.org/a.png"],
        )
        self.assertEqual([item["role"] for item in payload["input"]], ["user", "assistant", "user"])
        self.assertEqual(payload["input"][0]["content"], "earlier")


class VisionCliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.png = pathlib.Path(self.tmp.name) / "shot.png"
        self.png.write_bytes(PNG_BYTES)

    def tearDown(self):
        self.tmp.cleanup()

    def test_ask_dry_run_with_image_prints_the_request_body(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            code, out, err = run(
                ["ask", "what is this?", "--image", str(self.png), "--image-detail", "low", "--dry-run"]
            )
        self.assertEqual(code, 0, err)
        body = json.loads(out)
        self.assertEqual(body["url"], "https://api.grok.com/v1/responses")
        content = body["json"]["input"][-1]["content"]
        self.assertEqual(content[0]["type"], "input_image")
        self.assertEqual(content[0]["detail"], "low")
        self.assertTrue(content[0]["image_url"].startswith("data:image/png;base64,"))
        self.assertEqual(content[1], {"type": "input_text", "text": "what is this?"})

    def test_ask_accepts_more_than_one_image(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            code, out, err = run(
                [
                    "ask",
                    "compare",
                    "--image",
                    "https://example.org/a.png",
                    "--image",
                    str(self.png),
                    "--dry-run",
                ]
            )
        self.assertEqual(code, 0, err)
        content = json.loads(out)["json"]["input"][-1]["content"]
        self.assertEqual(len(content), 3)
        self.assertEqual(content[0]["image_url"], "https://example.org/a.png")

    def test_ask_with_missing_image_exits_two(self):
        code, _, err = run(["ask", "x", "--image", "/no/such/image.png", "--dry-run"])
        self.assertEqual(code, 2)
        self.assertIn("image file not found", err)

    def test_doctor_reports_both_key_variables(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            code, out, _ = run(["doctor"])
        self.assertEqual(code, 0)
        self.assertIn("XAI_API_KEY MISSING", out)
        self.assertIn("GROK_API_KEY not set", out)
        self.assertIn("base_url https://api.grok.com/v1", out)
        with mock.patch.dict(os.environ, {"GROK_API_KEY": "xai-alt"}, clear=True):
            code, out, _ = run(["doctor", "--require-key"])
        self.assertEqual(code, 0, out)
        self.assertIn("GROK_API_KEY set", out)
        self.assertIn("XAI_API_KEY MISSING", out)

    def test_base_url_flag_overrides_the_default_host(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            code, out, _ = run(["--base-url", "https://api.x.ai/v1", "ask", "hi", "--dry-run"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)["url"], "https://api.x.ai/v1/responses")


class VisionMcpTests(unittest.TestCase):
    def server(self):
        stub = StubGrok()
        return MCPServer(stub), stub

    def test_grok_ask_schema_declares_images(self):
        srv, _ = self.server()
        response = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        tools = {tool["name"]: tool for tool in response["result"]["tools"]}
        props = tools["grok_ask"]["inputSchema"]["properties"]
        self.assertEqual(props["images"]["type"], "array")
        self.assertEqual(props["images"]["items"]["type"], "string")
        self.assertIn("image_detail", props)

    def test_grok_ask_passes_images_and_detail_to_the_client(self):
        srv, stub = self.server()
        response = srv.handle(
            {
                "jsonrpc": "2.0",
                "id": 2,
                "method": "tools/call",
                "params": {
                    "name": "grok_ask",
                    "arguments": {
                        "prompt": "what is this?",
                        "images": ["https://example.org/a.png", "  ", 5],
                        "image_detail": "high",
                    },
                },
            }
        )
        self.assertIs(response["result"]["isError"], False)
        name, options = stub.calls[0]
        self.assertEqual(name, "ask")
        self.assertEqual(options["images"], ["https://example.org/a.png"])
        self.assertEqual(options["image_detail"], "high")

    def test_grok_ask_without_images_sends_no_images_option(self):
        srv, stub = self.server()
        srv.handle(
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "grok_ask", "arguments": {"prompt": "hi", "images": []}},
            }
        )
        _, options = stub.calls[0]
        self.assertNotIn("images", options)


if __name__ == "__main__":
    unittest.main()
