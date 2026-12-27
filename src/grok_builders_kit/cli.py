"""``grok-kit`` command line interface.

Every subcommand supports ``--dry-run``, which prints the exact request body
that would be sent and exits 0 without touching the network or needing a key.
That makes the CLI reviewable in CI and safe to demo.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from contextlib import ExitStack
from typing import Any, Dict, Optional, Sequence, TextIO

from . import __version__
from ._batch import run_batch
from ._chat import run_chat
from .client import ALT_API_KEY_ENV, API_KEY_ENV, DEFAULT_BASE_URL, DEFAULT_MODEL, Grok
from .errors import GrokConfigError, GrokError, GrokParseError
from .mcp_server import serve_stdio
from .presets import list_presets
from .schemas import SCHEMAS

PROG = "grok-kit"


def _read_text(path: str, stdin: TextIO) -> str:
    if path == "-":
        return stdin.read()
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def _emit(payload: Any, *, as_json: bool, out: TextIO) -> None:
    if isinstance(payload, str) and not as_json:
        print(payload, file=out)
    else:
        print(json.dumps(payload, ensure_ascii=False, indent=2), file=out)


def _client(args: argparse.Namespace) -> Grok:
    return Grok(
        base_url=args.base_url,
        model=args.model,
        timeout=args.timeout,
        max_retries=args.retries,
        store=args.store,
    )


def _call_options(args: argparse.Namespace) -> Dict[str, Any]:
    options: Dict[str, Any] = {}
    if args.system:
        options["system"] = args.system
    if args.preset:
        options["preset"] = args.preset
    if args.temperature is not None:
        options["temperature"] = args.temperature
    if args.max_tokens is not None:
        options["max_output_tokens"] = args.max_tokens
    for flag in ("web", "x_search"):
        if getattr(args, flag, False):
            options[flag] = True
    images = getattr(args, "images", None)
    if images:
        options["images"] = images
        if getattr(args, "image_detail", None):
            options["image_detail"] = args.image_detail
    return options


def cmd_chat(args: argparse.Namespace, out: TextIO, err: TextIO, stdin: TextIO) -> int:
    return run_chat(
        _client(args), stdin, out, err, save=args.save, stream=args.stream,
        dry_run=args.dry_run, **_call_options(args),
    )


def _common(prompt: str, args: argparse.Namespace, out: TextIO) -> int:
    """Shared ask/research/content execution path."""

    client = _client(args)
    options = _call_options(args)
    if options.pop("web", False):
        domains = [d.strip() for d in (args.domains or "").split(",") if d.strip()]
        options["web_search"] = {"allowed_domains": domains[:5]} if domains else True

    if args.dry_run:
        payload = client.build_request(prompt, **options)
        _emit({"url": f"{client.base_url}/responses", "json": payload}, as_json=True, out=out)
        return 0

    if args.stream:
        wrote = False
        for piece in client.stream_text(prompt, **options):
            out.write(piece)
            out.flush()
            wrote = True
        if wrote:
            out.write("\n")
        return 0

    response = client.ask(prompt, **options)
    if args.json:
        _emit(
            {
                "text": response.text,
                "model": response.model,
                "id": response.id,
                "usage": response.usage,
                "citations": response.citations,
            },
            as_json=True,
            out=out,
        )
    else:
        _emit(response.text, as_json=False, out=out)
        if response.citations:
            print("\nSources:", file=out)
            for url in response.citations:
                print(f"- {url}", file=out)
    return 0


def cmd_batch(args: argparse.Namespace, out: TextIO, err: TextIO, stdin: TextIO) -> int:
    try:
        with ExitStack() as stack:
            source = stdin
            if args.path != "-":
                source = stack.enter_context(
                    open(args.path, encoding="utf-8", errors="surrogateescape")
                )
            if args.out:
                if (
                    args.path != "-"
                    and os.path.exists(args.out)
                    and os.path.samefile(args.path, args.out)
                ):
                    raise GrokConfigError("batch input and output must be different files")
                out = stack.enter_context(open(args.out, "w", encoding="utf-8"))
            return run_batch(
                _client(args), source, out, err, dry_run=args.dry_run, fail_fast=args.fail_fast
            )
    except OSError as exc:
        raise GrokConfigError(str(exc)) from exc


def cmd_ask(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    return _common(args.prompt, args, out)


def cmd_research(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    args.web = True
    args.preset = args.preset or "research-brief"
    return _common(args.question, args, out)


def cmd_content(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    prompt = args.topic
    if args.audience:
        prompt = f"주제: {args.topic}\n독자: {args.audience}"
    if args.plan:
        client = _client(args)
        if args.dry_run:
            payload = client.build_request(
                prompt,
                preset=args.preset,
                schema=SCHEMAS["content-brief"],
                schema_name="content_brief",
            )
            _emit({"url": f"{client.base_url}/responses", "json": payload}, as_json=True, out=out)
            return 0
        _emit(client.content_plan(args.topic, audience=args.audience), as_json=False, out=out)
        return 0
    args.preset = args.preset or "content-ko"
    return _common(prompt, args, out)


def cmd_review(args: argparse.Namespace, out: TextIO, err: TextIO, stdin: TextIO) -> int:
    code = _read_text(args.path, stdin)
    client = _client(args)
    options: Dict[str, Any] = {}
    if args.focus:
        options["focus"] = args.focus
    if args.language:
        options["language"] = args.language
    if args.dry_run:
        header = []
        if args.language:
            header.append(f"Language: {args.language}")
        if args.focus:
            header.append(f"Focus: {args.focus}")
        prompt = "\n".join(header + ["", "Review this code:", "", "```", code, "```"])
        payload = client.build_request(
            prompt,
            preset="code-review",
            schema=SCHEMAS["code-review"],
            schema_name="code_review",
        )
        _emit({"url": f"{client.base_url}/responses", "json": payload}, as_json=True, out=out)
        return 0

    result = client.review_code(code, focus=args.focus, language=args.language)
    if args.json:
        _emit(result, as_json=True, out=out)
        return 0
    print(f"Verdict: {result.get('verdict')}", file=out)
    print(result.get("summary", ""), file=out)
    for finding in result.get("findings", []):
        print(
            f"\n[{finding.get('severity')}] {finding.get('location')}\n"
            f"  {finding.get('issue')}\n"
            f"  why: {finding.get('why')}\n"
            f"  fix: {finding.get('fix')}",
            file=out,
        )
    return 0


def cmd_extract(args: argparse.Namespace, out: TextIO, err: TextIO, stdin: TextIO) -> int:
    text = _read_text(args.path, stdin)
    if args.schema_file:
        with open(args.schema_file, "r", encoding="utf-8") as handle:
            schema = json.load(handle)
    else:
        schema = SCHEMAS[args.schema]
    client = _client(args)
    prompt = f"Extract the data described by the schema from this text:\n\n{text}"
    if args.dry_run:
        payload = client.build_request(
            prompt, preset="data-extract", schema=schema, schema_name=args.name
        )
        _emit({"url": f"{client.base_url}/responses", "json": payload}, as_json=True, out=out)
        return 0
    _emit(
        client.structured(
            prompt,
            schema,
            schema_name=args.name,
            preset="data-extract",
        ),
        as_json=True,
        out=out,
    )
    return 0


def cmd_presets(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    rows = [
        {
            "name": p.name,
            "description": p.description,
            "temperature": p.temperature,
            "web_search": p.web_search,
        }
        for p in list_presets()
    ]
    if args.json:
        _emit(rows, as_json=True, out=out)
        return 0
    width = max(len(row["name"]) for row in rows)
    for row in rows:
        flag = " [web]" if row["web_search"] else ""
        print(f"{row['name']:<{width}}  {row['description']}{flag}", file=out)
    return 0


def cmd_models(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    client = _client(args)
    models = client.models()
    if args.json:
        _emit(models, as_json=True, out=out)
        return 0
    for item in models:
        print(item.get("id") or item.get("name") or json.dumps(item), file=out)
    return 0


def cmd_doctor(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    primary = os.environ.get(API_KEY_ENV)
    alternate = os.environ.get(ALT_API_KEY_ENV)
    has_key = bool(primary or alternate)
    print(f"{PROG} {__version__}", file=out)
    print(f"python {sys.version.split()[0]}", file=out)
    print(f"base_url {args.base_url}", file=out)
    print(f"default model {args.model}", file=out)
    print(f"{API_KEY_ENV} {'set' if primary else 'MISSING'}", file=out)
    print(f"{ALT_API_KEY_ENV} {'set' if alternate else 'not set'}", file=out)
    if not has_key:
        print(
            "Create a key at https://console.x.ai and export "
            f"{API_KEY_ENV}=... (or {ALT_API_KEY_ENV}=...) to make live calls.",
            file=out,
        )
    if args.check:
        client = _client(args)
        models = client.models()
        print(f"reachable: {len(models)} models visible", file=out)
    return 0 if has_key or not args.require_key else 2


def cmd_serve(args: argparse.Namespace, out: TextIO, err: TextIO) -> int:
    client = _client(args)
    serve_stdio(client)
    return 0


# -- parser ---------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Grok API toolkit: ask, review code, research with live search, and serve MCP tools.",
    )
    parser.add_argument("--version", action="version", version=f"{PROG} {__version__}")
    parser.add_argument("--base-url", default=os.environ.get("XAI_BASE_URL", DEFAULT_BASE_URL))
    parser.add_argument("--model", default=os.environ.get("GROK_MODEL", DEFAULT_MODEL))
    parser.add_argument("--timeout", type=float, default=600.0)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--store", action="store_true", default=False,
                        help="let the API keep the request/response (default: off)")
    parser.add_argument("--dry-run", dest="batch_preview", action="store_true",
                        help="preview batch request bodies without sending them")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_call_flags(p: argparse.ArgumentParser, *, allow_json: bool = True) -> None:
        p.add_argument("--preset", default=None, help="named system prompt (see `presets`)")
        p.add_argument("--system", default=None, help="override the system prompt")
        p.add_argument("--temperature", type=float, default=None)
        p.add_argument("--max-tokens", type=int, default=None, dest="max_tokens")
        p.add_argument("--stream", action="store_true")
        if allow_json:
            p.add_argument("--json", action="store_true", help="machine-readable output")
        p.add_argument("--dry-run", action="store_true", help="preview requests without sending them")

    p_chat = sub.add_parser("chat", help="interactive multi-turn chat (/help for commands)")
    add_call_flags(p_chat, allow_json=False)
    p_chat.add_argument("--web", action="store_true", help="enable live web search")
    p_chat.add_argument("--x-search", action="store_true", help="enable X search")
    p_chat.add_argument("--save", metavar="FILE", help="save Markdown on exit")
    p_chat.set_defaults(func=cmd_chat)

    p_batch = sub.add_parser("batch", help="process JSONL prompts sequentially")
    p_batch.add_argument("path", help="JSONL file or - for stdin")
    p_batch.add_argument("--out", metavar="FILE", help="write JSONL results to FILE")
    p_batch.add_argument("--fail-fast", action="store_true")
    p_batch.add_argument("--dry-run", action="store_true", help="print request bodies only")
    p_batch.set_defaults(func=cmd_batch)

    p_ask = sub.add_parser("ask", help="one prompt, one answer")
    p_ask.add_argument("prompt")
    p_ask.add_argument("--web", action="store_true", help="enable live web search")
    p_ask.add_argument("--x-search", action="store_true", dest="x_search")
    p_ask.add_argument("--domains", default=None, help="comma separated, max 5")
    p_ask.add_argument(
        "--image",
        action="append",
        dest="images",
        metavar="PATH|URL",
        help="attach an image (repeatable): a JPEG/PNG/WebP/ICO file or an https URL",
    )
    p_ask.add_argument(
        "--image-detail",
        choices=("low", "high", "auto"),
        default=None,
        dest="image_detail",
        help="image detail level (optional)",
    )
    add_call_flags(p_ask)
    p_ask.set_defaults(func=cmd_ask)

    p_research = sub.add_parser("research", help="live-web research brief")
    p_research.add_argument("question")
    p_research.add_argument("--domains", default=None)
    p_research.add_argument("--x-search", action="store_true", dest="x_search")
    p_research.add_argument("--web", action="store_true", default=True, help=argparse.SUPPRESS)
    add_call_flags(p_research)
    p_research.set_defaults(func=cmd_research)

    p_content = sub.add_parser("content", help="write or outline a Korean/English piece")
    p_content.add_argument("topic")
    p_content.add_argument("--audience", default=None)
    p_content.add_argument("--plan", action="store_true", help="return an outline as JSON")
    add_call_flags(p_content)
    p_content.set_defaults(func=cmd_content)

    p_review = sub.add_parser("review", help="structured code review of a file or stdin")
    p_review.add_argument("path", nargs="?", default="-")
    p_review.add_argument("--focus", default=None)
    p_review.add_argument("--language", default=None)
    p_review.add_argument("--json", action="store_true")
    p_review.add_argument("--dry-run", action="store_true")
    p_review.set_defaults(func=cmd_review)

    p_extract = sub.add_parser("extract", help="structured extraction with a JSON schema")
    p_extract.add_argument("path", nargs="?", default="-")
    p_extract.add_argument("--schema", default="code-review", choices=sorted(SCHEMAS))
    p_extract.add_argument("--schema-file", default=None, dest="schema_file")
    p_extract.add_argument("--name", default="result")
    p_extract.add_argument("--dry-run", action="store_true")
    p_extract.set_defaults(func=cmd_extract)

    p_presets = sub.add_parser("presets", help="list built-in presets")
    p_presets.add_argument("--json", action="store_true")
    p_presets.set_defaults(func=cmd_presets)

    p_models = sub.add_parser("models", help="list models for this API key")
    p_models.add_argument("--json", action="store_true")
    p_models.set_defaults(func=cmd_models)

    p_doctor = sub.add_parser("doctor", help="check configuration")
    p_doctor.add_argument("--check", action="store_true", help="call /models")
    p_doctor.add_argument("--require-key", action="store_true", dest="require_key")
    p_doctor.set_defaults(func=cmd_doctor)

    p_serve = sub.add_parser("serve", help="run the MCP server over stdio")
    p_serve.set_defaults(func=cmd_serve)

    return parser


def main(
    argv: Optional[Sequence[str]] = None,
    *,
    stdin: Optional[TextIO] = None,
    stdout: Optional[TextIO] = None,
    stderr: Optional[TextIO] = None,
) -> int:
    """Entry point. Returns a process exit code."""

    stdin = stdin or sys.stdin
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.batch_preview:
        if args.command != "batch":
            parser.error("global --dry-run is only supported for batch")
        args.dry_run = True

    try:
        func = args.func
        if func in (cmd_review, cmd_extract, cmd_batch, cmd_chat):
            return func(args, out, err, stdin)
        return func(args, out, err)
    except GrokConfigError as exc:
        print(f"{PROG}: configuration error: {exc}", file=err)
        return 2
    except GrokParseError as exc:
        print(f"{PROG}: could not parse the model output: {exc}", file=err)
        return 1
    except GrokError as exc:
        print(f"{PROG}: {exc}", file=err)
        return 1
    except FileNotFoundError as exc:
        print(f"{PROG}: file not found: {exc.filename}", file=err)
        return 2
    except KeyboardInterrupt:  # pragma: no cover - interactive
        print(f"\n{PROG}: interrupted", file=err)
        return 130


def entry() -> None:  # pragma: no cover - console script shim
    raise SystemExit(main())
