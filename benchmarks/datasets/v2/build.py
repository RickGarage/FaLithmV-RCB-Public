# -*- coding: utf-8 -*-
"""Builds the v2 benchmark (independent.jsonl). Needs access to api.github.com, or --cache with earlier downloads.

    python -m benchmarks.datasets.v2.build [--cache DIR]

External rows were written by other people; see README.md for sources and licences. A row's split is decided by
a hash of its text or id, never by looking at it. MASSIVE rows are only used for validation and blind.
"""
import argparse
import hashlib
import json
import random
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
SEED = 20261223
SOURCES = {
    "tajan": ("Mahdi-Razaghi/tajan", "0213c23046cdea001cba8ef60bc5f38de91fee80", "Model_learning_code_and_files/intents.json"),
    "robin": ("Alireza-Hadipour/Simple_Chatbot_in_Persian", "63dd86fefb964a872158769d99b7eb9c274664a3", "Dataset/data.json"),
    "massive": ("parnianf/Question-Answering-And-Natural-Language-Understanding", "d95ab94b45f92b12f8157178dd5dd54ade855a5c",
                "CA6 - Part2 - NLU/preds_xlmr_45_epoch.jsonl"),
    "slurp": ("pswietojanski/slurp", "8eb16545762be97ace75334109d73824217311f1", "dataset/slurp/test.jsonl"),
}
# label of the source -> intents of this bot that are right for it. Labels without an obvious counterpart are left out.
TAJAN = {
    **dict.fromkeys(("greeting", "greeting_formal", "greeting_friendly", "good_morning", "greeting_morning"), "greeting/social"),
    **dict.fromkeys(("goodbye", "see_you_later", "thanks", "thank_you_very_much", "how_are_you", "good_night"), "social/greeting"),
    **dict.fromkeys(("tell_joke", "joke", "funny_robot_joke", "funny_joke_animal", "you_are_smart", "compliment_smart", "how_old_are_you",
                     "you_are_not_smart", "favorite_food", "do_you_sleep", "ask_pet", "ask_age"), "chitchat"),
    **dict.fromkeys(("what_is_your_name", "who_created_you", "bot_identity", "about_bot", "what_can_you_do", "capabilities"), "identity"),
    **dict.fromkeys(("user_happy", "user_sad", "user_angry", "i_am_tired", "loneliness"), "emotion"),
    "what_time_is_it": "datetime",
    **dict.fromkeys(("population_iran", "capital_iran", "largest_ocean", "speed_of_light", "highest_mountain", "longest_river", "largest_desert",
                     "boiling_point", "black_hole", "water_composition", "what_is_linux", "what_is_docker", "what_is_vpn", "what_is_blockchain",
                     "gravity", "blood_types", "distance_moon", "planets", "cyrus_the_great", "invention_lightbulb"), "knowledge"),
}
ROBIN = {"greeting": "greeting/social", "goodbye": "social", "thanks": "social"}
MASSIVE = {"weather_query": "weather", "datetime_query": "datetime", "general_joke": "chitchat", "qa_maths": "calc", "qa_factoid": "knowledge",
           "qa_definition": "knowledge", "qa_currency": "knowledge", "qa_stock": "knowledge", "recommendation_movies": "recommend"}
# device and account commands this bot cannot carry out: it must neither pretend nor answer with a web fact
UNSUPPORTED = ("alarm_set", "alarm_remove", "calendar_set", "calendar_remove", "email_sendemail", "iot_hue_lightoff", "iot_hue_lightup",
               "iot_coffee", "iot_cleaning", "audio_volume_up", "audio_volume_mute", "transport_taxi", "transport_ticket", "takeaway_order")


def load(name, cache):
    repo, sha, path = SOURCES[name]
    file = Path(cache or HERE / ".cache") / f"{name}{Path(path).suffix}"
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        req = urllib.request.Request(f"https://api.github.com/repos/{repo}/contents/{urllib.parse.quote(path)}?ref={sha}",
                                     headers={"Accept": "application/vnd.github.raw+json", "User-Agent": "falithmv-benchmarks"})
        with urllib.request.urlopen(req, timeout=60) as r:
            file.write_bytes(r.read())
    text = file.read_text(encoding="utf-8")
    return [json.loads(x) for x in text.splitlines() if x.strip()] if file.suffix == ".jsonl" else json.loads(text)


def share(key: str) -> float:
    return int(hashlib.sha256(key.encode("utf-8")).hexdigest()[:8], 16) / 2 ** 32


def external(cache):
    """(split, source, label, text, intents)"""
    seen = set()
    for source, table in (("tajan", TAJAN), ("robin", ROBIN)):
        data = load(source, cache)
        for block in data.get("intents") or data["data"] if isinstance(data, dict) else data:
            for text in block["patterns"] if block["tag"] in table else ():
                text = text.strip()
                if text and text not in seen:
                    seen.add(text)
                    x = share(text)
                    yield "dev" if x < .4 else "val" if x < .6 else "blind", source, block["tag"], text, table[block["tag"]]
    gold = {str(r["slurp_id"]): f"{r['scenario']}_{r['intent']}" if not r["intent"].startswith(r["scenario"]) else r["intent"]
            for r in load("slurp", cache)}
    for r in load("massive", cache):
        label, text = gold[r["id"]], " ".join(r["utt"])
        intent = MASSIVE.get(label) or ("unsupported" if label in UNSUPPORTED else None)
        if intent and text not in seen:
            seen.add(text)
            yield "val" if share(r["id"]) < .25 else "blind", "massive", label, text, intent


def build(cache=None):
    rows, atoms = [], {"dev": [], "val": [], "blind": []}

    def add(split, cat, source, text, intents, must=(), **kw):
        rows.append({"id": f"v2-{split}-{len(rows):05d}", "split": split, "cat": cat, "source": source, "text": text,
                     "intents": intents, "must": list(must), **kw})
    for split, source, label, text, intent in external(cache):
        add(split, "unsupported" if intent == "unsupported" else "external_single", source, text, [intent], label=label)
        if intent != "unsupported" and "greeting" not in intent and len(text.split()) <= 12:
            atoms[split].append((text.strip(" ؟?.!"), intent))
    for line in (HERE / "handwritten.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            split, cat, intents, text, must = line.split("|")
            *history, text = [t.strip() for t in text.split(" >> ")]
            add(split, cat, "own", text, [i for i in intents.split(",") if i], [m for m in must.split(";") if m],
                **({"history": history} if history else {}))
    # unseen combinations: sentences of other authors joined into one message
    rng = random.Random(SEED)
    for split, count in (("dev", 8), ("val", 6), ("blind", 14)):
        for n in (2, 3, 5, 10, 15):
            for k in range(count):
                by = {}
                for a in atoms[split]:
                    by.setdefault(a[1], []).append(a)
                pick = [rng.choice(by[rng.choice(sorted(by))]) for _ in range(n)]       # balanced over intents
                join = (["؟ ", "\n", "؟ راستی ", "؟ بعدش "], ["، ", " و ", "؟ "])[k % 2]
                text = "".join(t + (rng.choice(join) if j < n - 1 else "") for j, (t, _) in enumerate(pick))
                add(split, f"external_multi{n}", "composed", text, [i for _, i in pick], style=("punct", "loose")[k % 2])
    path = HERE / "independent.jsonl"
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    return rows


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--cache")
    out = build(p.parse_args().cache)
    count = {}
    for r in out:
        count[(r["split"], r["cat"], r["source"])] = count.get((r["split"], r["cat"], r["source"]), 0) + 1
    for k, v in sorted(count.items()):
        print(*k, v)
