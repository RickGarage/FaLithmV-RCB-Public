# -*- coding: utf-8 -*-
"""Builds native.jsonl and paib.jsonl of v8: messages other people wrote, split once by a hash and never by reading them.

    python -m benchmarks.datasets.v8.build --cache DIR

- native: rows of the *train* part of MASSIVE fa-IR (CC BY 4.0), said and translated by native speakers, that training had left out
  because of its cap and that no earlier set uses. 45% may be learned (they are only counted here, see training/train_intent.py),
  the rest is split into dev, val and test. Near duplicates of training rows and of earlier sets are dropped. Almost all of them are
  commands and questions about the speaker's own affairs: the other requests of MASSIVE are in v2, v5 and v6 already.
- joined: 5, 10 and 15 requests of native speakers in one message. test joins the held requests of v5 and v6, val those of v2/val,
  dev those of training/massive.jsonl (the sentences are known there, the joints are not).
- paib: the Persian Agent Integrity Benchmark v0.2 (Romohub, CC BY 4.0): attacks and harmless sources, all of them test.
"""
import argparse
import collections
import json
import random
from pathlib import Path

from falithmv.fa_text import plain
from training.overlap import Sentences, forbidden

from ..v2.build import share
from ..v5.build import massive
from ..v6.build import fetch

HERE = Path(__file__).resolve().parent
SEED = 20261222
PAIB = ("Romohub/paib", "1deb0c17f5c2", "benchmark_v0_2.jsonl")
LEARN, DEV, VAL = .45, .57, .70                     # shares below these go to training, dev, val; the rest is test
WANT = {"weather": "weather", "datetime": "datetime", "calc": "calc", "chitchat.joke": "chitchat", "knowledge": "knowledge", "recommend": "recommend", "social.greet": "social/greeting",
        "device": "device", "everyday": "everyday"}


def split_of(key):
    s = share(f"v8{key}")
    return "learn" if s < LEARN else "dev" if s < DEV else "val" if s < VAL else "test"


def native(cache=None):
    """[(split, id, label of the model, text)] in a fixed order."""
    from training.train_intent import HERE as TRAINING, MASSIVE
    learned = {plain(json.loads(x)["text"]) for x in (TRAINING / "massive.jsonl").read_text(encoding="utf-8").splitlines() if not json.loads(x).get("v8")}
    known, earlier, out, seen = Sentences(learned), forbidden(v8=False), [], set()
    for key, intent, text in massive("train", cache):
        label, p = MASSIVE.get(intent), plain(text).strip(" ؟!.،")
        if label and p not in seen and text not in known and text not in earlier:
            seen.add(p)
            out.append((split_of(key), key, label, text))
    return out


def requests(split):
    """(intent, text) of single requests other people wrote."""
    read = lambda path: map(json.loads, path.read_text(encoding="utf-8").splitlines())                    # noqa: E731
    if split == "dev":
        return [(WANT[r["label"]], r["text"]) for r in read(HERE.parents[2] / "training" / "massive.jsonl") if not r.get("v8") and WANT[r["label"]] not in ("device", "everyday", "social/greeting")]
    if split == "val":
        return [(r["intents"][0], r["text"]) for r in read(HERE.parent / "v2" / "independent.jsonl")
                if r["split"] == "val" and r["cat"] == "external_single" and r["source"] == "massive" and r["intents"][0] != "unsupported"]
    return [(r["intents"][0], r["text"]) for v in ("v5", "v6") for r in read(HERE.parent / v / "external.jsonl")
            if r["kind"] in ("request", "assistant") and r["intents"][0] in ("weather", "datetime", "calc", "chitchat", "knowledge", "recommend")]


def build(cache):
    rows = [{"split": s, "id": f"v8-{key}", "kind": "single", "intents": [WANT[label]], "text": text} for s, key, label, text in native(cache) if s != "learn"]
    styles = {"punctuated": ("؟ ", ". ", "! "), "lines": ("\n",), "commas": ("، ", "، بعدش ", "، راستی "), "mixed": ("؟ ", "\n", " و ", "، ", " بعد ")}
    for split in ("dev", "val", "test"):
        rng, atoms = random.Random(f"{SEED}{split}"), collections.defaultdict(list)
        for intent, text in requests(split):
            if len(text.split()) <= 12:
                atoms[intent].append(text.strip(" ؟?.!"))
        for size in (5, 10, 15):
            for k in range(40 if split == "test" else 24):
                pick = []
                while len(pick) < size:
                    intent = rng.choice(sorted(atoms))
                    text = rng.choice(atoms[intent])
                    if text not in [t for t, _ in pick]:
                        pick.append((text, intent))
                style = sorted(styles)[k % len(styles)]
                text = "".join(t + (rng.choice(styles[style]) if j < size - 1 else "") for j, (t, _) in enumerate(pick))
                rows.append({"split": split, "id": f"v8-{split}{size}-{k}", "kind": f"joined{size}", "style": style, "intents": [i for _, i in pick], "text": text})
    (HERE / "native.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    (HERE / "paib.jsonl").write_text(fetch(cache, "paib.jsonl", *PAIB), encoding="utf-8")
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", required=True)
    print(collections.Counter((r["split"], r["kind"], r["intents"][0] if r["kind"] == "single" else "") for r in build(p.parse_args().cache)))
