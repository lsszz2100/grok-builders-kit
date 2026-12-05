# Security

## Reporting a vulnerability

Please use GitHub's private reporting: **Security → Advisories → Report a
vulnerability** on this repository. Do not open a public issue for a
vulnerability, and do not include an API key in any issue, PR, or log paste.

You can expect an acknowledgement within a few days. If the report concerns the
kit's own code (for example, a request that leaks the key into an error message),
a fix and a release follow; if it concerns the Grok API or the service behind
it, I will say so and point you to xAI's own channel.

## What this package does with your credentials

- The API key is read from `XAI_API_KEY` (or the `api_key` argument) and sent only
  in the `Authorization` header to the configured `base_url`.
- It is never written to disk, never logged, and never included in `--dry-run`
  output, which prints the request **body** and the URL only.
- `store` defaults to `false`, so prompts and completions are not retained by the
  API unless you opt in with `--store` or `Grok(store=True)`.
- `base_url` is configurable on purpose (proxies, gateways). If you point it at a
  host you do not control, that host receives the key — treat it as you would a
  password.

## Scope

This is a client library. Rate limits, content policy, and server-side data
handling are decisions of the API, not of this package.
