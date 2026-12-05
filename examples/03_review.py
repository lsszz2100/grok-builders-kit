"""03 - structured code review with a guaranteed JSON shape.

    python examples/03_review.py src/grok_builders_kit/client.py
    cat some.diff | python examples/03_review.py -

The schema lives in the request, so the response parses without regex, and a
CI job can fail the build on ``verdict == "request-changes"``.
"""

from __future__ import annotations

import json
import sys

from grok_builders_kit import Grok


def read(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def main() -> int:
    path = sys.argv[1] if len(sys.argv) > 1 else "-"
    code = read(path)
    if not code.strip():
        print("nothing to review", file=sys.stderr)
        return 2

    grok = Grok()
    result = grok.review_code(code, focus="correctness and retry safety")

    print(f"verdict: {result['verdict']}")
    print(result["summary"])
    for finding in result["findings"]:
        print(f"\n[{finding['severity']}] {finding['location']}")
        print(f"  {finding['issue']}")
        print(f"  fix: {finding['fix']}")

    print("\n-- JSON --")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["verdict"] == "approve" else 1


if __name__ == "__main__":
    raise SystemExit(main())
