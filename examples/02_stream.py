"""02 - streaming: print tokens as they arrive, with a live token counter.

    python examples/02_stream.py "Write a haiku about compile errors."

Streaming matters for perceived latency; the model starts answering before the
full completion exists.
"""

from __future__ import annotations

import sys
import time

from grok_builders_kit import Grok


def main() -> int:
    prompt = " ".join(sys.argv[1:]).strip() or "Write a haiku about compile errors."
    grok = Grok()

    started = time.perf_counter()
    characters = 0
    first_token_at = None

    for piece in grok.stream_text(prompt):
        if first_token_at is None:
            first_token_at = time.perf_counter() - started
        characters += len(piece)
        sys.stdout.write(piece)
        sys.stdout.flush()

    elapsed = time.perf_counter() - started
    sys.stdout.write("\n")
    print(
        f"\n-- first token {first_token_at or 0:.2f}s, {characters} chars in {elapsed:.2f}s",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
