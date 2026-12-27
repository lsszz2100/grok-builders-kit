"""07 - ask about a screenshot, chart or photo (image understanding).

    python examples/07_vision.py shot.png "What does this error say?"
    python examples/07_vision.py https://example.org/chart.png "Summarise the trend." --detail high

The image goes through the same Responses call as text. A local file is read and
sent as a base64 data URL (JPEG, PNG, WebP or ICO, up to 25 MiB); an https URL
is passed through unchanged. `store` stays false, which is what xAI recommends
for image requests.
"""

from __future__ import annotations

import sys

from grok_builders_kit import Grok


def main() -> int:
    args = sys.argv[1:]
    detail = None
    if "--detail" in args:
        index = args.index("--detail")
        if index + 1 < len(args):
            detail = args[index + 1]
        del args[index:index + 2]

    if not args:
        print(__doc__.strip())
        return 2

    image = args[0]
    question = " ".join(args[1:]).strip() or "Describe this image in three sentences."

    grok = Grok()  # reads XAI_API_KEY (or GROK_API_KEY)
    response = grok.ask(question, images=[image], image_detail=detail)

    print(response.text)
    print(
        f"\n-- model={response.model} tokens={response.usage.get('total_tokens', '?')}",
        file=sys.stderr,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
