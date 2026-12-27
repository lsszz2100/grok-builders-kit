"""A small, dependency-free client for the Grok API.

Design goals, in order: predictable behaviour, readable errors, and no
surprises in what leaves the machine. Concretely:

* The Responses API (``POST /v1/responses``) is the default path.
* ``store`` defaults to ``False``, so prompts and completions are not kept on
  the server unless the caller opts in.
* Retries happen only for timeouts, network errors, 429 and 5xx, with
  exponential back-off and the server's ``Retry-After`` respected.
* Every request body can be inspected before it is sent (``build_request``),
  which is what ``--dry-run`` in the CLI uses.
"""

from __future__ import annotations

import base64
import json
import os
import random
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import (
    Any,
    Callable,
    Dict,
    Iterable,
    Iterator,
    List,
    Mapping,
    Optional,
    Sequence,
    Union,
)

from .errors import (
    GrokAPIError,
    GrokConfigError,
    GrokNetworkError,
    GrokParseError,
    GrokRateLimitError,
    GrokServerError,
    GrokTimeout,
    error_from_response,
)
from .presets import Preset, get_preset
from .schemas import SCHEMAS
from .transport import HttpResponse, Transport, UrllibTransport

DEFAULT_BASE_URL = "https://api.grok.com/v1"
DEFAULT_MODEL = "grok-4.7"
DEFAULT_TIMEOUT = 600.0
API_KEY_ENV = "XAI_API_KEY"
ALT_API_KEY_ENV = "GROK_API_KEY"
USER_AGENT = "grok-builders-kit/0.4.0 (+https://github.com/lsszz2100/grok-builders-kit)"
IMAGE_MAX_BYTES = 25 * 1024 * 1024
IMAGE_DETAILS = ("low", "high", "auto")

_IMAGE_MIME = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
    ".ico": "image/x-icon",
}

_RETRYABLE = (GrokTimeout, GrokNetworkError, GrokRateLimitError, GrokServerError)
_FENCE = re.compile(r"^```[a-zA-Z0-9_-]*\s*|\s*```$")


@dataclass
class GrokResponse:
    """A decoded text response."""

    text: str
    id: Optional[str] = None
    model: Optional[str] = None
    usage: Dict[str, Any] = field(default_factory=dict)
    citations: List[str] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)

    def __bool__(self) -> bool:
        return bool(self.text.strip())


@dataclass
class StreamEvent:
    """One server-sent event from a streaming call."""

    type: str
    delta: str = ""
    raw: Dict[str, Any] = field(default_factory=dict)


def _message(role: str, content: str) -> Dict[str, str]:
    return {"role": role, "content": content}


def _sniff_image_mime(data: bytes) -> Optional[str]:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data.startswith(b"\x00\x00\x01\x00"):
        return "image/x-icon"
    return None


def image_part(
    item: Union[str, "os.PathLike[str]", Mapping[str, Any]],
    detail: Optional[str] = None,
) -> Dict[str, Any]:
    """Turn a local path, URL, data URL or mapping into an ``input_image`` part.

    Local files are read and sent as a base64 data URL (25 MiB API limit);
    ``https://`` URLs and ``data:image/...`` URLs are passed through untouched.
    """

    if isinstance(item, Mapping):
        url = item.get("image_url") or item.get("url")
        if not isinstance(url, str) or not url.strip():
            raise GrokConfigError("image mapping needs a 'url' or 'image_url' string")
        image_url = url
        chosen_detail = item.get("detail", detail)
    elif isinstance(item, (str, os.PathLike)):
        raw = os.fspath(item)
        chosen_detail = detail
        if raw.startswith(("https://", "http://", "data:image/")):
            image_url = raw
        else:
            path = Path(raw)
            if not path.is_file():
                raise GrokConfigError(f"image file not found: {raw}")
            try:
                data = path.read_bytes()
            except OSError as exc:
                raise GrokConfigError(f"cannot read image {raw}: {exc}") from exc
            if len(data) > IMAGE_MAX_BYTES:
                raise GrokConfigError(
                    f"image {raw} is {len(data)} bytes — over the 25 MiB API limit"
                )
            mime = _IMAGE_MIME.get(path.suffix.lower()) or _sniff_image_mime(data)
            if not mime:
                raise GrokConfigError(
                    f"unsupported image type for {raw} (the API accepts JPEG, PNG, WebP and ICO)"
                )
            image_url = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
    else:
        raise GrokConfigError("images must be file paths, URLs, data URLs or mappings")

    if chosen_detail is not None and chosen_detail not in IMAGE_DETAILS:
        raise GrokConfigError(f"image detail must be one of {', '.join(IMAGE_DETAILS)}")
    part: Dict[str, Any] = {"type": "input_image", "image_url": image_url}
    if chosen_detail:
        part["detail"] = chosen_detail
    return part


