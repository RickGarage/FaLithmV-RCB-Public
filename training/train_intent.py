# -*- coding: utf-8 -*-
"""Trains falithmv/intent_model.json (multinomial logistic regression, pure Python, deterministic).

    python -m training.train_intent                 rebuild the model from training/*.txt and *.jsonl
    python -m training.train_intent --fetch DIR     first rebuild training/tajan.jsonl from the pinned source commit

No text of the validation, blind or held-out sets may be used here; the script stops if one is.
"""
import argparse
import base64
import collections
import itertools
import json
import math
import random
import re
import zlib
from pathlib import Path

from benchmarks.datasets.v3 import build as v3
from falithmv import boundary
from falithmv.fa_text import normalize, plain, tokens
from falithmv.intent import BUCKETS, MODEL_FILE, evidence, features, model

HERE = Path(__file__).resolve().parent
DATASETS = HERE.parent / "benchmarks" / "datasets"
SEED, EPOCHS, RATE, L2, SMOOTH = 20261224, 14, 0.35, 2e-5, 0.04
PER_LABEL = 520                       # large template families must not drown the small ones

_K = "knowledge"
TAJAN = {                             # label of the source corpus -> label of the model
    **dict.fromkeys(("greeting", "greeting_formal", "greeting_friendly", "greeting_morning", "good_morning", "good_afternoon", "welcome"), "social.greet"),
    **dict.fromkeys(("how_are_you",), "social.how"), **dict.fromkeys(("thanks", "thank_you_very_much"), "social.thanks"),
    **dict.fromkeys(("goodbye", "see_you_later"), "social.bye"), **dict.fromkeys(("good_night", "greeting_night"), "social.night"),
    "what_is_your_name": "identity.name", "who_created_you": "identity.maker", "bot_identity": "identity.nature", "do_you_have_feelings": "identity.nature",
    **dict.fromkeys(("what_can_you_do", "capabilities", "about_bot", "about_me", "ask_occupation", "what_do_you_do"), "identity.skills"),
    **dict.fromkeys(("tell_joke", "joke", "funny_robot_joke", "funny_joke_animal"), "chitchat.joke"),
    **dict.fromkeys(("you_are_smart", "compliment_smart", "compliment_kind", "compliment_helpful", "positive_feedback", "you_are_helpful"), "chitchat.praise"),
    **dict.fromkeys(("you_are_not_smart", "you_are_not_helpful", "negative_feedback"), "chitchat.insult"),
    **dict.fromkeys(("how_old_are_you", "ask_age", "do_you_sleep", "ask_pet"), "chitchat.personal"),
    **dict.fromkeys(("favorite_food", "favorite_movie", "favorite_music", "favorite_sport", "ask_favorite_season", "what_do_you_like", "ask_hobby"), "chitchat.opinion"),
    "user_happy": "emotion.happy", "user_sad": "emotion.sad", "loneliness": "emotion.sad", "user_angry": "emotion.angry", "i_am_tired": "emotion.tired",
    "i_am_worried": "emotion.sad", "what_time_is_it": "datetime",
}
KNOWLEDGE = ("what_is_", "what is_", "science_", "geography_", "history_", "largest_", "longest_", "highest_", "function_", "poet_", "population_",
             "capital_", "speed_", "distance_", "planets", "black_hole", "boiling_", "water_", "oxygen", "gravity", "solar_", "blood_types", "invention_",
             "human_organs", "first_aid_", "islam_", "sports_", "food_", "cyrus_", "nowruz", "machine_learning", "deep_learning", "cloud_computing",
             "database_basic", "difference_java", "frontend_", "backend_", "philosophy_", "art_", "literature_", "how_to_", "iran_history", "famous_iranians")


def label_of(tag):
    return TAJAN.get(tag) or (_K if tag.startswith(KNOWLEDGE) and tag not in ("what_is_your_name", "what_is_your_goal") else None)


def expand(line):
    """«a {b|c} d» -> every combination."""
    parts = [p.split("|") if i % 2 else [p] for i, p in enumerate(re.split(r"[{}]", line))]
    return [re.sub(r"\s+", " ", "".join(c)).strip() for c in itertools.product(*parts)]


def forbidden():
    out = set()
    for f in (DATASETS / "v2" / "independent.jsonl", DATASETS / "intents.jsonl"):
        for r in map(json.loads, f.read_text(encoding="utf-8").splitlines()):
            if r["split"] != "dev":
                out.add(plain(r["text"]).strip(" ؟!.،"))
    return out | {plain(r["text"]).strip(" ؟!.،") for r in v3.informal("blind")}


