"""06 - content planning in Korean, as JSON, before writing a word.

주제를 주면 개요(JSON)를 먼저 받고, 마음에 들면 본문을 씁니다.
    python examples/06_content_plan.py "AI 코딩 강의를 처음 시작하는 사람"
"""

from __future__ import annotations

import json
import sys

from grok_builders_kit import Grok


def main() -> int:
    topic = " ".join(sys.argv[1:]).strip() or "AI 코딩 강의를 처음 시작하는 사람"
    grok = Grok()

    plan = grok.content_plan(topic, audience="비전공자 직장인")
    print(json.dumps(plan, ensure_ascii=False, indent=2))

    # 개요가 확정된 뒤에만 본문을 요청합니다 (토큰과 재작업을 아낍니다).
    if "--write" in sys.argv:
        outline = "\n".join(f"- {item['heading']}" for item in plan["outline"])
        draft = grok.ask(
            f"주제: {topic}\n각도: {plan['angle']}\n개요:\n{outline}\n\n개요대로 1,200자 본문을 써 주세요.",
            preset="content-ko",
        )
        print("\n---\n")
        print(draft.text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