def extract_output_text(payload: Mapping[str, Any]) -> str:
    """Return the assistant text from a Responses API payload.

    The API exposes ``output_text`` on SDK objects but not always in raw JSON,
    so we also walk ``output[*].content[*].text``.
    """

    direct = payload.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct

    parts: List[str] = []
    for item in payload.get("output") or []:
        if not isinstance(item, Mapping):
            continue
        item_type = item.get("type")
        if item_type not in (None, "message"):
            continue
        for chunk in item.get("content") or []:
            if isinstance(chunk, Mapping) and isinstance(chunk.get("text"), str):
                parts.append(chunk["text"])
    return "".join(parts)


def extract_citations(payload: Mapping[str, Any]) -> List[str]:
    """Collect citation URLs from the payload in the order they appear."""

    found: List[str] = []

    def add(url: Any) -> None:
        if isinstance(url, str) and url.startswith("http") and url not in found:
            found.append(url)

    for url in payload.get("citations") or []:
        if isinstance(url, Mapping):
            add(url.get("url"))
        else:
            add(url)

    for item in payload.get("output") or []:
        if not isinstance(item, Mapping):
            continue
        for chunk in item.get("content") or []:
            if not isinstance(chunk, Mapping):
                continue
            for annotation in chunk.get("annotations") or []:
                if isinstance(annotation, Mapping):
                    add(annotation.get("url"))
    return found


def loads_json(text: str) -> Any:
    """Parse JSON, tolerating a surrounding Markdown code fence."""

    candidate = text.strip()
    if candidate.startswith("```"):
        candidate = _FENCE.sub("", candidate).strip()
    try:
        return json.loads(candidate)
    except ValueError as exc:
        raise GrokParseError(f"model did not return valid JSON: {exc}") from exc


def _iter_sse_data(lines: Iterable[bytes]) -> Iterator[str]:
    """Yield the ``data:`` payload of each SSE event."""

    buffer: List[str] = []
    for raw in lines:
        if isinstance(raw, bytes):
            line = raw.decode("utf-8", errors="replace")
        else:
            line = raw
        line = line.rstrip("\r\n")
        if not line:
            if buffer:
                yield "\n".join(buffer)
                buffer = []
            continue
        if line.startswith(":"):
            continue
        if line.startswith("data:"):
            value = line[5:]
            if value.startswith(" "):
                value = value[1:]
            buffer.append(value)
    if buffer:
        yield "\n".join(buffer)


def _tools(
    web_search: Optional[Any],
    x_search: Optional[Any],
    extra: Optional[Sequence[Mapping[str, Any]]],
) -> List[Dict[str, Any]]:
    tools: List[Dict[str, Any]] = [dict(t) for t in (extra or [])]
    if web_search:
        spec: Dict[str, Any] = {"type": "web_search"}
        if isinstance(web_search, Mapping):
            spec.update(web_search)
        tools.append(spec)
    if x_search:
        spec = {"type": "x_search"}
        if isinstance(x_search, Mapping):
            spec.update(x_search)
        tools.append(spec)
    return tools


