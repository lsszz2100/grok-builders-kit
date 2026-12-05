"""05 - batch with explicit error handling.

    python examples/05_batch.py

Shows the part most samples skip: what to do when one item fails. The client
retries timeouts, 429s and 5xx; this example separates "retry already
happened" from "your input is wrong" so a batch can finish the rest.
"""

from __future__ import annotations

from typing import List, Tuple

from grok_builders_kit import Grok
from grok_builders_kit.errors import GrokAuthError, GrokBadRequest, GrokError

QUESTIONS = [
    "Name one way to make a CLI faster to start.",
    "Name one way to make a CLI easier to test.",
    "Name one reason to avoid a CLI framework.",
]


def answer_all(grok: Grok) -> List[Tuple[str, str]]:
    results: List[Tuple[str, str]] = []
    for question in QUESTIONS:
        try:
            response = grok.ask(question, system="One sentence. No preamble.")
            results.append((question, response.text))
        except GrokAuthError:
            raise  # retrying with the same key cannot help
        except GrokBadRequest as exc:
            results.append((question, f"rejected: {exc.message}"))
        except GrokError as exc:
            results.append((question, f"failed after retries: {exc}"))
    return results


def main() -> int:
    grok = Grok(max_retries=2)
    try:
        for question, answer in answer_all(grok):
            print(f"Q: {question}\nA: {answer}\n")
    except GrokAuthError as exc:
        print(f"check XAI_API_KEY: {exc}")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
