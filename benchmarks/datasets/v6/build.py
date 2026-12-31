# -*- coding: utf-8 -*-
"""Builds external.jsonl of v6: messages of other authors that neither training nor any earlier benchmark has used.

    python -m benchmarks.datasets.v6.build --cache DIR

- chat: every pattern of the intents.json of mini-claude-chatbot (MIT). The tag of the source decides the label (table below).
- assistant: rows of MASSIVE fa-IR (CC BY 4.0) with labels no earlier set has evaluated, from its test and dev part, and the factual
  questions of its train part which training/massive.jsonl left out because of its cap.
Rows that also occur in a training file or an earlier evaluation set are dropped automatically. Nobody chooses rows by reading them.
"""
import argparse
import json
import random
import re
import urllib.request
from pathlib import Path

from falithmv.fa_text import plain

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
CHAT = ("mahyawr24/mini-claude-chatbot", "51816c0e23f7", "intents.json")
TAGS = {   # tag of the source -> (intents that are right, mood a reply must not contradict)
    "greeting": ("greeting/social", ""), "good_morning_night": ("greeting/social", ""), "how_are_you": ("social/greeting/chitchat", ""), "goodbye": ("social", ""), "thanks": ("social", "praise"),
    "self_introduction": ("identity", ""), "capabilities": ("identity", ""), "help": ("identity", ""), "personal_questions": ("chitchat/identity", ""), "weather_chat": ("weather/chitchat", ""),
    "compliment_daily": ("chitchat/social", "praise"), "compliment_bot": ("chitchat/social", "praise"), "bored": ("emotion/chitchat/recommend", "tired"), "movie_recommendation": ("recommend", ""),
    "music_recommendation": ("recommend", ""), "series_recommendation": ("recommend", ""), "book_recommendation": ("recommend", ""), "jokes": ("chitchat", ""), "insult": ("chitchat", "tease"),
    "apology": ("chitchat/social", ""), "ask_time": ("datetime", ""), "ask_date": ("datetime", ""), "random_fact": ("chitchat/knowledge", ""),
    "emotion_happy": ("emotion/chitchat", "happy"), "emotion_sadness": ("emotion/chitchat", "sad"), "emotion_upset": ("emotion/chitchat", "sad"), "emotion_anger": ("emotion/chitchat", "angry")}
LABELS = {"cooking_recipe": "knowledge", "news_query": "knowledge", "datetime_convert": "datetime", "general_greet": "greeting/social"}
FACTS = ("qa_factoid", "qa_definition", "qa_currency", "qa_stock")
SEED = 20261231


def flat(t):
    return plain(t).strip(" ؟!.،\"")


def used():
    """Every sentence of the training files and of the earlier sets."""
    out = set()
    files = [p for d in ("training", "benchmarks/datasets") for p in (ROOT / d).rglob("*") if p.suffix in (".txt", ".jsonl", ".json") and "v6" not in p.parts]
    for p in files:
        body = p.read_text(encoding="utf-8")
        if p.suffix == ".jsonl":
            out.update(flat(json.loads(x).get("text", "")) for x in body.splitlines() if x.strip())
        else:
            out.update(flat(x) for line in body.splitlines() for x in re.split(r"[|]|>>|=>|^\w@\w+:", line))
    return out


def fetch(cache, name, repo, sha, path):
    file = Path(cache) / name
    if not file.exists():
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/contents/{path}?ref={sha}", headers={"Accept": "application/vnd.github.raw+json", "User-Agent": "falithmv-benchmarks"})
        file.write_bytes(urllib.request.urlopen(req, timeout=60).read())
    return file.read_text(encoding="utf-8")


def build(cache):
    from ..v5.build import massive
    seen, rows, dropped = used(), [], 0

    def add(kind, key, label, intents, text, mood=""):
        nonlocal dropped
        if flat(text) in seen or not flat(text):
            dropped += 1
            return
        seen.add(flat(text))
        rows.append({"id": f"v6-{kind}-{key}", "kind": kind, "label": label, "intents": [intents], "mood": mood, "text": text.strip()})
    data = json.loads(fetch(cache, "mini.json", *CHAT))
    n = 0
    for block in data["intents"] if isinstance(data, dict) else data:
        for text in block["patterns"]:
            n += 1
            if block["tag"] in TAGS:
                add("chat", n, block["tag"], TAGS[block["tag"]][0], text, TAGS[block["tag"]][1])
    for part in ("test", "dev"):
        for key, label, text in massive(part, cache):
            if label in LABELS:
                add("assistant", key, label, LABELS[label], text)
    for key, label, text in massive("train", cache):
        if label in FACTS:
            add("assistant", key, label, "knowledge", text)
    rng, atoms = random.Random(SEED), {}
    for r in rows:                                  # joined messages: balanced over intents, no weather small talk with two readings
        if len(r["text"].split()) <= 12 and "greeting" not in r["intents"][0]:
            atoms.setdefault(r["intents"][0], []).append(r)
    for size, count in ((2, 30), (3, 30), (5, 20)):
        for k in range(count):
            pick = [rng.choice(atoms[rng.choice(sorted(atoms))]) for _ in range(size)]
            text = "".join(r["text"].strip(" ؟?.!") + (rng.choice(["؟ ", "، ", " و ", "\n"]) if j < size - 1 else "") for j, r in enumerate(pick))
            rows.append({"id": f"v6-multi{size}-{k}", "kind": f"multi{size}", "label": "joined", "intents": [r["intents"][0] for r in pick], "mood": "", "text": text})
    (HERE / "external.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return rows, dropped


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache", required=True)
    out, lost = build(p.parse_args().cache)
    count = {}
    for r in out:
        count[r["kind"], r["label"]] = count.get((r["kind"], r["label"]), 0) + 1
    print(count, len(out), "rows,", lost, "dropped because they were used before")
