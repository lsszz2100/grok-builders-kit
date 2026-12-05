"""JSON Schemas used for structured outputs.

They stay inside the subset of JSON Schema the Grok API enforces (Draft
2020-12, ``additionalProperties: false``, no ``$ref`` through ``definitions``)
so responses are guaranteed to match instead of merely looking right.
"""

from __future__ import annotations

CODE_REVIEW_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["verdict", "summary", "findings"],
    "properties": {
        "verdict": {
            "type": "string",
            "enum": ["approve", "approve-with-nits", "request-changes"],
        },
        "summary": {
            "type": "string",
            "maxLength": 300,
            "description": "One or two sentences a maintainer can read in a PR list.",
        },
        "findings": {
            "type": "array",
            "maxItems": 12,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["severity", "location", "issue", "why", "fix"],
                "properties": {
                    "severity": {
                        "type": "string",
                        "enum": ["blocker", "major", "minor", "nit"],
                    },
                    "location": {
                        "type": "string",
                        "description": "file:line, function name, or the quoted line.",
                    },
                    "issue": {"type": "string", "maxLength": 200},
                    "why": {"type": "string", "maxLength": 400},
                    "fix": {"type": "string", "maxLength": 400},
                },
            },
        },
    },
}

RESEARCH_BRIEF_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["question", "findings", "unknowns", "decision"],
    "properties": {
        "question": {"type": "string", "maxLength": 200},
        "findings": {
            "type": "array",
            "minItems": 1,
            "maxItems": 8,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["claim", "source_url", "kind"],
                "properties": {
                    "claim": {"type": "string", "maxLength": 300},
                    "source_url": {"type": "string", "format": "uri"},
                    "kind": {"type": "string", "enum": ["stated", "inferred"]},
                },
            },
        },
        "unknowns": {
            "type": "array",
            "maxItems": 6,
            "items": {"type": "string", "maxLength": 200},
        },
        "decision": {"type": "string", "maxLength": 300},
    },
}

CONTENT_BRIEF_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["title", "angle", "outline", "sources_needed"],
    "properties": {
        "title": {"type": "string", "maxLength": 80},
        "angle": {
            "type": "string",
            "maxLength": 240,
            "description": "The single point the piece makes, in one sentence.",
        },
        "outline": {
            "type": "array",
            "minItems": 3,
            "maxItems": 10,
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["heading", "purpose"],
                "properties": {
                    "heading": {"type": "string", "maxLength": 80},
                    "purpose": {"type": "string", "maxLength": 200},
                },
            },
        },
        "sources_needed": {
            "type": "array",
            "maxItems": 6,
            "items": {"type": "string", "maxLength": 160},
        },
    },
}

SCHEMAS = {
    "code-review": CODE_REVIEW_SCHEMA,
    "research-brief": RESEARCH_BRIEF_SCHEMA,
    "content-brief": CONTENT_BRIEF_SCHEMA,
}
