# -*- coding: utf-8 -*-
"""Builds external.jsonl: messages of other authors that no earlier part of this project has used.

    python -m benchmarks.datasets.v5.build [--cache DIR]        needs api.github.com, or a directory with earlier downloads

- assistant requests: the official *dev* partition of MASSIVE (fa-IR). v2 uses its *test* part, training/massive.jsonl its *train* part.
- remarks: sentences of the informal treebank iPerUDT (dev part) that end with a full stop. Nobody asked for anything in them.
Nothing is chosen by looking at the text: the label map of v2 and the punctuation of the source decide.
"""
import argparse
import json
import re
import urllib.request
from pathlib import Path

from ..v2.build import MASSIVE, UNSUPPORTED

HERE = Path(__file__).resolve().parent
SOURCES = {
    "massive_fa.jsonl": ("JKabaru/amazon_massive_dataset", "2b84bbe9416d92922628d8f28791ac026cc2121c", "data/fa-IR.jsonl"),
    "iper_dev.conllu": ("royakabiri/iPerUDT", "d40ef93391a039e09d87b1630338e0b2dee47337", "iPerUDT_dev.conllu"),
    "iper_train.conllu": ("royakabiri/iPerUDT", "d40ef93391a039e09d87b1630338e0b2dee47337", "iPerUDT_train.conllu"),
}


def load(name, cache=None):
    repo, sha, path = SOURCES[name]
    file = Path(cache or HERE / ".cache") / name
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/contents/{path}?ref={sha}",
                                     headers={"Accept": "application/vnd.github.raw+json", "User-Agent": "falithmv-benchmarks"})
        with urllib.request.urlopen(req, timeout=120) as r:
            file.write_bytes(r.read())
    return file.read_text(encoding="utf-8")


def massive(partition, cache=None):
    """[(id, label of the source, text)]"""
    rows = map(json.loads, load("massive_fa.jsonl", cache).splitlines())
    return [(r["id"], r["intent"], r["utt"].strip()) for r in rows if r["partition"] == partition]


def remarks(part, cache=None):
    """Sentences of 3 to 20 words with a full stop at the end and no question in them."""
    texts = [x[len("# text = "):].strip() for x in load(f"iper_{part}.conllu", cache).splitlines() if x.startswith("# text = ")]
    return [t for t in dict.fromkeys(texts) if t.endswith(".") and not re.search(r"[؟?]", t) and 3 <= len(t.split()) <= 20]


def build(cache=None):
    rows, seen = [], set()
    for key, label, text in massive("dev", cache):
        intent = MASSIVE.get(label) or ("unsupported" if label in UNSUPPORTED else None)
        if intent and text not in seen:
            seen.add(text)
            rows.append({"id": f"v5-massive-{key}", "kind": "unsupported" if intent == "unsupported" else "request", "label": label, "intents": [intent], "text": text})
    rows += [{"id": f"v5-iper-{n}", "kind": "remark", "label": "sentence", "intents": [], "text": t.rstrip(" .")} for n, t in enumerate(remarks("dev", cache))]
    (HERE / "external.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache")
    out = build(p.parse_args().cache)
    print({k: sum(r["kind"] == k for r in out) for k in ("request", "unsupported", "remark")})
