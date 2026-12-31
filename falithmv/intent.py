# -*- coding: utf-8 -*-
"""Statistical evidence about what a sentence wants: a small linear model over words and character n-grams.

It is not a language model. It only produces probabilities for a fixed list of intents, which the core weighs
against the evidence of the hand-written rules. Training: ``python -m training.train_intent``.
"""
import base64
import json
import math
import re
import zlib
from array import array
from functools import lru_cache
from pathlib import Path

from .fa_text import plain, tokens

BUCKETS = 1 << 13
MODEL_FILE = Path(__file__).with_name("intent_model.json")
MAX_WORDS = 40                        # the evidence of a sentence is in its first words; bounds the cost of long texts
_NUM = re.compile(r"\d+(?:[.,]\d+)?")


def features(text: str) -> list:
    """Hashed words, word pairs and the 2-4 letter pieces of each word (robust to slang endings and typos)."""
    p = _NUM.sub(" 0 ", plain(text)).replace("؟", " ")
    ws = tokens(p)[:MAX_WORDS]
    out = {f"w:{w}" for w in ws} | {f"b:{a} {b}" for a, b in zip(["^"] + ws, ws + ["$"])}
    for w in ws:
        x = f"<{w[:16]}>"
        out.update(x[i:i + n] for n in (2, 3, 4) for i in range(len(x) - n + 1))
    out.update("o:" + c for c in "+-*/=" if c in p)
    out.add(f"n:{min(len(ws), 8)}")
    return sorted({zlib.crc32(f.encode("utf-8")) % BUCKETS for f in out})


class IntentModel:
    def __init__(self, path: Path = MODEL_FILE):
        d = json.loads(Path(path).read_text(encoding="utf-8"))
        self.labels, self.scale = d["labels"], d["scale"]
        self.weights = array("b", base64.b85decode(d["weights"]))
        self.vocabulary = frozenset(d.get("vocabulary", "").split())
        self.lexicon = d.get("lexicon", "").split()     # words of the corpus, most frequent first; see latin.py
        step = d.get("boundary_scale", 0)               # see boundary.py; absent only while the model is being trained
        self.boundary = [x * step for x in array("b", base64.b85decode(d.get("boundary", "")))]

    def predict(self, text: str) -> dict:
        """{label: probability}; labels are «intent» or «intent.facet»."""
        return self.score(features(text))

    def score(self, f: list) -> dict:
        k, w = len(self.labels), self.weights
        s = [sum(column) for column in zip(*[w[i * k:i * k + k] for i in f])] or [0] * k        # integers: the same result in any order
        v = self.scale / math.sqrt(len(f) or 1)
        m = max(s)
        e = [math.exp((a - m) * v) for a in s]
        z = sum(e)
        return {lab: x / z for lab, x in zip(self.labels, e)}


@lru_cache(maxsize=1)
def model() -> IntentModel:
    return IntentModel()


class Evidence:
    """The probabilities of one sentence, summed per intent."""

    def __init__(self, probabilities: dict):
        self.labels = probabilities
        self.intents = {}
        for lab, p in probabilities.items():
            name = lab.split(".")[0]
            self.intents[name] = self.intents.get(name, 0.0) + p
        # «everyday» (a question only the people involved can answer) belongs to no algorithm. It says that searching is useless,
        # and must not make a question about the weather look less like one.
        self.everyday = self.intents.pop("everyday", 0.0)
        if self.everyday < 0.98:
            self.intents = {k: p / (1 - self.everyday) for k, p in self.intents.items()}
        ranked = sorted(self.intents.items(), key=lambda x: -x[1])
        self.best, self.p = ranked[0]
        self.margin = ranked[0][1] - ranked[1][1]

    def of(self, intent: str) -> float:
        return self.intents.get(intent, 0.0)

    def facet(self, intent: str) -> str:
        """The most likely facet of an intent («sad» for emotion)."""
        own = {lab.split(".")[1]: p for lab, p in self.labels.items() if lab.startswith(intent + ".")}
        return max(own, key=own.get) if own else ""


@lru_cache(maxsize=2048)
def evidence(text: str) -> Evidence:
    return Evidence(model().predict(text))
