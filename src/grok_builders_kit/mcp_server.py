"""A minimal Model Context Protocol server over stdio.

No SDK, no dependencies: newline-delimited JSON-RPC 2.0 on stdin/stdout, the
transport MCP clients (Claude Desktop, Cursor, and others) speak. The server
exposes the toolkit's three most useful verbs, so any MCP-capable agent can
delegate a Grok call to it.

Run it with ``grok-kit serve`` or ``python -m grok_builders_kit serve``.
"""

from __future__ import annotations

import json
import sys
from typing import Any, Dict, List, Mapping, Optional, TextIO

from . import __version__
from .client import Grok
from .errors import GrokError

PROTOCOL_VERSION = "2024-11-05"
SERVER_NAME = "grok-builders-kit"

TOOLS: List[Dict[str, Any]] = [
    {
        "name": "grok_ask",
        "description": (
            "Ask Grok one question and return its answer. Use preset to pick a "
            "reviewed system prompt ('code-review', 'research-brief', 'content-ko', "
            "'outreach-en', 'devils-advocate', 'refactor-plan', 'data-extract', "
            "'repo-audit'). Set web_search to true when the answer depends on "
            "current information."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt": {"type": "string", "description": "The question or task."},
                "preset": {"type": "string", "description": "Named system prompt."},
                "system": {"type": "string", "description": "Override the system prompt."},
                "web_search": {
                    "type": "boolean",
                    "description": "Enable Grok's live web search tool.",
                },
                "max_output_tokens": {"type": "integer"},
                "images": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": (
                        "Optional images: file paths, https URLs or data URLs "
                        "(JPEG, PNG, WebP, ICO)."
                    ),
                },
                "image_detail": {
                    "type": "string",
                    "description": "Optional image detail level: low, high or auto.",
                },
            },
            "required": ["prompt"],
        },
    },
    {
        "name": "grok_review",
        "description": (
            "Run a strict pre-merge code review and return structured findings "
            "(verdict, summary, findings[severity, location, issue, why, fix])."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "code": {"type": "string", "description": "Code or diff to review."},
                "language": {"type": "string"},
                "focus": {
                    "type": "string",
                    "description": "e.g. 'security', 'concurrency', 'readability'.",
                },
            },
            "required": ["code"],
        },
    },
    {
        "name": "grok_research",
        "description": (
            "Answer a question with live web search and return the answer with "
            "citation URLs. Use it when recency matters."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "question": {"type": "string"},
                "domains": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Restrict search to at most 5 domains.",
                },
            },
            "required": ["question"],
        },
    },
]


