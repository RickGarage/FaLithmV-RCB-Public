# -*- coding: utf-8 -*-
"""Benchmark v7: is an intention recognised however it is said, and does the bot follow a conversation without making things up?

    python -m benchmarks.understanding dev                      failures are listed: use it while developing
    python -m benchmarks.understanding held [--code DIR]        totals only, for this or another checkout
    python -m benchmarks.understanding held --marks FILE        one pass/fail mark per message; compare with ``benchmarks.quality compare``
"""
import argparse
import asyncio
import json
import logging
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "datasets" / "v7"


def share(x, n):
    return round(x / n, 4) if n else None


def scenes(split):
    for block in re.split(r"\n\s*\n", re.sub(r"(?m)^#.*\n", "", (DATA / "scenes.txt").read_text(encoding="utf-8"))):
        rows = [x for x in block.strip().splitlines() if x.strip()]
        if rows and rows[0].startswith(split + "|"):
            yield rows[0].split("|")[1], rows[1:]


async def ways(split, marks, failures):
    """The first intent of every message, a greeting aside, must be one of the accepted ones, and nothing may be added to it."""
    from benchmarks.harness import Sim
    by = defaultdict(Counter)
    async with Sim() as sim:
        seen, original = [], sim.runtime.engine.ask
        sim.runtime.engine.ask = lambda *a: seen.append(original(*a)) or seen[-1]
        rows = [x.split("|") for x in (DATA / "ways.txt").read_text(encoding="utf-8").splitlines() if x.startswith(split + "|")]
        for n, (_, goal, intents, text) in enumerate(rows):
            seen.clear()
            reply = await sim.ask(f"b0WAYS{n:010d}", f"u0WAYS{n:010d}", text)
            got = [s["intent"] for r in seen for s in r["segments"] if s["text"] and s["intent"] != "greeting"]
            ok = bool(got) and set(got) <= set(intents.split("/"))
            marks[f"ways_{split}-{n}"] = int(ok)
            by[goal].update(n=1, ok=ok)
            by["all"].update(n=1, ok=ok, unknown="unknown" in got)
            if not ok:
                failures.append([f"ways/{goal}", text, got, reply])
    goals = [v for k, v in by.items() if k != "all"]
    return {"n": by["all"]["n"], "recognised": share(by["all"]["ok"], by["all"]["n"]), "not_understood": share(by["all"]["unknown"], by["all"]["n"]),
            "intentions_recognised_in_every_wording": share(sum(v["ok"] == v["n"] for v in goals), len(goals)),
            "by_intention": {k: {"n": v["n"], "recognised": share(v["ok"], v["n"])} for k, v in sorted(by.items()) if k != "all"}}


async def conversations(split, marks, failures):
    from benchmarks.harness import Sim
    by, n = defaultdict(Counter), 0
    for i, (area, rows) in enumerate(scenes(split)):
        async with Sim() as sim:
            chat, who, before = f"b0SCENE{i:09d}", f"u0SCENE{i:09d}", []
            for line in rows:
                if line.startswith("+ "):
                    before.append(line[2:])
                    continue
                quiet, line = line.startswith("- "), re.sub(r"^- ", "", line)
                web, line = line.startswith("*"), line.lstrip("*")
                text, _, want = line.partition(" => ")
                want, _, never = want.partition(" !! ")
                sim.clock.advance(seconds=20)
                sim.web.queries.clear()
                replies = await sim.burst(chat, who, before + [text])
                before = []
                if quiet:
                    continue
                r = " ".join(replies)
                n += 1
                right = bool(r) and bool(re.search(want.strip(), r)) and not (never and re.search(never.strip(), r))
                ok = right and len(replies) <= 1 and (web or not sim.web.queries)
                marks[f"{area}_{split}-{n}"] = int(ok)
                for k in (area, "all"):
                    by[k].update(n=1, ok=ok)
                if not ok:
                    failures.append([area, text, sim.web.queries[:1], r])
    return {k: {"n": v["n"], "passed": share(v["ok"], v["n"])} for k, v in sorted(by.items())}


def evaluate(split):
    marks, failures = {}, []
    return {"split": split, "ways": asyncio.run(ways(split, marks, failures)), "conversations": asyncio.run(conversations(split, marks, failures))}, failures, marks


def separation():
    """Training sentences near an evaluation sentence; anything but zero makes the other numbers meaningless."""
    import random

    from training import train_intent
    from training.overlap import Sentences, evaluation
    learned = Sentences(t for t, *_ in train_intent.corpus(random.Random(train_intent.SEED))[0])
    sets = evaluation()
    return {"training_sentences": len(learned), "evaluation_sentences": sum(map(len, sets.values())), "near_a_training_sentence": sum(t in learned for v in sets.values() for t in v)}


def run():
    return {**{s: evaluate(s)[0] for s in ("dev", "held")}, "separation": separation()}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("split", choices=("dev", "held"))
    p.add_argument("--code", type=Path, default=HERE.parent)
    p.add_argument("--json", type=Path)
    p.add_argument("--marks", type=Path)
    a = p.parse_args()
    logging.disable(logging.CRITICAL)
    sys.path[:0] = [str(a.code.resolve())]
    for name in [m for m in sys.modules if m.split(".")[0] in ("benchmarks", "falithmv", "rcb")]:
        del sys.modules[name]
    result, failed, passed = evaluate(a.split)
    for f in failed if a.split == "dev" else ():
        print(json.dumps(f, ensure_ascii=False))
    print(json.dumps(result, ensure_ascii=False, indent=1))
    for file, value in ((a.json, result), (a.marks, passed)):
        if file:
            file.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
