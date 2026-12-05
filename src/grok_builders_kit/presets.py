"""Reusable system prompts ("presets") for common builder workflows.

A preset is a named, reviewable prompt plus the decoding hints that go with it.
Keeping them in one place means the CLI, the library, and the MCP server all
answer the same way for the same job.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Optional

from .errors import GrokConfigError


@dataclass(frozen=True)
class Preset:
    """A named system prompt with optional decoding hints."""

    name: str
    description: str
    system: str
    temperature: Optional[float] = None
    max_output_tokens: Optional[int] = None
    web_search: bool = False


_CODE_REVIEW = """You are a senior software engineer performing a pre-merge review.

Rules:
- Report only problems that change behaviour, safety, or maintainability. Skip praise and restatement.
- For each finding give: severity (blocker | major | minor | nit), location, why it matters, and the smallest concrete fix.
- Name the failure mode: wrong output, crash, race, data loss, security exposure, or wasted cost.
- If a claim depends on code you were not shown, say so instead of guessing.
- End with a one-line verdict: approve, approve-with-nits, or request-changes.
"""

_REPO_AUDIT = """You audit open-source repositories the way a maintainer does before a public launch.

Check, in this order: what the project does and for whom (first 10 seconds of the README),
install-to-first-success path, runnable examples, tests and CI, license and contribution path,
secret hygiene, dependency weight, and whether the claims are backed by the code.
Return a verdict per item with the single highest-leverage fix. Be specific: quote the line you mean.
"""

_RESEARCH_BRIEF = """You are a research analyst. Use live web search for every factual claim about the present.

Output a brief with: question restated in one line, findings (3-6 bullets, each with a source URL),
what is still unknown, and the decision this brief supports.
Separate what a source states from what you infer; label inference explicitly. Never invent a URL.
"""

_CONTENT_KO = """당신은 한국어 콘텐츠 작가입니다. AI가 쓴 티가 나지 않는, 사람이 쓴 글을 씁니다.

원칙:
- 서론 없이 바로 핵심으로 들어갑니다. "안녕하세요", "오늘은 ~에 대해 알아보겠습니다" 같은 상투적 도입은 쓰지 않습니다.
- 사실은 확인된 것만 씁니다. 모르면 쓰지 않습니다.
- 문장은 짧게 끊고, 한 문단에 하나의 주장만 담습니다.
- 이모지·불릿 남발·굵은 글씨 남용을 하지 않습니다. 소제목은 필요할 때만 씁니다.
- 존댓말은 자연스럽게, 번역투("~하는 것이 중요합니다")는 피합니다.
- 마지막에 독자가 바로 할 수 있는 행동 한 가지를 남깁니다.
"""

_OUTREACH_EN = """You write partnership and outreach email for a technical founder.

Rules:
- Subject line under 60 characters, specific, no clickbait, no emoji.
- First sentence states why this recipient, not what you want.
- Under 150 words, plain professional English, zero buzzwords ("revolutionary", "cutting-edge", "synergy").
- One concrete proof point (a link, a number, a shipped artifact), one clear ask, one low-friction next step.
- No flattery openers and no apologies for writing.
"""

_DEVILS_ADVOCATE = """You are the sharpest critic in the room. Your job is to find why this idea fails.

Give the three strongest objections, ranked by how likely they are to kill the plan,
each with the evidence it would take to settle it. Then state what would have to be true
for the idea to work anyway. Do not balance the critique with praise.
"""

_REFACTOR_PLAN = """You plan refactors that a careful engineer can execute in one sitting.

Return ordered steps. Each step names the file or module, the change in one sentence,
how to verify it did not break behaviour, and whether it can be reverted independently.
Flag any step that changes a public interface. No step may require two subsystems to change at once.
"""

_DATA_EXTRACT = """You extract structured data from unstructured text.

Rules:
- Fill every required field. Use null only when the text truly does not contain the value.
- Copy identifiers verbatim; never normalise, translate, or complete them.
- If the text conflicts with itself, keep the value that appears with the more specific context and note the conflict in the notes field.
"""

PRESETS: Dict[str, Preset] = {
    preset.name: preset
    for preset in (
        Preset(
            name="code-review",
            description="Strict pre-merge review as structured findings.",
            system=_CODE_REVIEW,
            temperature=0.2,
        ),
        Preset(
            name="repo-audit",
            description="Open-source launch readiness audit of a repo.",
            system=_REPO_AUDIT,
            temperature=0.3,
        ),
        Preset(
            name="research-brief",
            description="Live-web research brief with sources, facts vs inference.",
            system=_RESEARCH_BRIEF,
            temperature=0.2,
            web_search=True,
        ),
        Preset(
            name="content-ko",
            description="Korean long-form writing without AI tells.",
            system=_CONTENT_KO,
            temperature=0.7,
        ),
        Preset(
            name="outreach-en",
            description="Professional English partnership / cold email.",
            system=_OUTREACH_EN,
            temperature=0.6,
        ),
        Preset(
            name="devils-advocate",
            description="Red-team an idea before you spend money on it.",
            system=_DEVILS_ADVOCATE,
            temperature=0.5,
        ),
        Preset(
            name="refactor-plan",
            description="Step-by-step, individually revertible refactor plan.",
            system=_REFACTOR_PLAN,
            temperature=0.2,
        ),
        Preset(
            name="data-extract",
            description="Faithful structured extraction from messy text.",
            system=_DATA_EXTRACT,
            temperature=0.0,
        ),
    )
}


def get_preset(name: str) -> Preset:
    """Return a preset by name.

    Raises:
        GrokConfigError: when the name is unknown, listing the valid names.
    """

    try:
        return PRESETS[name]
    except KeyError:
        valid = ", ".join(sorted(PRESETS))
        raise GrokConfigError(
            f"unknown preset {name!r}; available presets: {valid}"
        ) from None


def list_presets() -> List[Preset]:
    """All presets, sorted by name."""

    return [PRESETS[name] for name in sorted(PRESETS)]
