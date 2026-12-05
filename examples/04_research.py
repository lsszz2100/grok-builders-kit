"""04 - live research: the answer comes with the URLs it came from.

    python examples/04_research.py "What changed in the latest Grok API release?"

Grok's server-side web search runs inside the request, so this stays a single
API call instead of a search-then-summarise pipeline you have to maintain.
"""

from __future__ import annotations

import sys

from grok_builders_kit import Grok


def main() -> int:
    question = " ".join(sys.argv[1:]).strip()
    if not question:
        question = "What changed in the latest Grok API release?"

    grok = Grok()
    response = grok.research(question, domains=None)

    print(response.text)
    if response.citations:
        print("\nSources")
        for url in response.citations:
            print(f"  - {url}")
    else:
        print("\n(no citations returned; treat claims as unverified)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