class Grok:
    """Client for the Grok API.

    Examples:
        >>> grok = Grok()                        # reads XAI_API_KEY or GROK_API_KEY
        >>> grok.ask("Summarise this diff.").text
    """

    def __init__(
        self,
        api_key: Optional[str] = None,
        *,
        base_url: str = DEFAULT_BASE_URL,
        model: str = DEFAULT_MODEL,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = 3,
        base_backoff: float = 1.0,
        max_backoff: float = 30.0,
        store: bool = False,
        transport: Optional[Transport] = None,
        sleep: Optional[Callable[[float], None]] = None,
        user_agent: str = USER_AGENT,
    ) -> None:
        self.api_key = (
            api_key
            or os.environ.get(API_KEY_ENV)
            or os.environ.get(ALT_API_KEY_ENV)
            or ""
        )
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout = timeout
        self.max_retries = max(0, int(max_retries))
        self.base_backoff = base_backoff
        self.max_backoff = max_backoff
        self.store = store
        self.transport: Transport = transport or UrllibTransport()
        self._sleep = sleep or time.sleep
        self.user_agent = user_agent

    # -- request construction -------------------------------------------
    def build_request(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        history: Optional[Sequence[Mapping[str, str]]] = None,
        preset: Optional[str] = None,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_output_tokens: Optional[int] = None,
        web_search: Optional[Any] = None,
        x_search: Optional[Any] = None,
        tools: Optional[Sequence[Mapping[str, Any]]] = None,
        store: Optional[bool] = None,
        schema: Optional[Mapping[str, Any]] = None,
        schema_name: str = "result",
        schema_description: Optional[str] = None,
        images: Optional[Sequence[Union[str, "os.PathLike[str]", Mapping[str, Any]]]] = None,
        image_detail: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Build the JSON body for ``POST /v1/responses`` without sending it.

        Presets supply defaults; explicit arguments always win. ``images`` adds
        ``input_image`` parts (local path, URL, or data URL) ahead of the text
        prompt in the final user message.
        """

        chosen: Optional[Preset] = get_preset(preset) if preset else None

        if system is None and chosen is not None:
            system = chosen.system
        if temperature is None and chosen is not None:
            temperature = chosen.temperature
        if max_output_tokens is None and chosen is not None:
            max_output_tokens = chosen.max_output_tokens
        if web_search is None and chosen is not None and chosen.web_search:
            web_search = True

        input_items: List[Dict[str, Any]] = []
        if system:
            input_items.append(_message("system", system))
        for item in history or []:
            role = str(item.get("role", "user"))
            content = item.get("content", "")
            if not isinstance(content, str):
                raise GrokConfigError("history items need string content")
            input_items.append(_message(role, content))
        if images:
            parts: List[Dict[str, Any]] = [image_part(item, image_detail) for item in images]
            parts.append({"type": "input_text", "text": prompt})
            input_items.append({"role": "user", "content": parts})
        else:
            input_items.append(_message("user", prompt))

        payload: Dict[str, Any] = {
            "model": model or self.model,
            "input": input_items,
            "store": self.store if store is None else bool(store),
        }
        if temperature is not None:
            payload["temperature"] = float(temperature)
        if max_output_tokens is not None:
            payload["max_output_tokens"] = int(max_output_tokens)

        tool_list = _tools(web_search, x_search, tools)
        if tool_list:
            payload["tools"] = tool_list

        if schema is not None:
            fmt: Dict[str, Any] = {
                "type": "json_schema",
                "name": schema_name,
                "schema": dict(schema),
            }
            if schema_description:
                fmt["description"] = schema_description
            payload["text"] = {"format": fmt}

        return payload

    # -- low level -------------------------------------------------------
    def _headers(self, accept: str = "application/json") -> Dict[str, str]:
        if not self.api_key:
            raise GrokConfigError(
                f"no API key: pass api_key=... or set {API_KEY_ENV} (or {ALT_API_KEY_ENV}) "
                "(create one at https://console.x.ai)"
            )
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "Accept": accept,
            "User-Agent": self.user_agent,
        }

    def _backoff(self, attempt: int, retry_after: Optional[float]) -> float:
        if retry_after is not None:
            delay = min(float(retry_after), self.max_backoff)
        else:
            delay = min(self.base_backoff * (2**attempt), self.max_backoff)
            delay *= 0.7 + 0.6 * random.random()
        self._sleep(delay)
        return delay

    def _send(self, path: str, payload: Mapping[str, Any]) -> Dict[str, Any]:
        url = f"{self.base_url.rstrip('/')}{path}"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = self._headers()
        attempt = 0
        while True:
            try:
                response: HttpResponse = self.transport.post(
                    url, body, headers, self.timeout
                )
            except _RETRYABLE as exc:
                if attempt >= self.max_retries:
                    raise
                self._backoff(attempt, getattr(exc, "retry_after", None))
                attempt += 1
                continue

            if 200 <= response.status < 300:
                return self._decode(response)

            error = error_from_response(response.status, response.body, response.headers)
            if isinstance(error, (GrokRateLimitError, GrokServerError)) and (
                attempt < self.max_retries
            ):
                self._backoff(attempt, error.retry_after)
                attempt += 1
                continue
            raise error

    def _decode(self, response: HttpResponse) -> Dict[str, Any]:
        if not response.body:
            raise GrokParseError("empty response body")
        try:
            data = json.loads(response.body.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as exc:
            raise GrokParseError(f"response was not JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise GrokParseError("response JSON was not an object")
        return data

    # -- public API ------------------------------------------------------
    def ask(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        history: Optional[Sequence[Mapping[str, str]]] = None,
        preset: Optional[str] = None,
        **options: Any,
    ) -> GrokResponse:
        """Send one prompt and return the decoded response."""

        payload = self.build_request(
            prompt, system=system, history=history, preset=preset, **options
        )
        data = self._send("/responses", payload)
        return GrokResponse(
            text=extract_output_text(data),
            id=data.get("id"),
            model=data.get("model") or payload.get("model"),
            usage=dict(data.get("usage") or {}),
            citations=extract_citations(data),
            raw=data,
        )

    def ask_stream(
        self,
        prompt: str,
        *,
        system: Optional[str] = None,
        history: Optional[Sequence[Mapping[str, str]]] = None,
        preset: Optional[str] = None,
        **options: Any,
    ) -> Iterator[StreamEvent]:
        """Stream one prompt as :class:`StreamEvent` objects.

        Only ``response.output_text.delta`` events carry text; other events are
        surfaced so callers can show reasoning/tool progress.
        """

        payload = self.build_request(
            prompt, system=system, history=history, preset=preset, **options
        )
        payload["stream"] = True
        yield from self._stream("/responses", payload)

    def stream_text(self, prompt: str, **kwargs: Any) -> Iterator[str]:
        """Stream only the text deltas (what a terminal usually wants)."""

        for event in self.ask_stream(prompt, **kwargs):
            if event.delta:
                yield event.delta

    def _stream(self, path: str, payload: Mapping[str, Any]) -> Iterator[StreamEvent]:
        url = f"{self.base_url.rstrip('/')}{path}"
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers = self._headers(accept="text/event-stream")
        attempt = 0
        while True:
            try:
                status, resp_headers, lines = self.transport.post_stream(
                    url, body, headers, self.timeout
                )
            except _RETRYABLE as exc:
                if attempt >= self.max_retries:
                    raise
                self._backoff(attempt, getattr(exc, "retry_after", None))
                attempt += 1
                continue

            if not (200 <= status < 300):
                error = error_from_response(status, b"".join(lines), resp_headers)
                if isinstance(error, (GrokRateLimitError, GrokServerError)) and (
                    attempt < self.max_retries
                ):
                    self._backoff(attempt, error.retry_after)
                    attempt += 1
                    continue
                raise error

            for data in _iter_sse_data(lines):
                if data.strip() == "[DONE]":
                    return
                try:
                    event = json.loads(data)
                except ValueError:
                    continue
                if not isinstance(event, Mapping):
                    continue
                yield self._to_event(event)
            return

    @staticmethod
    def _to_event(event: Mapping[str, Any]) -> StreamEvent:
        kind = str(event.get("type") or "")
        delta = ""
        if kind == "response.output_text.delta":
            delta = str(event.get("delta") or "")
        elif "choices" in event:  # Chat Completions shape (legacy)
            kind = kind or "chat.completion.chunk"
            choices = event.get("choices") or []
            if choices and isinstance(choices[0], Mapping):
                piece = (choices[0].get("delta") or {}).get("content")
                if isinstance(piece, str):
                    delta = piece
        if kind in ("error", "response.failed"):
            message = event.get("message")
            error = event.get("error")
            if not message and isinstance(error, Mapping):
                message = error.get("message")
            raise GrokAPIError(str(message or "stream failed"))
        return StreamEvent(type=kind or "unknown", delta=delta, raw=dict(event))

    def structured(
        self,
        prompt: str,
        schema: Union[Mapping[str, Any], str],
        *,
        schema_name: str = "result",
        schema_description: Optional[str] = None,
        system: Optional[str] = None,
        history: Optional[Sequence[Mapping[str, str]]] = None,
        preset: Optional[str] = None,
        **options: Any,
    ) -> Any:
        """Ask for JSON that conforms to ``schema`` and return it parsed.

        ``schema`` may be a schema mapping or a key of :data:`schemas.SCHEMAS`.
        """

        if isinstance(schema, str):
            try:
                resolved = SCHEMAS[schema]
            except KeyError:
                available = ", ".join(sorted(SCHEMAS))
                raise GrokConfigError(
                    f"unknown schema {schema!r}; available schemas: {available}"
                ) from None
        else:
            resolved = schema
        payload = self.build_request(
            prompt,
            system=system,
            history=history,
            preset=preset,
            schema=resolved,
            schema_name=schema_name,
            schema_description=schema_description,
            **options,
        )
        data = self._send("/responses", payload)
        return loads_json(extract_output_text(data))

    # -- opinionated shortcuts ------------------------------------------
    def review_code(
        self,
        code: str,
        *,
        focus: Optional[str] = None,
        language: Optional[str] = None,
        **options: Any,
    ) -> Dict[str, Any]:
        """Structured pre-merge review of a snippet or diff."""

        header = []
        if language:
            header.append(f"Language: {language}")
        if focus:
            header.append(f"Focus: {focus}")
        prompt = "\n".join(header + ["", "Review this code:", "", "```", code, "```"])
        options.setdefault("max_output_tokens", 2000)
        return self.structured(
            prompt,
            SCHEMAS["code-review"],
            schema_name="code_review",
            preset="code-review",
            **options,
        )

    def research(self, question: str, *, domains: Optional[Sequence[str]] = None, **options: Any) -> GrokResponse:
        """Answer with live web search; return text plus citation URLs."""

        web: Any = True
        if domains:
            web = {"allowed_domains": list(domains)[:5]}
        options.setdefault("web_search", web)
        return self.ask(question, preset="research-brief", **options)

    def content_plan(self, topic: str, *, audience: Optional[str] = None, **options: Any) -> Dict[str, Any]:
        """Outline a Korean or English piece before writing it."""

        prompt = topic if not audience else f"주제: {topic}\n독자: {audience}"
        return self.structured(
            prompt,
            SCHEMAS["content-brief"],
            schema_name="content_brief",
            preset="content-ko",
            **options,
        )

    # -- legacy chat completions ----------------------------------------
    def chat(
        self,
        messages: Sequence[Mapping[str, str]],
        *,
        model: Optional[str] = None,
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
    ) -> GrokResponse:
        """Legacy ``POST /v1/chat/completions`` for existing integrations."""

        payload: Dict[str, Any] = {
            "model": model or self.model,
            "messages": [dict(m) for m in messages],
        }
        if temperature is not None:
            payload["temperature"] = temperature
        if max_tokens is not None:
            payload["max_tokens"] = max_tokens
        data = self._send("/chat/completions", payload)
        choices = data.get("choices") or []
        text = ""
        if choices and isinstance(choices[0], Mapping):
            message = choices[0].get("message") or {}
            if isinstance(message.get("content"), str):
                text = message["content"]
        return GrokResponse(
            text=text,
            id=data.get("id"),
            model=data.get("model") or payload["model"],
            usage=dict(data.get("usage") or {}),
            raw=data,
        )

    # -- account ---------------------------------------------------------
    def models(self) -> List[Dict[str, Any]]:
        """List models available to this API key."""

        url = f"{self.base_url.rstrip('/')}/models"
        headers = self._headers()
        response = self.transport.get(url, headers, self.timeout)
        if not (200 <= response.status < 300):
            raise error_from_response(response.status, response.body, response.headers)
        data = self._decode(response)
        items = data.get("data") or data.get("models") or []
        return [dict(item) for item in items if isinstance(item, Mapping)]
