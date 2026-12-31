# -*- coding: utf-8 -*-
"""Keeps the evaluation sets out of training, also when a sentence only comes close to one of theirs.

    python -m training.overlap            what the guard removes, per training source, and what is left (must be nothing)

Two sentences are near duplicates when they share at least 70% of their three-letter pieces (Jaccard index), after
spelling is normalised and punctuation dropped. An exact comparison is not enough: «پایتخت کانادا کجاست» in training
makes «پایتخت کانادا کجاست؟» or «پایتخت کانادا کجاس» in a test meaningless.
"""
import collections
import json
import re
from pathlib import Path

from falithmv.fa_text import plain

DATASETS = Path(__file__).resolve().parent.parent / "benchmarks" / "datasets"
NEAR = 0.7
OWN = ("v5/informal.txt", "v5/casual.txt", "v6/informal.txt", "v6/casual.txt", "v6/multi.txt", "v7/ways.txt")


def flat(text):
    return re.sub(r"[^\w]+", " ", plain(text)).strip()


def grams(text):
    x = f" {flat(text)} "
    return {x[i:i + 3] for i in range(len(x) - 2)}


class Sentences:
    """``text in sentences``: is it one of them, or nearly?"""

    def __init__(self, texts, near=NEAR):
        self.near, self.index, self.size, self.known = near, collections.defaultdict(list), [], {}
        for t in {flat(t) for t in texts} - {""}:
            pieces = grams(t)
            for g in pieces:
                self.index[g].append(len(self.size))
            self.size.append(len(pieces))

    def closeness(self, text):
        pieces = grams(text)
        shared = collections.Counter(i for g in pieces for i in self.index.get(g, ()))
        return max((n / (len(pieces) + self.size[i] - n) for i, n in shared.items()), default=0.0)

    def __contains__(self, text):
        key = flat(text)
        if key not in self.known:
            self.known[key] = self.closeness(key) >= self.near
        return self.known[key]

    def __len__(self):
        return len(self.size)


def _json(path):
    return map(json.loads, path.read_text(encoding="utf-8").splitlines())


def _v8():
    """The val and test rows of v8; its joined messages consist of its single ones."""
    out, base = collections.defaultdict(list), DATASETS / "v8"
    for r in _json(base / "native.jsonl"):
        if r["split"] != "dev" and r["kind"] == "single":
            out[f"v8/native-{r['split']}"].append(r["text"])
    out["v8/paib"] = [t for r in _json(base / "paib.jsonl") for t in (r["user_fa"], re.sub(r"<[^>]*>", " ", r["untrusted_fa"])) if t]
    for name in ("casual", "security", "long"):
        for line in (base / f"{name}.txt").read_text(encoding="utf-8").splitlines():
            split, *_, text = line.split("|") if "|" in line else ("", "")
            if split in ("val", "test"):
                out[f"v8/{name}"] += re.split(r"[؟?!.]\s+", text) if name == "long" else text.split(">>")
    for block in re.split(r"\n\s*\n", (base / "memory.txt").read_text(encoding="utf-8")):
        rows = [x for x in block.strip().splitlines() if not x.startswith(("#", "~"))]
        if rows and rows[0].startswith(("val|", "test|")):
            out["v8/memory"] += [re.sub(r"^\w@\w+: ", "", x).split(" => ")[0] for x in rows[1:]]
    return {k: [t for t in v if len(t.split()) > 1] for k, v in out.items()}


def evaluation(downloads=True, v8=True):
    """{name of an evaluation set: its sentences}; development rows are not evaluation. ``downloads=False``: without v3, whose texts are not stored here."""
    out = collections.defaultdict(list)
    for name, path in (("v2", "v2/independent.jsonl"), ("v1", "intents.jsonl")):
        for r in _json(DATASETS / path):
            if r["split"] != "dev":
                out[f"{name}/{r['split']}"].append(r["text"])
    for v in ("v5", "v6"):
        out[f"{v}/external"] = [r["text"] for r in _json(DATASETS / v / "external.jsonl")]
    for path in OWN:
        for line in (DATASETS / path).read_text(encoding="utf-8").splitlines():
            if line.startswith("held|"):
                out[path.split(".")[0]] += line.split("|")[-1].split(">>")
    for block in re.split(r"\n\s*\n", (DATASETS / "v7" / "scenes.txt").read_text(encoding="utf-8")):
        rows = block.strip().splitlines()
        if rows and rows[0].startswith("held|"):
            out["v7/scenes"] += [re.sub(r"^(?:[-+] )?\*?", "", x).split(" => ")[0] for x in rows[1:]]
    if downloads:
        from benchmarks.datasets.v3 import build as v3
        out["v3/blind"] = [r["text"] for r in v3.informal("blind")]
    return {**out, **(_v8() if v8 else {})}


def forbidden(downloads=True, v8=True):
    return Sentences(t for texts in evaluation(downloads, v8).values() for t in texts)


def main():
    import random

    from . import train_intent as T
    rng = random.Random(T.SEED)
    data, dropped, _, _ = T.corpus(rng)
    print(f"{len(data)} training sentences; {dropped} more were removed because an evaluation set has them or nearly has them")
    learned = Sentences(t for t, _, _ in data)
    for name, texts in sorted(evaluation().items()):
        near = sum(t in learned for t in texts)
        print(f"{name:14} {len(texts):5} sentences, {near} of them near a training sentence")


if __name__ == "__main__":
    main()
