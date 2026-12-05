"""Preset and schema integrity: the prompts the product depends on stay stable."""

from __future__ import annotations

import pathlib
import sys
import unittest

_ROOT = pathlib.Path(__file__).resolve().parent
for _path in (str(_ROOT.parent / "src"), str(_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from grok_builders_kit.errors import GrokConfigError  # noqa: E402
from grok_builders_kit.presets import PRESETS, get_preset, list_presets  # noqa: E402
from grok_builders_kit.schemas import SCHEMAS  # noqa: E402


class PresetTests(unittest.TestCase):
    def test_registry_is_not_empty_and_names_match_keys(self):
        self.assertGreaterEqual(len(PRESETS), 8)
        for key, preset in PRESETS.items():
            self.assertEqual(key, preset.name)

    def test_every_preset_has_a_real_prompt(self):
        for preset in list_presets():
            self.assertGreater(len(preset.system), 200, preset.name)
            self.assertTrue(preset.description)

    def test_get_preset_returns_the_registry_entry(self):
        self.assertIs(get_preset("code-review"), PRESETS["code-review"])

    def test_unknown_preset_lists_alternatives(self):
        with self.assertRaises(GrokConfigError) as ctx:
            get_preset("does-not-exist")
        self.assertIn("code-review", str(ctx.exception))

    def test_list_presets_is_sorted(self):
        names = [preset.name for preset in list_presets()]
        self.assertEqual(names, sorted(names))

    def test_research_preset_enables_web_search_by_default(self):
        self.assertTrue(PRESETS["research-brief"].web_search)

    def test_code_review_preset_is_deterministic(self):
        self.assertLessEqual(PRESETS["code-review"].temperature, 0.3)


class SchemaTests(unittest.TestCase):
    def assert_object_schema(self, schema):
        self.assertEqual(schema["type"], "object")
        self.assertIs(schema["additionalProperties"], False)
        self.assertEqual(set(schema["required"]), set(schema["properties"]))

    def test_registered_schemas_are_closed_objects(self):
        for name, schema in SCHEMAS.items():
            with self.subTest(schema=name):
                self.assert_object_schema(schema)

    def test_code_review_schema_requires_actionable_findings(self):
        finding = SCHEMAS["code-review"]["properties"]["findings"]["items"]
        self.assertEqual(
            set(finding["required"]), {"severity", "location", "issue", "why", "fix"}
        )
        self.assertEqual(
            finding["properties"]["severity"]["enum"],
            ["blocker", "major", "minor", "nit"],
        )

    def test_all_object_properties_declare_a_type(self):
        def walk(node, path="root"):
            if isinstance(node, dict):
                if "properties" in node:
                    for key, value in node["properties"].items():
                        self.assertIn("type", value, f"{path}.{key} missing type")
                        walk(value, f"{path}.{key}")
                if "items" in node:
                    walk(node["items"], f"{path}[]")

        for name, schema in SCHEMAS.items():
            with self.subTest(schema=name):
                walk(schema, name)


if __name__ == "__main__":
    unittest.main()
