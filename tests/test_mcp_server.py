"""The MCP server: handshake, tool catalogue, tool calls, protocol errors."""

from __future__ import annotations

import io
import json
import pathlib
import sys
import unittest

_ROOT = pathlib.Path(__file__).resolve().parent
for _path in (str(_ROOT.parent / "src"), str(_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from fakes import StubGrok  # noqa: E402

from grok_builders_kit.mcp_server import (  # noqa: E402
    PROTOCOL_VERSION,
    SERVER_NAME,
    MCPServer,
    serve_stdio,
)


def server(text="answer", citations=()):
    stub = StubGrok(text=text, citations=citations)
    return MCPServer(stub), stub


def rpc(method, params=None, request_id=1):
    message = {"jsonrpc": "2.0", "method": method}
    if request_id is not None:
        message["id"] = request_id
    if params is not None:
        message["params"] = params
    return message


class HandshakeTests(unittest.TestCase):
    def test_initialize_returns_protocol_version_and_server_info(self):
        srv, _ = server()
        response = srv.handle(
            rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}})
        )
        self.assertEqual(response["jsonrpc"], "2.0")
        self.assertEqual(response["id"], 1)
        result = response["result"]
        self.assertEqual(result["protocolVersion"], PROTOCOL_VERSION)
        self.assertEqual(result["serverInfo"]["name"], SERVER_NAME)
        self.assertIn("tools", result["capabilities"])

    def test_initialized_notification_gets_no_response(self):
        srv, _ = server()
        self.assertIsNone(srv.handle(rpc("notifications/initialized", request_id=None)))

    def test_ping(self):
        srv, _ = server()
        self.assertEqual(srv.handle(rpc("ping"))["result"], {})

    def test_unknown_method_is_method_not_found(self):
        srv, _ = server()
        response = srv.handle(rpc("resources/subscribe"))
        self.assertEqual(response["error"]["code"], -32601)

    def test_missing_method_is_invalid_request(self):
        srv, _ = server()
        self.assertEqual(srv.handle({"jsonrpc": "2.0", "id": 2})["error"]["code"], -32600)

    def test_empty_resource_and_prompt_lists(self):
        srv, _ = server()
        self.assertEqual(srv.handle(rpc("resources/list"))["result"], {"resources": []})
        self.assertEqual(srv.handle(rpc("prompts/list"))["result"], {"prompts": []})


class ToolTests(unittest.TestCase):
    def test_non_object_tool_params_are_invalid_params(self):
        srv, _ = server()
        response = srv.handle(rpc("tools/call", ["bad"]))
        self.assertEqual(response["error"]["code"], -32602)

    def test_tools_list_advertises_three_tools_with_schemas(self):
        srv, _ = server()
        tools = srv.handle(rpc("tools/list"))["result"]["tools"]
        names = [tool["name"] for tool in tools]
        self.assertEqual(names, ["grok_ask", "grok_review", "grok_research"])
        for tool in tools:
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertTrue(tool["description"])

    def test_grok_ask_returns_text_content(self):
        srv, stub = server("hello there")
        response = srv.handle(
            rpc("tools/call", {"name": "grok_ask", "arguments": {"prompt": "hi"}})
        )
        result = response["result"]
        self.assertFalse(result["isError"])
        self.assertEqual(result["content"][0], {"type": "text", "text": "hello there"})
        self.assertEqual(stub.calls[0][0], "ask")
        self.assertEqual(stub.calls[0][1]["prompt"], "hi")

    def test_grok_ask_passes_preset_and_web_search(self):
        srv, stub = server()
        srv.handle(
            rpc(
                "tools/call",
                {
                    "name": "grok_ask",
                    "arguments": {
                        "prompt": "latest grok release?",
                        "preset": "research-brief",
                        "web_search": True,
                        "max_output_tokens": 200,
                    },
                },
            )
        )
        sent = stub.calls[0][1]
        self.assertEqual(sent["preset"], "research-brief")
        self.assertIs(sent["web_search"], True)
        self.assertEqual(sent["max_output_tokens"], 200)

    def test_grok_ask_appends_citations(self):
        srv, _ = server("found", citations=["https://x.ai/a"])
        text = srv.handle(
            rpc("tools/call", {"name": "grok_ask", "arguments": {"prompt": "q"}})
        )["result"]["content"][0]["text"]
        self.assertIn("Sources:", text)
        self.assertIn("- https://x.ai/a", text)

    def test_grok_review_returns_structured_json(self):
        srv, stub = server()
        result = srv.handle(
            rpc("tools/call", {"name": "grok_review", "arguments": {"code": "x = 1"}})
        )["result"]
        body = json.loads(result["content"][0]["text"])
        self.assertEqual(body["verdict"], "request-changes")
        self.assertEqual(stub.calls[0][1]["code"], "x = 1")

    def test_grok_research_caps_domains_at_five(self):
        srv, stub = server()
        srv.handle(
            rpc(
                "tools/call",
                {
                    "name": "grok_research",
                    "arguments": {"question": "q", "domains": ["a", "b", "c", "d", "e", "f"]},
                },
            )
        )
        self.assertEqual(stub.calls[0][1]["domains"], ["a", "b", "c", "d", "e"])

    def test_missing_required_argument_is_an_error(self):
        srv, _ = server()
        response = srv.handle(rpc("tools/call", {"name": "grok_ask", "arguments": {}}))
        self.assertEqual(response["error"]["code"], -32602)
        self.assertIn("prompt", response["error"]["message"])

    def test_unknown_tool_is_an_error(self):
        srv, _ = server()
        response = srv.handle(rpc("tools/call", {"name": "rm_rf", "arguments": {}}))
        self.assertEqual(response["error"]["code"], -32602)

    def test_client_failure_is_reported_as_tool_error_not_crash(self):
        class Failing:
            def ask(self, *args, **kwargs):
                raise RuntimeError("model unavailable")

        srv = MCPServer(Failing())  # type: ignore[arg-type]
        response = srv.handle(
            rpc("tools/call", {"name": "grok_ask", "arguments": {"prompt": "q"}})
        )
        # An unexpected exception becomes a tool error, never a dead server.
        self.assertIs(response["result"]["isError"], True)
        self.assertIn("unexpected error", response["result"]["content"][0]["text"])


class StdioLoopTests(unittest.TestCase):
    def test_serve_stdio_answers_each_line_and_skips_blank_input(self):
        srv_messages = [
            rpc("initialize", {}, 1),
            rpc("tools/list", None, 2),
        ]
        stdin = io.StringIO("\n".join(json.dumps(m) for m in srv_messages) + "\n\n")
        stdout = io.StringIO()
        serve_stdio(StubGrok(), stdin=stdin, stdout=stdout)  # type: ignore[arg-type]
        lines = [json.loads(line) for line in stdout.getvalue().strip().splitlines()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["id"], 1)
        self.assertEqual(len(lines[1]["result"]["tools"]), 3)

    def test_serve_stdio_reports_parse_errors(self):
        stdin = io.StringIO("{not json\n")
        stdout = io.StringIO()
        serve_stdio(StubGrok(), stdin=stdin, stdout=stdout)  # type: ignore[arg-type]
        response = json.loads(stdout.getvalue())
        self.assertEqual(response["error"]["code"], -32700)


if __name__ == "__main__":
    unittest.main()
