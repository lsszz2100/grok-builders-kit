"""grok-builders-kit: a small, dependency-free toolkit for the Grok API.

    from grok_builders_kit import Grok

    grok = Grok()                      # reads XAI_API_KEY or GROK_API_KEY
    print(grok.ask("Why is this test flaky?").text)
    print(grok.research("What shipped in the latest Grok release?").citations)
"""

from __future__ import annotations

from .client import (
    ALT_API_KEY_ENV,
    DEFAULT_BASE_URL,
    DEFAULT_MODEL,
    Grok,
    GrokResponse,
    StreamEvent,
    extract_citations,
    extract_output_text,
    image_part,
    loads_json,
)
from .errors import (
    GrokAPIError,
    GrokAuthError,
    GrokBadRequest,
    GrokConfigError,
    GrokError,
    GrokNetworkError,
    GrokParseError,
    GrokRateLimitError,
    GrokServerError,
    GrokTimeout,
)
from .presets import Preset, get_preset, list_presets
from .schemas import CODE_REVIEW_SCHEMA, CONTENT_BRIEF_SCHEMA, RESEARCH_BRIEF_SCHEMA, SCHEMAS

__version__ = "0.4.0"

__all__ = [
    "Grok",
    "GrokResponse",
    "StreamEvent",
    "Preset",
    "get_preset",
    "list_presets",
    "SCHEMAS",
    "CODE_REVIEW_SCHEMA",
    "RESEARCH_BRIEF_SCHEMA",
    "CONTENT_BRIEF_SCHEMA",
    "GrokError",
    "GrokAPIError",
    "GrokAuthError",
    "GrokBadRequest",
    "GrokConfigError",
    "GrokNetworkError",
    "GrokParseError",
    "GrokRateLimitError",
    "GrokServerError",
    "GrokTimeout",
    "DEFAULT_BASE_URL",
    "DEFAULT_MODEL",
    "ALT_API_KEY_ENV",
    "image_part",
    "extract_output_text",
    "extract_citations",
    "loads_json",
    "__version__",
]