class RpcError(Exception):
    def __init__(self, code: int, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


class MCPServer:
    """Frame-free JSON-RPC dispatcher; easy to unit test without a process."""

    def __init__(self, client: Grok) -> None:
        self.client = client

    # -- dispatch --------------------------------------------------------
    def handle(self, message: Mapping[str, Any]) -> Optional[Dict[str, Any]]:
        """Handle one decoded JSON-RPC message.

        Returns the response object, or ``None`` for notifications (messages
        without an ``id``), which the protocol forbids answering.
        """

        if not isinstance(message, Mapping):
            return self._error(None, -32600, "invalid request: not an object")

        is_notification = "id" not in message
        request_id = message.get("id")
        method = message.get("method")
        params = message.get("params") or {}

        if not isinstance(method, str):
            if is_notification:
                return None
            return self._error(request_id, -32600, "invalid request: missing method")

        try:
            result = self._dispatch(method, params)
        except RpcError as exc:
            if is_notification:
                return None
            return self._error(request_id, exc.code, exc.message)
        except GrokError as exc:
            if is_notification:
                return None
            return self._error(request_id, -32000, f"{type(exc).__name__}: {exc}")
        except Exception as exc:  # keep the stdio loop alive no matter what
            if is_notification:
                return None
            return self._error(request_id, -32603, f"internal error: {exc}")

        if is_notification:
            return None
        return {"jsonrpc": "2.0", "id": request_id, "result": result}

    def _dispatch(self, method: str, params: Mapping[str, Any]) -> Any:
        if method == "initialize":
            return {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": {"name": SERVER_NAME, "version": __version__},
                "instructions": (
                    "Grok access for coding and research tasks. Prefer "
                    "grok_review for code and grok_research for anything recent."
                ),
            }
        if method == "notifications/initialized":
            return {}
        if method == "ping":
            return {}
        if method == "tools/list":
            return {"tools": TOOLS}
        if method == "tools/call":
            return self._call_tool(params)
        if method in ("resources/list", "prompts/list"):
            key = "resources" if method.startswith("resources") else "prompts"
            return {key: []}
        raise RpcError(-32601, f"method not found: {method}")

    def _call_tool(self, params: Mapping[str, Any]) -> Dict[str, Any]:
        if not isinstance(params, Mapping):
            raise RpcError(-32602, "tools/call params must be an object")
        name = params.get("name")
        arguments = params.get("arguments") or {}
        if not isinstance(name, str):
            raise RpcError(-32602, "tools/call requires a tool name")
        if not isinstance(arguments, Mapping):
            raise RpcError(-32602, "tools/call arguments must be an object")

        try:
            if name == "grok_ask":
                return self._tool_ask(arguments)
            if name == "grok_review":
                return self._tool_review(arguments)
            if name == "grok_research":
                return self._tool_research(arguments)
        except RpcError:
            raise
        except GrokError as exc:
            return self._tool_error(f"{type(exc).__name__}: {exc}")
        except Exception as exc:  # a tool bug must not take the server down
            return self._tool_error(f"unexpected error: {type(exc).__name__}: {exc}")
        raise RpcError(-32602, f"unknown tool: {name}")

    # -- tools -----------------------------------------------------------
    def _tool_ask(self, arguments: Mapping[str, Any]) -> Dict[str, Any]:
        prompt = arguments.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            raise RpcError(-32602, "grok_ask requires a non-empty prompt")
        options: Dict[str, Any] = {}
        if isinstance(arguments.get("preset"), str):
            options["preset"] = arguments["preset"]
        if isinstance(arguments.get("system"), str):
            options["system"] = arguments["system"]
        if arguments.get("web_search") is True:
            options["web_search"] = True
        if isinstance(arguments.get("max_output_tokens"), int):
            options["max_output_tokens"] = arguments["max_output_tokens"]
        images = arguments.get("images")
        if isinstance(images, list):
            image_list = [item for item in images if isinstance(item, str) and item.strip()]
            if image_list:
                options["images"] = image_list
                if isinstance(arguments.get("image_detail"), str):
                    options["image_detail"] = arguments["image_detail"]
        response = self.client.ask(prompt, **options)
        text = response.text
        if response.citations:
            text += "\n\nSources:\n" + "\n".join(f"- {u}" for u in response.citations)
        return self._tool_text(text)

    def _tool_review(self, arguments: Mapping[str, Any]) -> Dict[str, Any]:
        code = arguments.get("code")
        if not isinstance(code, str) or not code.strip():
            raise RpcError(-32602, "grok_review requires code")
        result = self.client.review_code(
            code,
            language=arguments.get("language") if isinstance(arguments.get("language"), str) else None,
            focus=arguments.get("focus") if isinstance(arguments.get("focus"), str) else None,
        )
        return self._tool_text(json.dumps(result, ensure_ascii=False, indent=2))

    def _tool_research(self, arguments: Mapping[str, Any]) -> Dict[str, Any]:
        question = arguments.get("question")
        if not isinstance(question, str) or not question.strip():
            raise RpcError(-32602, "grok_research requires a question")
        domains = arguments.get("domains")
        domain_list = None
        if isinstance(domains, list):
            domain_list = [d for d in domains if isinstance(d, str)][:5] or None
        response = self.client.research(question, domains=domain_list)
        text = response.text
        if response.citations:
            text += "\n\nSources:\n" + "\n".join(f"- {u}" for u in response.citations)
        return self._tool_text(text)

    # -- helpers ---------------------------------------------------------
    @staticmethod
    def _tool_text(text: str) -> Dict[str, Any]:
        return {"content": [{"type": "text", "text": text}], "isError": False}

    @staticmethod
    def _tool_error(text: str) -> Dict[str, Any]:
        return {"content": [{"type": "text", "text": text}], "isError": True}

    @staticmethod
    def _error(request_id: Any, code: int, message: str) -> Dict[str, Any]:
        return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def serve_stdio(
    client: Grok,
    stdin: Optional[TextIO] = None,
    stdout: Optional[TextIO] = None,
) -> None:
    """Read JSON-RPC messages line by line until stdin closes."""

    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    server = MCPServer(client)
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            stdout.write(
                json.dumps(
                    {
                        "jsonrpc": "2.0",
                        "id": None,
                        "error": {"code": -32700, "message": "parse error"},
                    }
                )
                + "\n"
            )
            stdout.flush()
            continue
        response = server.handle(message)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()
