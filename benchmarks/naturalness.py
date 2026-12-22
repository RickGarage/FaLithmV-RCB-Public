# -*- coding: utf-8 -*-
"""How the replies read in whole conversations - measured apart from intent accuracy.

These are countable proxies (fitting reaction, formal wording, repetition, empty answers). They find robotic
replies; they do not show that a reply sounds human. No person has rated the bot.
"""
import re
from collections import Counter
from pathlib import Path

from .conversation import FORMAL
from .harness import Sim
from .metrics import ratio

FILE = Path(__file__).resolve().parent / "datasets" / "conversations.txt"
U, P = "u0NATURAL0000001", "b0NATURAL0000001"
SEEDS = (7, 11, 23)                   # wording is random; one lucky seed proves nothing


def load():
    out = []
    for line in FILE.read_text(encoding="utf-8").splitlines():
        mark, _, body = line.partition(" ")
        if mark == "=":
            name, split = (x.strip() for x in body.split("|"))
            out.append({"name": name, "split": split, "turns": []})
        elif mark == ">":
            out[-1]["turns"].append({"say": body, "any": [], "none": []})
        elif mark in "+-" and mark:
            out[-1]["turns"][-1]["any" if mark == "+" else "none"] += body.split("|")
    return out


async def run():
    rows, failures = {}, []
    for seed in SEEDS:
        for talk in load():
            r = rows.setdefault(talk["split"], {"turns": 0, "fitting": 0, "formal": 0, "repeated": 0, "questions": 0, "replies": []})
            async with Sim(seed=seed) as sim:
                before = []
                for turn in talk["turns"]:
                    reply = await sim.ask(P, U, turn["say"])
                    ok = (not turn["any"] or any(w in reply for w in turn["any"])) and not any(w in reply for w in turn["none"])
                    r["turns"] += 1
                    r["fitting"] += ok
                    r["formal"] += bool(FORMAL.search(reply))
                    r["repeated"] += reply in before
                    r["questions"] += "؟" in reply
                    r["replies"].append(reply)
                    before.append(reply)
                    if not ok:
                        failures.append({"split": talk["split"], "conversation": talk["name"], "seed": seed, "message": turn["say"], "reply": reply})
    talks = Counter(t["split"] for t in load())
    table = {}
    for split, r in rows.items():
        words = [re.split(r"[\s،.!؟]", x)[0] for x in r["replies"]]
        table[split] = {"conversations": talks[split], "turns": r["turns"], "fitting_reaction_rate": ratio(r["fitting"], r["turns"]),
                        "formal_wording_rate": ratio(r["formal"], r["turns"]), "repeated_in_conversation_rate": ratio(r["repeated"], r["turns"]),
                        "asks_back_rate": ratio(r["questions"], r["turns"]), "distinct_reply_rate": ratio(len(set(r["replies"])), r["turns"]),
                        "most_common_opening_share": ratio(Counter(words).most_common(1)[0][1], r["turns"])}
    return {"seeds": list(SEEDS), "table": table, "failures": failures}