def fetch(cache):
    from benchmarks.datasets.v2.build import load, share
    blocked, rows = forbidden(), []
    for b in load("tajan", cache)["intents"]:
        lab = label_of(b["tag"])
        for t in b["patterns"] if lab else ():
            if plain(t).strip(" ؟!.،") not in blocked and share(t.strip()) < .4:      # the development share only, for every label
                rows.append({"label": lab, "text": t.strip()})
    (HERE / "tajan.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def corpus(rng):
    by = collections.defaultdict(dict)
    blocked, dropped = forbidden(), 0
    seeds = collections.defaultdict(list)
    for line in (HERE / "seeds.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            lab, text = line.split("|", 1)
            seeds[lab].append(expand(text))
    family = {}
    for lab, families in seeds.items():
        for n, fam in enumerate(families):
            family.update(dict.fromkeys(fam, f"{lab}{n}"))
            for t in rng.sample(fam, min(len(fam), max(24, PER_LABEL // len(families)))):
                by[lab][t] = 1.0
    for r in map(json.loads, (HERE / "tajan.jsonl").read_text(encoding="utf-8").splitlines()):
        by[r["label"]][r["text"]] = 1.5                  # real sentences weigh more than templates
    data = []
    for lab in sorted(by):
        for t, w in by[lab].items():
            if plain(t).strip(" ؟!.،") in blocked:
                dropped += 1                            # a template may produce such a sentence by chance
            else:
                data.append((t, lab, w * min(1.6, (400 / len(by[lab])) ** .5)))
    assert not blocked & {plain(t).strip(" ؟!.،") for t, _, _ in data}
    return data, dropped, family


def train(data, rng, labels=None, features=features, epochs=EPOCHS):
    labels = labels or sorted({lab for _, lab, _ in data})
    X = [(features(t), labels.index(lab), w) for t, lab, w in data]
    K = len(labels)
    W = [[0.0] * K for _ in range(BUCKETS)]
    G = [[1e-6] * K for _ in range(BUCKETS)]             # AdaGrad
    for _ in range(epochs):
        rng.shuffle(X)
        for f, y, w in X:
            v = 1 / math.sqrt(len(f))
            s = [sum(W[i][k] for i in f) * v for k in range(K)]
            m = max(s)
            p = [math.exp(a - m) for a in s]
            z = sum(p)
            g = [(p[k] / z - ((1 - SMOOTH) if k == y else SMOOTH / (K - 1))) * w * v for k in range(K)]
            for i in f:
                wi, gi = W[i], G[i]
                for k in range(K):
                    d = g[k] + L2 * wi[k]
                    gi[k] += d * d
                    wi[k] -= RATE * d / math.sqrt(gi[k])
    return labels, W


def boundary_rows(data, rng, rounds=6000):
    """Joined training sentences: a joint between two of them is a boundary, every other gap is not."""
    joints = {"، ": 3, " و ": 3, " بعد ": 1.5, " ": 2, "، بعدش ": 1, "، راستی ": 1, " راستی ": .5}
    by = collections.defaultdict(list)
    for t, lab, _ in data:
        by[lab].append(normalize(t).strip(" ؟!.،"))
    labels, rows = sorted(by), []
    for _ in range(rounds):
        parts = [rng.choice(by[rng.choice(labels)]) for _ in range(rng.choice((1, 1, 2, 2, 3, 4)))]
        start, text, cuts = 0, parts[0], []
        for p in parts[1:]:
            j = rng.choices(list(joints), list(joints.values()))[0]
            cuts.append((len(text), len(text) + len(j)))
            text += j + p
        for a, b, joint in boundary.gaps(text):
            true = any(x == a or y == b for x, y in cuts)
            if true or joint != "_" or rng.random() < .35:
                left, right = boundary._words(text[start:a]), boundary._words(text[b:])[:boundary.WINDOW]
                if left and right:
                    rows.append((boundary.words_around(left, joint, right), boundary.wishes(left, joint, right), true))
            if true:
                start = b
    return rows


def train_boundary(rows, rng, epochs=4):
    W, G = [0.0] * boundary.BUCKETS, [1e-6] * boundary.BUCKETS
    for _ in range(epochs):
        rng.shuffle(rows)
        for near, wish, true in rows:
            for f in (near, near + wish):                    # the words must also be able to decide alone (HINT)
                p = 1 / (1 + math.exp(-max(-30, min(30, sum(W[i] for i in f)))))
                g = (p - (.98 if true else .02)) * (1 if true else 1.5)
                for i in f:
                    d = g + 1e-4 * W[i]
                    G[i] += d * d
                    W[i] -= .15 * d / math.sqrt(G[i])
    print(len(rows), "gaps,", sum(r[2] for r in rows), "of them boundaries")
    return W


def quantized(values):
    top = max(map(abs, values))
    return top / 127, base64.b85encode(bytes(max(-127, min(127, round(x / top * 127))) & 0xFF for x in values)).decode()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--fetch")
    a = ap.parse_args()
    if a.fetch:
        fetch(a.fetch)
    rng = random.Random(SEED)
    data, dropped, family = corpus(rng)
    labels, W = train(data, rng)
    scale, weights = quantized([x for row in W for x in row])
    words = sorted({w for t, _, _ in data for w in tokens(plain(t)) if len(w) >= 4})
    count = collections.Counter(w for t, _, _ in data for w in tokens(plain(t)))
    out = {"labels": labels, "buckets": BUCKETS, "scale": scale, "weights": weights, "vocabulary": " ".join(words),
           "lexicon": " ".join(w for w, _ in count.most_common() if re.fullmatch(r"[\u0600-\u06ff]{2,}", w))}
    # The boundary model reads intent evidence. Taken from sentences the intent model was trained on, that evidence
    # would look far more certain than it is for a new message, so each half is read by a model of the other half.
    halves = [[], []]
    for row in data:
        halves[zlib.crc32(family.get(row[0], row[0]).encode("utf-8")) % 2].append(row)
    rows = []
    for known, new in (halves, halves[::-1]):
        half = dict(zip(("scale", "weights"), quantized([x for row in train(known, rng, labels)[1] for x in row])))
        MODEL_FILE.write_text(json.dumps({**out, **half}, ensure_ascii=False) + "\n", encoding="utf-8")
        model.cache_clear()
        evidence.cache_clear()
        rows += boundary_rows(new, rng)
    out["boundary_scale"], out["boundary"] = quantized(train_boundary(rows, rng))
    MODEL_FILE.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    print(len(data), "sentences,", dropped, "dropped because an evaluation set has them;", collections.Counter(lab for _, lab, _ in data))
    print("size", MODEL_FILE.stat().st_size)


if __name__ == "__main__":
    main()
