"""Sequential JSONL processing for the batch command."""

from __future__ import annotations

import json
import math
from typing import Any, Iterator, TextIO

from .client import Grok
from .errors import GrokConfigError, GrokError, GrokParseError

_LINE_LIMIT = 1_048_576


def _lines(source: TextIO) -> Iterator[tuple[int, str | None]]:
    """Drain oversized records in bounded chunks, preserving physical line numbers."""
    number = 0
    while line := source.readline(_LINE_LIMIT + 1):
        number += 1
        first = line.lstrip()
        if len(line.rstrip("\n")) > _LINE_LIMIT:
            while line and not line.endswith("\n"):
                line = source.readline(_LINE_LIMIT)
                if not first:
                    first = line.lstrip()
            if first and not first.startswith("#"):
                yield number, None
        elif first and not first.startswith("#"):
            yield number, line


def _parse_int(token: str) -> int:
    # Bound conversion cost on Python versions without an integer digit limit.
    if len(token) > 4300:
        raise ValueError("integer too long")
    return int(token)


def _reject_constant(token: str) -> None:
    raise ValueError("non-finite JSON number")


def _options(item: dict[str, Any]) -> dict[str, Any]:
    if "prompt" not in item:
        raise GrokConfigError("missing prompt")
    for key in ("prompt", "id", "preset", "system"):
        if key in item:
            if not isinstance(item[key], str):
                raise GrokConfigError(f"{key} must be a string")
            item[key].encode("utf-8")
    for key in ("web", "x_search"):
        if key in item and not isinstance(item[key], bool):
            raise GrokConfigError(f"{key} must be a boolean")
    if "temperature" in item:
        value = item["temperature"]
        if type(value) not in (int, float) or not math.isfinite(value):
            raise GrokConfigError("temperature must be a finite number")
    if "max_tokens" in item and type(item["max_tokens"]) is not int:
        raise GrokConfigError("max_tokens must be an integer")

    domains = item.get("domains", [])
    if isinstance(domains, str):
        domains = domains.split(",")
    if not isinstance(domains, list) or not all(isinstance(d, str) for d in domains):
        raise GrokConfigError("domains must be a string or list of strings")
    allowed = [d.strip() for d in domains if d.strip()][:5]
    for domain in allowed:
        domain.encode("utf-8")
    options = {k: item[k] for k in ("preset", "system", "temperature", "x_search") if k in item}
    if "max_tokens" in item:
        options["max_output_tokens"] = item["max_tokens"]
    if allowed and item.get("web", True):
        options["web_search"] = {"allowed_domains": allowed}
    elif "web" in item:
        options["web_search"] = item["web"]
    return options


def run_batch(
    client: Grok, source: TextIO, out: TextIO, err: TextIO, *, dry_run: bool, fail_fast: bool
) -> int:
    ok = failed = 0
    for number, line in _lines(source):
        item_id = None
        try:
            if line is None:
                raise GrokConfigError(f"input exceeds {_LINE_LIMIT} characters")
            try:
                item = json.loads(line, parse_int=_parse_int, parse_constant=_reject_constant)
            except (ValueError, RecursionError) as exc:
                raise GrokParseError("invalid JSON") from exc
            if not isinstance(item, dict):
                raise GrokConfigError("expected a JSON object")
            if isinstance(item.get("id"), str):
                item_id = item["id"]
            try:
                options = _options(item)
            except (UnicodeError, OverflowError) as exc:
                raise GrokConfigError("invalid Unicode or number out of range") from exc
            if dry_run:
                result = client.build_request(item["prompt"], **options)
            else:
                response = client.ask(item["prompt"], **options)
                result = {"id": item_id, "ok": True, "text": response.text}
                if response.usage or isinstance(response.raw.get("usage"), dict):
                    result["usage"] = response.usage
            ok += 1
        except GrokError as exc:
            failed += 1
            result = {
                "id": item_id,
                "ok": False,
                "error": f"line {number}: {exc}",
                "error_type": type(exc).__name__,
            }
        print(json.dumps(result), file=out, flush=True)
        if failed and fail_fast:
            break
    print(f"{ok} ok, {failed} failed", file=err)
    return int(bool(failed))
