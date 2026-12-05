"""Quality gates that run as tests: no secrets, and the docs stay honest."""

from __future__ import annotations

import pathlib
import re
import unittest

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", ".mypy_cache", "dist", "build", "*.egg-info"}
TEXT_SUFFIXES = {".py", ".md", ".toml", ".yml", ".yaml", ".json", ".txt", ".cfg", ".ini", ""}

SECRET_PATTERNS = {
    "xai key": re.compile(r"xai-[A-Za-z0-9]{16,}"),
    "openai-style key": re.compile(r"\bsk-[A-Za-z0-9]{20,}"),
    "github token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}"),
    "aws access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "private key block": re.compile("BEGIN " + r"(RSA |EC |OPENSSH )?" + "PRIVATE KEY"),
}


def iter_files():
    for path in REPO_ROOT.rglob("*"):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        if path.suffix.lower() not in TEXT_SUFFIXES:
            continue
        yield path


class SecretHygieneTests(unittest.TestCase):
    def test_repository_contains_no_credentials(self):
        offenders = []
        for path in iter_files():
            try:
                text = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for label, pattern in SECRET_PATTERNS.items():
                if pattern.search(text):
                    offenders.append(f"{path.relative_to(REPO_ROOT)}: {label}")
        self.assertEqual(offenders, [], f"possible secrets committed: {offenders}")

    def test_examples_read_the_key_from_the_environment(self):
        for path in (REPO_ROOT / "examples").glob("*.py"):
            text = path.read_text(encoding="utf-8")
            self.assertNotIn("api_key=\"", text, f"{path.name} hardcodes a key")

    def test_gitignore_covers_local_secrets(self):
        ignored = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        for entry in (".env", "__pycache__", ".venv"):
            self.assertIn(entry, ignored)


class DocumentationTests(unittest.TestCase):
    def test_readme_covers_the_promise_sections(self):
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        for heading in (
            "## Why this exists",
            "## Quick start",
            "## CLI",
            "## Library",
            "## MCP server",
            "## Architecture",
            "## Testing",
            "## Built for Grok for Builders",
        ):
            self.assertIn(heading, readme, f"README is missing {heading}")

    def test_readme_documents_the_current_default_model(self):
        readme = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("grok-4.7", readme)

    def test_license_is_mit_with_a_copyright_holder(self):
        license_text = (REPO_ROOT / "LICENSE").read_text(encoding="utf-8")
        self.assertIn("MIT License", license_text)
        self.assertIn("Sangseon Lee", license_text)

    def test_korean_readme_exists_and_links_back(self):
        korean = (REPO_ROOT / "README.ko.md").read_text(encoding="utf-8")
        self.assertIn("README.md", korean)


if __name__ == "__main__":
    unittest.main()
