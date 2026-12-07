"""Every language must provide the same keys and placeholders as English."""

import json
import re
import unittest
from pathlib import Path

FOLDER = Path(__file__).parents[1] / "custom_components" / "dio_433_revival" / "translations"


def flatten(node: dict, prefix: str = "") -> dict[str, str]:
    flat = {}
    for key, value in node.items():
        path = f"{prefix}.{key}"
        flat.update(flatten(value, path) if isinstance(value, dict) else {path: value})
    return flat


def load(language: str) -> dict[str, str]:
    return flatten(json.loads((FOLDER / f"{language}.json").read_text(encoding="utf-8")))


class TranslationTests(unittest.TestCase):
    def test_languages(self):
        self.assertEqual(
            sorted(path.stem for path in FOLDER.glob("*.json")),
            ["de", "en", "es", "fr", "it", "nl", "pt"],
        )

    def test_same_keys_and_placeholders(self):
        english = load("en")
        for path in FOLDER.glob("*.json"):
            other = load(path.stem)
            self.assertEqual(other.keys(), english.keys(), path.name)
            for key, text in english.items():
                self.assertTrue(other[key].strip(), f"{path.name} {key}")
                self.assertEqual(
                    sorted(re.findall(r"\{\w+\}", other[key])),
                    sorted(re.findall(r"\{\w+\}", text)),
                    f"{path.name} {key}",
                )


if __name__ == "__main__":
    unittest.main()
