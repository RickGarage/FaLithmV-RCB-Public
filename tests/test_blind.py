"""The blind comparison: nothing gives a version away, and the numbers are those of the ratings."""
import json
import random
import re
import tempfile
import unittest
from pathlib import Path

from benchmarks import blind


class Blind(unittest.TestCase):
    def folder(self, d):
        cards = {f"o{n}": {"item": n, "area": "casual" if n < 6 else "changed", "versions": ["old"], "message": "m", "reply": "x"} for n in range(8)}
        cards |= {f"n{n}": {"item": n, "area": "casual" if n < 6 else "changed", "versions": ["new"], "message": "m", "reply": "y"} for n in range(8)}
        cards["same"] = {"item": 8, "area": "casual", "versions": ["old", "new"], "message": "m", "reply": "z"}
        (Path(d) / "KEY-do-not-share.json").write_text(json.dumps({"cards": cards}), encoding="utf-8")
        return cards

    def rating(self, d, name, marks):
        f = Path(d) / f"{name}.json"
        f.write_text(json.dumps({"rater": name, "ratings": marks}), encoding="utf-8")
        return f

    def test_scores_per_version(self):
        with tempfile.TemporaryDirectory() as d:
            cards = self.folder(d)
            files = [self.rating(d, who, {i: {"natural": min(5, (4 if i[0] == "n" else 2) + (n if i == "n0" else 0)), "silent": i[0] == "o", "marks": ["robotic"] if i[0] == "o" else []} for i in cards})
                     for n, who in enumerate(("a", "b"))]
            out = blind.score(d, files)
        whole = out["versions"]["all"]["natural"]
        self.assertEqual(whole["messages"], 7)                    # the messages chosen for their difference are no part of it
        self.assertGreater(whole["difference"], 1.5)
        self.assertGreater(whole["interval_95"][0], 0)
        self.assertEqual(out["versions"]["changed"]["silent"], {"messages": 2, "old": 1.0, "new": 0.0, "difference": -1.0, "interval_95": None})
        self.assertGreater(out["agreement"]["natural"], .8)
        self.assertGreater(out["marks"]["old"]["robotic"], .8)
        self.assertEqual(out["marks"]["new"]["robotic"], 0)

    def test_nobody_rated(self):
        with tempfile.TemporaryDirectory() as d:
            self.folder(d)
            out = blind.score(d, [self.rating(d, "a", {})])
        self.assertIn("nobody has rated", out["note"])
        self.assertIsNone(out["versions"]["all"]["natural"]["new"])

    def test_wrong_files_are_refused(self):
        with tempfile.TemporaryDirectory() as d:
            self.folder(d)
            for marks in ({"foreign": {"natural": 3}}, {"o1": {"natural": 6}}, {"o1": {"marks": ["great"]}}):
                with self.assertRaises(SystemExit):
                    blind.score(d, [self.rating(d, "a", marks)])
            same = self.rating(d, "a", {})
            with self.assertRaises(SystemExit):
                blind.score(d, [same, same])

    def test_pages_do_not_name_a_version(self):
        rows = [{"area": "casual", "group": "", "before": [], "message": f"پیام {n}"} for n in range(6)] + [{"area": "group", "group": "گروه", "before": [["علی", "سلام"]], "message": ["رضا", "خوبی؟"]}]
        with tempfile.TemporaryDirectory() as d:
            items, by = blind.items, blind._by
            blind.items = lambda *a: (rows, [])
            blind._by = lambda code, r: [{"before": [], "reply": f"جواب </script> {'یک' if 'OLDCODE' in str(code) and n < 5 else 'دو'}"} for n, _ in enumerate(r)]
            try:
                blind.build(d, "OLDCODE", 2, 6, 1)
            finally:
                blind.items, blind._by = items, by
            pages = [(Path(d) / f"rater-{n}.html").read_text(encoding="utf-8") for n in (1, 2)]
        data = [json.loads(re.search(r"const D = (.*);\n", p).group(1).replace("<\\/", "</")) for p in pages]
        self.assertEqual(len(data[0]["cards"]), 12)
        self.assertEqual({c["id"] for c in data[0]["cards"]}, {c["id"] for c in data[1]["cards"]})
        self.assertNotEqual([c["id"] for c in data[0]["cards"]], [c["id"] for c in data[1]["cards"]])
        for page, d in zip(pages, data):
            self.assertNotRegex(page, r"OLDCODE|versions|commit")
            self.assertEqual(page.count("</script>"), 1)
            self.assertEqual({k for c in d["cards"] for k in c}, {"id", "group", "before", "who", "message", "reply"})

    def test_two_replies_to_one_message_are_apart(self):
        cards = [{"_item": n // 2} for n in range(24)]
        order = [c["_item"] for c in blind.spread(cards, random.Random(1))]
        self.assertGreaterEqual(min(abs(a - b) for x in range(12) for a, b in [[i for i, v in enumerate(order) if v == x]]), 2)


if __name__ == "__main__":
    unittest.main()
