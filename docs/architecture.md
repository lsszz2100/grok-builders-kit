# Architecture

Three layers, one dependency direction: `cli` and `mcp_server` call `client`,
`client` calls `transport`, and nothing calls upward.

```
        grok-kit CLI            MCP stdio server
             │                        │
             └──────────┬─────────────┘
                        ▼
                   Grok client           presets.py · schemas.py
                        │
                        ▼
                Transport protocol
                        │
             ┌──────────┴──────────┐
      UrllibTransport        your transport
      (stdlib, default)      (tests, proxies)
```

## Why the split

**Transport is a protocol, not a dependency.** The default implementation is
`urllib` so the package installs with zero dependencies and works on locked-down
build machines. Tests substitute a queued fake and assert what would have gone
over the wire — including headers, retry counts, and back-off — without patching
anything.

**The client knows nothing about argparse or JSON-RPC.** Both front ends are thin
translators over `Grok.ask`, `Grok.structured`, `Grok.ask_stream`, and
`Grok.review_code`. That is why the CLI and the MCP server cannot drift apart in
behaviour: there is one code path for each verb.

**Requests are data before they are bytes.** `Grok.build_request()` returns the
exact JSON body. `--dry-run` prints it, tests compare it, and reviewers can read
it. If the body is wrong, the bug is visible without a key or a network.

## Request lifecycle

```
ask(prompt, preset=...)
  │
  ├─ 1. resolve preset → system prompt, temperature, web_search default
  ├─ 2. build_request() → { model, input[], store, tools?, text.format? }
  ├─ 3. _send() → transport.post() with Authorization: Bearer <XAI_API_KEY>
  │       ├─ timeout / network error ──► retry (exponential back-off, jitter)
  │       ├─ 429 ──────────────────────► retry after Retry-After (capped)
  │       ├─ 5xx ──────────────────────► retry up to max_retries
  │       └─ 401/403/400 ──────────────► raise immediately, never retried
  ├─ 4. extract_output_text() → walk output[].content[].text
  └─ 5. GrokResponse(text, model, usage, citations, raw)
```

Streaming follows the same path with `stream: true`; the SSE reader keeps
`data:` frames, ignores comments and keep-alives, stops at `[DONE]`, and accepts
both the Responses event shape (`response.output_text.delta`) and the legacy
Chat Completions chunk shape.

## Error taxonomy

| Exception | Status | Retried | Meaning |
| --- | --- | --- | --- |
| `GrokConfigError` | – | no | missing key, unknown preset, bad history |
| `GrokTimeout` | – | yes | the socket gave up before the model did |
| `GrokNetworkError` | – | yes | DNS, TLS, connection reset |
| `GrokAuthError` | 401 / 403 | no | key invalid, revoked, or not entitled |
| `GrokBadRequest` | 400 / 404 / 422 | no | bad model name, rejected schema |
| `GrokRateLimitError` | 429 | yes | carries `retry_after` |
| `GrokServerError` | 5xx | yes | API-side failure |
| `GrokParseError` | 200 | no | body was not JSON, or not the requested JSON |

The distinction that matters in production: retried-and-failed means the service
is unhealthy, not retried means *your input* is wrong. A batch job can skip the
second kind and keep going.

## Privacy defaults

- `store` defaults to **False**: prompts and completions are not retained by the
  API unless the caller opts in (`--store`, or `Grok(store=True)`).
- The key is read from `XAI_API_KEY`, or `GROK_API_KEY` when the first is unset;
  it is never written to disk, logged, or included in the `--dry-run` output
  (which prints the body, not the header).
- `--dry-run` works with no key at all, so the CLI can be explored before an
  account exists.
- The default base URL is `https://api.grok.com/v1` (the Grok API host since
  2026-12-17). `https://api.x.ai/v1` is still accepted through `base_url=`,
  `--base-url` or `XAI_BASE_URL`.

## Image input

`build_request(..., images=[...], image_detail=...)` turns the final user message
into a content-part list: `input_image` parts first, then the `input_text` prompt.
A local file is read (25 MiB limit, JPEG/PNG/WebP/ICO) and encoded as a
`data:<mime>;base64,...` URL; `https://` and `data:image/...` URLs pass through.
The path is one function (`image_part`) shared by the CLI, the library and the
MCP tool, so all three send the same body.

## Structured output

Grok enforces a JSON Schema subset (Draft 2020-12, `additionalProperties: false`,
`$defs` for recursion). `schemas.py` stays inside that subset, so
`review_code()` returns findings that always have `severity`, `location`,
`issue`, `why`, and `fix` — no prompt engineering in the caller, and no regex
over prose in CI.
