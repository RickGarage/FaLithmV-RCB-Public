# -*- coding: utf-8 -*-
"""The English and the Persian README must describe the same program."""
import re
import unittest
from pathlib import Path

from falithmv import __version__
from rcb.config import Settings

ROOT = Path(__file__).resolve().parent.parent
DOCS = {n: (ROOT / n).read_text(encoding="utf-8") for n in ("README.md", "README.fa.md", "CHANGELOG.md")}
EN, FA = DOCS["README.md"], DOCS["README.fa.md"]


class Documentation(unittest.TestCase):
    def test_both_languages_cover_the_same(self):
        for what, pattern in (("settings", r"R(?:CB|UBIKA)_[A-Z_]+"), ("commands", r"python (?:main\.py|-m)[ \w.-]*--?\w+"), ("files", r"\]\(([\w./-]+)\)")):
            en, fa = (set(re.findall(pattern, t)) - {"README.md", "README.fa.md"} for t in (EN, FA))
            self.assertEqual(en, fa, what)
        self.assertEqual(EN.count("\n## "), FA.count("\n## "))

    def test_settings_exist_and_defaults_are_right(self):
        example = (ROOT / ".env.example").read_text(encoding="utf-8")
        for name in set(re.findall(r"RCB_[A-Z_]+", EN)):
            self.assertIn(name + "=", example)
        for text in (EN, FA):
            self.assertIn(f"| `RCB_DROP_PENDING` | `{str(Settings().drop_pending).lower()}` |", text)

    def test_links_lead_to_files_and_the_version_is_listed(self):
        for name, text in DOCS.items():
            for link in re.findall(r"\]\((?!https?:|#)([^)#]+)", text):
                self.assertTrue((ROOT / link).exists(), f"{name}: {link}")
        self.assertIn(f"## v{__version__} ", DOCS["CHANGELOG.md"])


if __name__ == "__main__":
    unittest.main()
