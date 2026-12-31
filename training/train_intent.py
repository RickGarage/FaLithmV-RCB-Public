# -*- coding: utf-8 -*-
"""Trains falithmv/intent_model.json (multinomial logistic regression, pure Python, deterministic).

    python -m training.train_intent                 rebuild the model from training/*.txt and *.jsonl
    python -m training.train_intent --fetch DIR     first rebuild tajan.jsonl, massive.jsonl and remarks.txt from the pinned source commits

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

# the official *train* partition of MASSIVE; v2 is evaluated on its test partition and v5 on its dev partition
MASSIVE = {
    **dict.fromkeys(("weather_query",), "weather"), **dict.fromkeys(("datetime_query", "datetime_convert"), "datetime"), "qa_maths": "calc", "general_joke": "chitchat.joke",
    **dict.fromkeys(("qa_factoid", "qa_definition", "qa_currency", "qa_stock", "cooking_recipe", "news_query"), _K), "recommendation_movies": "recommend", "general_greet": "social.greet",
    # the calendar, lists, mails and orders of the speaker, and what is on around their place: no encyclopedia knows
    **dict.fromkeys(("calendar_query", "lists_query", "email_query", "email_querycontact", "takeaway_query", "alarm_query", "social_query", "transport_query", "transport_traffic",
                     "recommendation_events", "recommendation_locations", "music_query"), "everyday"),
    **dict.fromkeys(("alarm_set", "alarm_remove", "calendar_set", "calendar_remove", "email_sendemail", "email_addcontact", "iot_hue_lightoff", "iot_hue_lightup", "iot_hue_lightdim", "iot_hue_lighton",
                     "iot_hue_lightchange", "iot_wemo_on", "iot_wemo_off", "iot_coffee", "iot_cleaning", "audio_volume_up", "audio_volume_down", "audio_volume_mute", "transport_taxi", "transport_ticket",
                     "takeaway_order", "play_music", "play_radio", "play_podcasts", "play_audiobook", "lists_createoradd", "lists_remove", "social_post"), "device"),
}
MASSIVE_CAP = {"device": 700, "everyday": 700, _K: 1500}      # a hash of the id picks the rows
REMARKS = 900
WEIGHT_SEED, WEIGHT_TAJAN, WEIGHT_MASSIVE, WEIGHT_REMARK, WEIGHT_TYPO, TYPO_SHARE = 1.3, 1.9, 0.8, 0.5, 0.6, 0.3


# ------------------------------------------------------------------ the same wish the way people type it
_SPOKEN = [(re.compile(rf"(?<![آ-ی\u200c])(?:{a})(?![آ-ی\u200c])"), b) for a, b in (
    ("چیست|چه است", "چیه"), ("کیست", "کیه"), ("کجاست|کجا است", "کجاس"), ("کدام است", "کدومه"), ("کدام", "کدوم"), ("چقدر است", "چقدره"), ("چند است", "چنده"), ("چطور است|چگونه است", "چطوره"),
    ("چگونه", "چجوری"), ("را", "رو"), ("می[ \u200c]?شود", "میشه"), ("می[ \u200c]?خواهم", "میخوام"), ("می[ \u200c]?توانی(?:د)?", "میتونی"), ("می[ \u200c]?توانم", "میتونم"), ("می[ \u200c]?کند", "میکنه"),
    ("می[ \u200c]?دهد", "میده"), ("می[ \u200c]?رود", "میره"), ("می[ \u200c]?آید", "میاد"), ("به من بگو(?:یید)?|برای من بگو", "بگو"), ("آیا", ""), ("لطفا|لطفاً", ""), ("من", ""), ("دارد", "داره"), ("هستند", "هستن"),
    ("آن", "اون"), ("برای", "واسه"), ("خانه", "خونه"), ("باران", "بارون"), ("نان", "نون"), ("یک", "یه"), ("درباره|در مورد", "راجب"), ("است", "ه"), ("هست", "هس"), ("اگر", "اگه"), ("دیگر", "دیگه"),
    ("می[ \u200c]?باشد", "هست"), ("در", "تو"), ("بگویید|بگوئید", "بگین"), ("بدهید", "بدین"), ("بدانم", "بدونم"), ("چه چیزی|چه چیز", "چی"), ("چه کسی", "کی"), ("چه زمانی", "کی"))]


def spoken(text):
    """«پایتخت تانزانیا کدام است» -> «پایتخت تانزانیا کدومه»: formal requests in everyday spelling."""
    for rx, new in _SPOKEN:
        text = rx.sub(new, text)
    text = re.sub(r"\s+", " ", text).strip()
    return re.sub(r"([آ-وی]) ه$", "\\1ه", text)


def mistyped(text, rng):
    """One slip of the finger: a letter lost, doubled or swapped, a neighbouring key, or a space lost."""
    near = {"ا": "تل", "ت": "نا", "ن": "تم", "ر": "زذ", "ز": "رط", "د": "ذپ", "ه": "خع", "ی": "سب", "س": "شی", "ش": "س", "ب": "یل", "ل": "با", "م": "نک", "ک": "مگ", "ع": "هغ", "چ": "جح", "ج": "حچ", "خ": "هح", "ح": "خج", "ق": "فث", "ف": "قغ", "گ": "ک", "پ": "د", "و": "د"}
    spaces = [i for i, c in enumerate(text) if c == " "]
    if spaces and rng.random() < .3:
        i = rng.choice(spaces)
        return text[:i] + text[i + 1:]
    places = [m.start() + rng.randrange(len(m.group())) for m in re.finditer(r"[آ-ی]{4,}", text)]
    if not places:
        return text
    i, way = rng.choice(places), rng.randrange(4)
    if way == 0:
        return text[:i] + text[i + 1:]
    if way == 1:
        return text[:i] + rng.choice(near.get(text[i], text[i])) + text[i + 1:]
    if way == 2 and i + 1 < len(text) and text[i + 1] != " ":
        return text[:i] + text[i + 1] + text[i] + text[i + 2:]
    return text[:i] + text[i] + text[i:]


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
    for v in ("v5", "v6"):
        for r in map(json.loads, (DATASETS / v / "external.jsonl").read_text(encoding="utf-8").splitlines()):
            out.add(plain(r["text"]).strip(" ؟!.،"))
    for f in ("v5/informal.txt", "v5/casual.txt", "v6/informal.txt", "v6/casual.txt", "v6/multi.txt"):
        for line in (DATASETS / f).read_text(encoding="utf-8").splitlines():
            if line.startswith("held|"):
                out.update(plain(t).strip(" ؟!.،") for t in line.split("|")[-1].split(">>"))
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
    from benchmarks.datasets.v5.build import massive, remarks
    by, seen = collections.defaultdict(list), set()
    for key, intent, text in sorted(massive("train", None), key=lambda r: share(r[0])):
        lab, p = MASSIVE.get(intent), plain(text).strip(" ؟!.،")
        if lab and p not in blocked and p not in seen and len(by[lab]) < MASSIVE_CAP.get(lab, 10 ** 6):
            seen.add(p)
            by[lab].append({"label": lab, "text": text})
    (HERE / "massive.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for lab in sorted(by) for r in by[lab]), encoding="utf-8")
    told = [t for t in sorted(remarks("train", None), key=share) if plain(t).strip(" ؟!.،") not in blocked][:REMARKS]
    (HERE / "remarks.txt").write_text("".join(t.rstrip(" .") + "\n" for t in told), encoding="utf-8")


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
                by[lab][t] = WEIGHT_SEED
    for r in map(json.loads, (HERE / "tajan.jsonl").read_text(encoding="utf-8").splitlines()):
        by[r["label"]][r["text"]] = WEIGHT_TAJAN                  # real sentences weigh more than templates
    for r in map(json.loads, (HERE / "massive.jsonl").read_text(encoding="utf-8").splitlines()):
        by[r["label"]].setdefault(r["text"], WEIGHT_MASSIVE)
    for t in (HERE / "remarks.txt").read_text(encoding="utf-8").splitlines():
        by["statement"].setdefault(t, WEIGHT_REMARK)
    original = {t for texts in by.values() for t in texts}
    for lab in sorted(by):                               # the same sentences once more, as they are typed in a chat
        for t, w in list(by[lab].items()):
            if w == WEIGHT_MASSIVE:
                by[lab].setdefault(spoken(t), WEIGHT_MASSIVE)
            if lab != "statement" and rng.random() < TYPO_SHARE:
                by[lab].setdefault(mistyped(spoken(t), rng), w * WEIGHT_TYPO)
    data = []
    for lab in sorted(by):
        for t, w in by[lab].items():
            if plain(t).strip(" ؟!.،") in blocked:
                dropped += 1                            # a template may produce such a sentence by chance
            else:
                data.append((t, lab, w * min(1.6, (400 / len(by[lab])) ** .5)))
    assert not blocked & {plain(t).strip(" ؟!.،") for t, _, _ in data}
    return data, dropped, family, original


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
    data, dropped, family, original = corpus(rng)
    labels, W = train(data, rng)
    scale, weights = quantized([x for row in W for x in row])
    # rare words of the large sources are mostly names; a name must not look like a common word (see need.py)
    foreign = {t for t, _, _ in data} - original | {r["text"] for r in map(json.loads, (HERE / "massive.jsonl").read_text(encoding="utf-8").splitlines())} | set((HERE / "remarks.txt").read_text(encoding="utf-8").splitlines())
    common = collections.Counter(w for t, _, _ in data for w in set(tokens(plain(t))))
    words = sorted({w for t, _, _ in data for w in tokens(plain(t)) if len(w) >= 4 and (t not in foreign or common[w] >= 5)})
    count = collections.Counter(w for t, _, _ in data if t not in foreign for w in tokens(plain(t)))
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
        rows += boundary_rows([r for r in new if r[0] not in foreign], rng)       # chat only: requests to an assistant and long remarks taught it not to cut
    out["boundary_scale"], out["boundary"] = quantized(train_boundary(rows, rng))
    MODEL_FILE.write_text(json.dumps(out, ensure_ascii=False) + "\n", encoding="utf-8")
    print(len(data), "sentences,", dropped, "dropped because an evaluation set has them;", collections.Counter(lab for _, lab, _ in data))
    print("size", MODEL_FILE.stat().st_size)


if __name__ == "__main__":
    main()
