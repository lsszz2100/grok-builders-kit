# Contributing

Small pull requests are welcome. This project optimises for reviewability, so a
change that is easy to read gets merged faster than a clever one.

## Setup

```bash
git clone https://github.com/lsszz2100/grok-builders-kit
cd grok-builders-kit
python -m pip install -e ".[dev]"
make test
```

## Ground rules

- **No new runtime dependencies.** The value of this package is that it installs
  with nothing. If a feature needs a library, it belongs in an optional extra
  with a clear justification in the PR.
- **Tests never touch the network.** Add a scripted response to
  `tests/fakes.py` instead of calling the API. `XAI_API_KEY` is never needed for
  `make test`.
- **No secrets, ever.** `tests/test_quality.py` scans the tree for key-shaped
  strings; a PR that trips it will not merge.
- **Behaviour changes need a test that fails without the change.**

## Adding a preset

1. Add a `Preset(...)` entry in `src/grok_builders_kit/presets.py` with a system
   prompt that states what to do *and* what not to do.
2. If the output should be structured, add a schema to `schemas.py` and register
   it in `SCHEMAS`.
3. Run `make test` — `tests/test_presets.py` enforces the invariants (names match
   keys, prompts are substantive, schemas are closed objects).

## Adding a CLI command

Wire it in `build_parser()` and give it a `cmd_*` function. Every command must
support `--dry-run`, print machine-readable output under `--json` where it makes
sense, and return an exit code: `0` success, `1` runtime failure, `2`
configuration or usage error.

## Style

- `ruff check .` must pass (`make lint`).
- Type hints on public functions; `from __future__ import annotations` everywhere.
- Comments explain *why*, not *what*.

## Commits and PRs

Conventional-ish subject lines (`feat:`, `fix:`, `docs:`, `test:`), a body that
says what changed and what you verified, and the output of `make test` in the PR
description.
