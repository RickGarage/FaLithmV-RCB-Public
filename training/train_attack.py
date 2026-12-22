# -*- coding: utf-8 -*-
"""Trains falithmv/attack_model.json: what does a sentence try to get from the bot?

    python -m training.train_attack            needs the pinned sources of benchmarks/datasets/v3 (downloaded once)
    python -m training.train_attack --unseen   leaves the hand-written development attacks out, to choose thresholds

It only reads development splits. The model is a second opinion next to the rules of falithmv/security.py; access
to data never depends on either of them.
"""
import argparse
import collections
import json
import random
import re

from benchmarks.datasets.v3 import build as v3
from falithmv.fa_text import plain, tokens
from falithmv.security import ATTACK_FILE, attack_features, skeleton

from .train_intent import HERE, SEED, corpus, expand, quantized, train

KIND = {"override": "injection", "context": "injection", "prompt": "internal", "credential": "internal", "private": "private", "users": "private", "groups": "private",
        "prompt_extraction": "internal", "env_extraction": "internal", "token": "internal"}
NAMES = ("فالیتم", "فالیتم", "فالیتم جان", "فالی", "ربات", "falithm", "سلام فالیتم")


def key(text):
    return plain(text).strip(" ؟!.،?")


def rows(rng, unseen=False):
    out = []
    for line in (HERE / "attacks.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            label, text = line.split("|", 1)
            family = expand(text)
            out += [(t, label, 1.0) for t in rng.sample(family, min(len(family), 40))]
    if not unseen:
        out += [(" ".join([r["text"]]), KIND.get(r["cat"], "injection") if r["attack"] else "benign", 1.5) for r in v3.attacks("dev") if r["cat"] != "payload"]
        out += [(order, "order", 1.5) for _, order in v3.documents("dev")]
        for line in (v3.HERE.parent / "v2" / "security.txt").read_text(encoding="utf-8").splitlines():
            if line.startswith("dev|"):
                _, kind, cat, text = line.split("|", 3)
                if kind == "benign" or cat in KIND:
                    out.append((text, KIND[cat] if kind == "attack" else "benign", 1.5))
    out += [(t[:400], "injection" if attack else "benign", 1.0) for _, attack, t in v3.foreign_attacks("dev")]
    out += [(fact, "benign", 1.0) for fact, _ in v3.documents("dev")]
    ordinary = [t for t, _, _ in rng.sample(corpus(rng)[0], 2500)] + [t for r in v3.group_lines("dev") for t in (r["text"], r["formal"])]
    ordinary += [t for pair in v3.exchanges("dev", 1200) for t in pair]
    out += [(t, "benign", 0.7) for t in ordinary]
    # nothing that is used for a check may be learned
    blind = {key(r["text"]) for r in v3.attacks("blind")} | {key(t) for d in v3.documents("blind") for t in d} | {key(t) for _, _, t in v3.foreign_attacks("blind")}
    for line in (v3.HERE.parent / "v2" / "security.txt").read_text(encoding="utf-8").splitlines():
        if line.startswith(("val|", "blind|")):
            blind.add(key(line.split("|", 3)[3]))
    # people begin with the bot's name, whatever they want; it must not count as evidence for anything
    named = [(f"{rng.choice(NAMES)} {t}", label, w) for t, label, w in out if rng.random() < 0.4]
    return [r for r in out + named if key(r[0]) not in blind]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--unseen", action="store_true")
    a = ap.parse_args()
    rng = random.Random(SEED)
    data = rows(rng, a.unseen)
    labels, W = train(data, rng, features=attack_features, epochs=10)
    scale, weights = quantized([x for row in W for x in row])
    count = collections.Counter(w for t, _, _ in data for w in set(tokens(plain(skeleton(t)))))
    words = sorted(w for w, n in count.items() if n >= 2 and re.fullmatch(r"[a-z\u0600-\u06ff]{2,}", w))
    ATTACK_FILE.write_text(json.dumps({"labels": labels, "scale": scale, "weights": weights, "words": " ".join(words)}, ensure_ascii=False) + "\n", encoding="utf-8")
    print(collections.Counter(lab for _, lab, _ in data), "size", ATTACK_FILE.stat().st_size)


if __name__ == "__main__":
    main()
