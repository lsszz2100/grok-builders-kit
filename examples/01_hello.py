"""01 - the smallest useful call.

    python examples/01_hello.py
    python examples/01_hello.py "Explain the difference between p99 and p999 latency."
"""

from __future__ import annotations

import sys

from grok_builders_kit import Grok, GrokConfigError

QUESTION = "In one short paragraph, what makes a CLI pleasant to use?"


def main() -> int:
    try:
        grok = Grok()  # reads XAI_API_KEY
    except GrokConfigError as exc:  # raised on the first request, not here
        print(exc)
        return 2

    question = " ".join(sys.argv[1:]).strip() or QUESTION
    response = grok.ask(question, system="Answer in at most 120 words. No preamble.")

    print(response.text)
    print(
        f"\n-- model={response.model} tokens={response.usage.get('total_tokens', '?')}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
