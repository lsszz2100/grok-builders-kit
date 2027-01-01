<div align="center">

# grok-builders-kit

**Grok from your terminal, your Python code, and your MCP client — with streaming, schema-guaranteed JSON, and live web/X search. No SDK. No dependencies.**

[![CI](https://github.com/lsszz2100/grok-builders-kit/actions/workflows/ci.yml/badge.svg)](https://github.com/lsszz2100/grok-builders-kit/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.9%20%7C%203.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-3776ab.svg)](pyproject.toml)
[![Dependencies](https://img.shields.io/badge/runtime%20dependencies-0-brightgreen.svg)](pyproject.toml)
[![MCP](https://img.shields.io/badge/MCP-stdio%20server-6b4fbb.svg)](docs/architecture.md)
[![Listed in awesome-mcp-servers](https://img.shields.io/badge/awesome--mcp--servers-TensorBlock-6b4fbb.svg)](https://github.com/TensorBlock/awesome-mcp-servers/blob/main/docs/ai--llm-integration.md)
[![Listed in Awesome MCP Servers](https://sagargupta.online/awesome-mcp-servers/badge.svg)](https://github.com/Sagargupta16/awesome-mcp-servers)
[![Listed in Awesome-MCP-Servers](https://img.shields.io/badge/awesome--mcp--servers-AIAnytime-6b4fbb.svg)](https://github.com/AIAnytime/Awesome-MCP-Servers)
[![GitHub stars](https://img.shields.io/github/stars/lsszz2100/grok-builders-kit?style=social)](https://github.com/lsszz2100/grok-builders-kit/stargazers)

**English** · [한국어](README.ko.md) · [中文](README.zh.md) · [日本語](README.ja.md) · [Architecture](docs/architecture.md) · [Examples](examples)

> Listed in [TensorBlock's awesome-mcp-servers](https://github.com/TensorBlock/awesome-mcp-servers/blob/main/docs/ai--llm-integration.md) under AI & LLM integration, in [Sagargupta16's awesome-mcp-servers](https://github.com/Sagargupta16/awesome-mcp-servers) under AI & ML, and in [AIAnytime's Awesome-MCP-Servers](https://github.com/AIAnytime/Awesome-MCP-Servers) under developer tools.

</div>

---

## Why this exists

The Grok API is OpenAI-compatible, so the first call takes two minutes. The tenth
call is where the work is: retries that respect `Retry-After`, a stream that does
not buffer the whole answer, a review whose output a CI job can parse, and a way
for an agent to call the model without a second toolchain.

This kit is that tenth call. It is deliberately small — one client, one
transport, eight presets, three schemas, a CLI, and an MCP server — and it runs
on the standard library alone. If you already use the official SDK and it fits,
keep it; this is for the places where a 40 MB dependency tree is the problem:
CI runners, air-gapped build boxes, `pipx` installs, and agent sandboxes that
allow exactly one Python file.

## Install

```bash
git clone https://github.com/lsszz2100/grok-builders-kit
cd grok-builders-kit
python -m pip install -e .          # gives you the `grok-kit` command
```

Or run it without installing anything:

```bash
PYTHONPATH=src python -m grok_builders_kit --help
```

The only requirement is Python 3.9+. Nothing else is installed, because there is
nothing else to install.

## Quick start

```bash
export XAI_API_KEY="xai-..."        # https://console.x.ai → API Keys (GROK_API_KEY also works)

grok-kit ask "Explain this stack trace like I wrote it" --stream
grok-kit review src/app.py --focus concurrency
grok-kit research "What changed in the latest Grok API release?"
grok-kit ask "What is in this screenshot?" --image shot.png --image-detail high
```

No key yet? Every command has `--dry-run`, which prints the exact request body
and exits without a network call:

```bash
$ grok-kit ask "hello" --web --dry-run
{
  "url": "https://api.grok.com/v1/responses",
  "json": {
    "model": "grok-4.7",
    "input": [{ "role": "user", "content": "hello" }],
    "store": false,
    "tools": [{ "type": "web_search" }]
  }
}
```

## What you get

| Piece | What it does | Why you'd care |
| --- | --- | --- |
| `Grok` client | Responses API, retries, typed errors | one call site you can reason about |
| Streaming | SSE deltas, first token fast | terminal UX without buffering |
| Structured output | JSON Schema enforced by the API | parse instead of regex |
| Live search | `web_search` / `x_search` server-side tools | current answers with citations |
| Image understanding | `input_image` parts: local file → base64 data URL, or https/data URL | ask about screenshots, charts and photos |
| 8 presets | reviewed system prompts | consistent output across a team |
| `grok-kit` CLI | ask / interactive chat / batch / review / research / content / extract | usable in 10 seconds |
| MCP server | 3 tools over stdio | agents can call Grok without code |
| `--dry-run` | prints the request body | reviewable, testable, key-free |

## CLI

| Command | Purpose |
| --- | --- |
| `ask "<prompt>"` | one prompt, one answer (`--stream`, `--web`, `--x-search`, `--image PATH|URL`, `--image-detail low|high|auto`, `--json`) |
| `chat` | interactive multi-turn REPL (`/help`, `/reset`, `/save`) |
| `batch <path>` | Process JSONL in order (or use `-` for stdin). `grok-kit batch prompts.jsonl --out results.jsonl --fail-fast` |
| `review <file\|->` | structured pre-merge review (`--focus`, `--language`) |
| `research "<question>"` | live-web brief with sources (`--domains a,b`) |
| `content "<topic>"` | Korean/English long-form writing; `--plan` returns an outline |
| `extract <file\|->` | schema-constrained extraction (`--schema`, `--schema-file`) |
| `presets` | list the built-in system prompts |
| `models` | list models visible to your key |
| `doctor` | check config; `--check` calls `/models` |
| `serve` | run the MCP server on stdio |

Each batch line contains a JSON object such as `{"id":"a","prompt":"Hello","web":true}`.
Only `prompt` is required. Omitted IDs become `null`. Blank lines and `#` comments
are skipped. Lines over 1,048,576 characters fail individually. Use `--dry-run`
to preview the request bodies without an API key.

Common flags: `--model`, `--preset`, `--system`, `--temperature`,
`--max-tokens`, `--json`, `--dry-run`, `--store` (off by default).

```bash
# A diff review in a pre-commit hook: exit code 1 blocks the commit
git diff --cached | grok-kit review - --language python --json > review.json

# Outline first, write second — cheaper than rewriting a bad draft
grok-kit content "AI 코딩 강의를 처음 시작하는 사람" --plan
```

Browse [templates](templates) for batch starters for code review, research and content planning.

## Chat

```sh
grok-kit chat --stream --save session.md
printf 'Hello\nSummarize our chat\n' | grok-kit chat --dry-run
```

`/help`, `/history`, `/reset` (`/new`), `/model [name]`, `/preset [name]`,
`/system [text]`, `/save [FILE]`, `/exit` (`/quit`).

Use `/system ""` to clear the override. Requests include the last 20 turns. Saving writes all turns since the last reset to a plain Markdown file.

## Vision (image understanding)

`grok-4.7` accepts images alongside text. Pass a local file, an `https://` URL or a
`data:image/...` URL; local files are read and sent as a base64 data URL (JPEG, PNG,
WebP or ICO; 25 MiB per image — the API limit).

```sh
grok-kit ask "What does this error screenshot say?" --image shot.png
grok-kit ask "Compare these two charts" --image a.png --image b.png --image-detail high
grok-kit ask "Describe this diagram" --image https://example.org/diagram.png
```

```python
answer = grok.ask(
    "Read the table in this screenshot and return it as CSV.",
    images=["shot.png"],
    image_detail="high",
)
```

The request puts `input_image` parts ahead of the `input_text` prompt in one user
message, the shape the Responses API expects:

```json
{"role": "user", "content": [
  {"type": "input_image", "image_url": "data:image/png;base64,...", "detail": "high"},
  {"type": "input_text", "text": "Read the table in this screenshot and return it as CSV."}
]}
```

`detail` is `low`, `high` or `auto` and optional. `store` stays `false` by default,
which is what xAI recommends for image requests. The MCP tool `grok_ask` takes the
same `images` and `image_detail` arguments. A runnable script is in
[examples/07_vision.py](examples/07_vision.py).

## Library

### Ask

```python
from grok_builders_kit import Grok

grok = Grok()                       # reads XAI_API_KEY (or GROK_API_KEY)
response = grok.ask("Why is this test flaky?", system="Be specific.")
print(response.text)
print(response.usage)               # {'input_tokens': ..., 'output_tokens': ...}
```

### Stream

```python
for piece in grok.stream_text("Write a haiku about compile errors."):
    print(piece, end="", flush=True)
```

### Guaranteed JSON

```python
from grok_builders_kit import Grok

grok = Grok()
review = grok.review_code(open("src/client.py").read(), focus="retry safety")

for finding in review["findings"]:
    print(finding["severity"], finding["location"], finding["fix"])
# review["verdict"] is one of: approve | approve-with-nits | request-changes
```

The schema travels with the request (`text.format = {"type": "json_schema", ...}`),
so the model cannot return prose where you asked for `findings[].severity`.

### Live research

```python
answer = grok.research("What shipped in the latest Grok release?",
                       domains=["x.ai", "docs.x.ai"])
print(answer.text)
print(answer.citations)             # ['https://...', ...]
```

### Presets

| Preset | Use it for |
| --- | --- |
| `code-review` | pre-merge findings, severity-ranked |
| `repo-audit` | open-source launch readiness |
| `research-brief` | live research, facts separated from inference |
| `content-ko` | Korean long-form without AI tells |
| `outreach-en` | partnership / cold email |
| `devils-advocate` | kill an idea before you fund it |
| `refactor-plan` | revertible steps, not a rewrite |
| `data-extract` | faithful extraction from messy text |

```python
grok.ask("이 글을 3문장으로 요약해 주세요", preset="content-ko")
```

`grok.build_request(prompt, preset="code-review")` returns the exact JSON body
that will be sent — presets are data, not magic.

### Errors you can branch on

```python
from grok_builders_kit.errors import GrokAuthError, GrokBadRequest, GrokError

try:
    grok.ask(question)
except GrokAuthError:       # 401/403 — key problem, retrying will not help
    ...
except GrokBadRequest as e: # 400 — your input is wrong
    print(e.message)
except GrokError:           # already retried: timeouts, 429, 5xx
    ...
```

## MCP server

Any MCP-capable client can hand work to Grok. Point it at the CLI:

```json
{
  "mcpServers": {
    "grok": {
      "command": "grok-kit",
      "args": ["serve"],
      "env": { "XAI_API_KEY": "xai-..." }
    }
  }
}
```

Tools exposed:

| Tool | Arguments | Returns |
| --- | --- | --- |
| `grok_ask` | `prompt`, `preset?`, `system?`, `web_search?`, `max_output_tokens?`, `images?`, `image_detail?` | text + sources |
| `grok_review` | `code`, `language?`, `focus?` | JSON findings |
| `grok_research` | `question`, `domains?` | answer + citations |

It speaks newline-delimited JSON-RPC 2.0 over stdio — the transport MCP clients
already use — and implements `initialize`, `tools/list`, `tools/call`, `ping`,
and empty `resources/list` / `prompts/list`. No MCP SDK is needed, so it runs in
sandboxes that cannot install one.

## Architecture

```
CLI (argparse) ──┐
                 ├──► Grok client ──► Transport (urllib) ──► api.grok.com/v1/responses
MCP (JSON-RPC) ──┘        │
                          └── presets.py · schemas.py
```

The client owns retry policy, error mapping, and payload construction. Both front
ends are thin translators, so the CLI and the MCP server cannot drift apart.
`build_request()` makes every request inspectable before it is bytes.

Full design notes, the request lifecycle, and the error table:
[docs/architecture.md](docs/architecture.md).

## Testing

```bash
make test        # unittest + pytest, no network, no API key
make dryrun      # prints real request bodies
```

The suite replaces the transport with a queue of scripted responses, so it
asserts on what would have gone over the wire: headers, retry counts, back-off
values, SSE framing, and CLI exit codes. Live calls are never part of CI.

| Gate | What it proves |
| --- | --- |
| 145 unit tests | client, streaming, vision, presets, schemas, CLI, MCP |
| matrix: 3.9 → 3.13 | no version-specific syntax slips in |
| `python -m build` + clean-venv install | the wheel actually works |
| MCP handshake job | `initialize` and `tools/list` answer from a real process |
| secret scan test | no key-shaped string can be committed |
| docs test | README keeps the sections it promises |

```bash
python -m unittest discover -s tests -t tests -v
python -m pytest
```

## Design decisions

- **Zero runtime dependencies.** `urllib` is enough for a JSON API. Fewer moving
  parts to audit on a build machine.
- **New API host, old host still accepted.** The default base URL is
  `https://api.grok.com/v1` — the Grok API's home since 2026-12-17. `api.x.ai`
  still works: pass `--base-url https://api.x.ai/v1` (or `XAI_BASE_URL`) or
  `Grok(base_url="https://api.x.ai/v1")`. The key is read from `XAI_API_KEY`, or
  `GROK_API_KEY` when the first is unset.
- **Vision input without an SDK.** `images=` reads local files into base64 data
  URLs and places them as `input_image` parts, leaving the text path untouched.
- **`store: false` by default.** Prompts are not retained server-side unless you
  ask for it; `--store` is the opt-in.
- **No silent retries on 4xx.** A 400 means the request is wrong, and retrying it
  only costs money.
- **`Retry-After` wins.** When the API says wait 2 seconds, we wait 2 seconds,
  capped by `max_backoff`.
- **Presets are plain data.** You can read, copy, or override every system prompt.

Not included yet: async client, image generation, video and voice endpoints. Each is a
small addition on top of this transport; the interfaces are already in place.

## Built for Grok for Builders

This kit is my entry for **Grok for Builders**: a small, honest tool that removes
the gap between "the API works" and "this is running in production". The bet is
that builders judge a tool by the boring parts — retries, exit codes, and what
happens when the key is missing — so those parts are the ones I got right first.

What I bring to the program: thirteen years teaching programming and IT to
beginners, eight technical books on AI-assisted development, and a habit of
shipping — 50+ Android apps on Google Play and open-source study material used by
developers learning Claude Code, Codex, and AI security.

- GitHub: [@lsszz2100](https://github.com/lsszz2100)
- Writing: [WikiDocs books](https://wikidocs.net/search?q=AI_Innovation_Studio) · [vibecodingschool.cloud](https://vibecodingschool.cloud)
- Community: [Telegram @aiinnovationstudio](https://t.me/aiinnovationstudio) · [LinkedIn](https://www.linkedin.com/in/soulai/)

If you are evaluating this repo: start with `make dryrun` (no key), then
`grok-kit review` on this codebase's own `client.py`. Both are fast, and both
show how the pieces fit.

## ⭐ If this saves you a dependency

If grok-builders-kit is useful to you, please **[star the repository](https://github.com/lsszz2100/grok-builders-kit/stargazers)** — it helps other builders find it. Bugs and ideas are welcome in [Issues](https://github.com/lsszz2100/grok-builders-kit/issues).

## License

MIT © Sangseon Lee (AI_Innovation_Studio). See [LICENSE](LICENSE).
