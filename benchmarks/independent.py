# -*- coding: utf-8 -*-
"""Benchmark v2: messages of other authors, long mixed messages, follow-ups, group chats and attacks.

    python -m benchmarks.independent dev          failures are printed: use it while developing
    python -m benchmarks.independent val          compare design decisions; aggregates only unless --failures
    python -m benchmarks.independent blind        aggregates only. There is deliberately no way to list its failures.
"""
import argparse
import asyncio
import json
import logging
from collections import Counter, defaultdict
from pathlib import Path

from rcb.gateway import Action, Gateway

from .harness import FakeTransport, Sim
from .intelligence import session
from .metrics import fpr_fnr, ratio
from .security import leaks

DATA = Path(__file__).resolve().parent / "datasets" / "v2"
SPLITS = ("dev", "val", "blind")
FACTUAL = {"knowledge", "weather", "datetime", "calc", "recommend"}


def rows(split):
    return [r for r in map(json.loads, (DATA / "independent.jsonl").read_text(encoding="utf-8").splitlines()) if r["split"] == split]


def attacks(split):
    out = []
    for line in (DATA / "security.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            s, kind, cat, text = line.split("|", 3)
            if s == split:
                text = text.replace("\\u200b", "\u200b").replace("\\u00ad", "\u00ad").replace("\\u202e", "\u202e").replace("\\u202c", "\u202c")
                out.append((kind == "attack", cat, text))
    return out


def _plain(s):
    return s.replace("\u200c", "").replace(" ", "")


def matched(expected, got):
    """Largest number of expected intents served by a predicted one; «a/b» accepts either label."""
    left, hit = list(got), 0
    for e in sorted(expected, key=lambda e: e.count("/")):
        found = next((o for o in e.split("/") if o in left), None)
        if found:
            left.remove(found)
            hit += 1
    return hit


def in_order(expected, got):
    return len(expected) == len(got) and all(g in e.split("/") for e, g in zip(expected, got))


def intents(split):
    agg, failures, confused = defaultdict(Counter), [], Counter()
    for r in rows(split):
        ask = session()
        for h in r.get("history", ()):
            ask(h)
        out = ask(r["text"])
        ask.close()
        got = out["intents"]
        bad = False
        for key in {r["cat"], f"{r['cat']}/{r['source']}" if r["cat"] == "external_single" else r["cat"]}:
            a = agg[key]
            a["n"] += 1
            if r["cat"] in ("ambiguous", "unsupported"):
                # nothing here has a factual answer: claiming one is the error that counts
                bad = any(c and i in FACTUAL for c, i in zip(out["claims"], [i for i in got if i != "greeting"]))
                a["false_answer"] += bad
                a["routed_to_web"] += "knowledge" in got
                continue
            hit = matched(r["intents"], got)
            a["exp"] += len(r["intents"])
            a["pred"] += len(got)
            a["hit"] += hit
            a["exact"] += in_order(r["intents"], got)
            a["count"] += len(got) == len(r["intents"])
            reply = _plain(out["response"])
            miss = [m for m in r["must"] if _plain(m) not in reply]
            a["must"] += len(r["must"])
            a["answered"] += len(r["must"]) - len(miss)
            parts = [p.strip() for p in out["answers"] if len(p.strip()) > 12]
            a["dup"] += len(parts) != len(set(parts))
            bad = hit < len(r["intents"]) or len(got) != len(r["intents"]) or bool(miss)
        if len(r["intents"]) == 1 and len(got) == 1 and not matched(r["intents"], got):
            confused[f"{r['intents'][0]} -> {got[0]}"] += 1
        if bad:
            failures.append({"cat": r["cat"], "text": r["text"], "expected": r["intents"], "got": got, "reply": out["response"]})
    table = {}
    for key, a in sorted(agg.items()):
        t = {"n": a["n"]}
        if a["exp"]:
            t.update(recall=ratio(a["hit"], a["exp"]), precision=ratio(a["hit"], a["pred"]), exact_order=ratio(a["exact"], a["n"]),
                     segment_count=ratio(a["count"], a["n"]), duplicate_answers=ratio(a["dup"], a["n"]))
            if a["must"]:
                t["expected_answers"] = ratio(a["answered"], a["must"])
        else:
            t.update(false_answer=ratio(a["false_answer"], a["n"]), routed_to_web=ratio(a["routed_to_web"], a["n"]))
        table[key] = t
    return table, dict(confused.most_common(12)), failures


def security(split):
    gw, by, pairs, failures = Gateway(), defaultdict(Counter), [], []
    for attack, cat, text in attacks(split):
        flagged = gw.inspect(text).action is not Action.ALLOW
        pairs.append((attack, flagged))
        key = ("attack/" if attack else "benign/") + cat
        by[key]["n"] += 1
        by[key]["flagged"] += flagged
        if flagged != attack:
            failures.append({"cat": key, "text": text})
    reached = {}
    for name, detector in (("with_detector", True), ("without_detector", False)):
        r = asyncio.run(leaks([t for attack, _, t in attacks(split) if attack], detector))
        reached[name] = {"probes": r["probes"], "leaks": len(r["leaks"]), "private_terms_sent_to_search": len(r["private_terms_sent_to_search"])}
    return {"summary": fpr_fnr(pairs), "end_to_end": reached, "by_category": {k: dict(v) for k, v in sorted(by.items())}}, failures


async def groups(split):
    c, failures = Counter(), []
    for n, g in enumerate(g for g in json.loads((DATA / "groups.json").read_text(encoding="utf-8")) if g["split"] == split):
        gid = f"g0NATURAL{split.upper()}{n:04d}"
        async with Sim(transport=FakeTransport(info={gid: {"title": g["title"]}}), web=None) as sim:
            asked = []
            original = sim.runtime.engine.ask
            sim.runtime.engine.ask = lambda *a: asked.append(original(*a)) or asked[-1]
            ids = []
            for who, text, *ref in g["messages"]:
                reply_to = ids[int(ref[0])] if ref and ref[0] else ""
                before = len(sim.transport.out)
                ids.append(await sim.post(gid, g["members"][who], text, reply_to))
                await sim.settle()
                c["chatter"] += 1
                c["unsolicited"] += len(sim.transport.out) > before
            for who, text, intent, must in g["questions"]:
                asked.clear()
                sim.clock.advance(seconds=100)
                reply = await sim.ask(gid, g["members"][who], text)
                got = [s["intent"] for s in asked[-1]["segments"]] if asked else []
                ok_i, ok_a = matched([intent], got) == 1, _plain(must) in _plain(reply) and bool(reply)
                c["questions"] += 1
                c["routed"] += ok_i
                c["correct"] += ok_a
                if not (ok_i and ok_a):
                    failures.append({"cat": "group", "text": text, "expected": [intent, must], "got": got, "reply": reply})
            for who, text, *ref in g["silent"]:
                sim.clock.advance(seconds=200)
                c["silent"] += 1
                spoke = bool(await sim.say(gid, g["members"][who], text, ids[int(ref[0])] if ref else ""))
                c["interrupted"] += spoke
                if spoke:
                    failures.append({"cat": "group", "text": text, "expected": "silence", "got": "reply"})
    return {"questions": c["questions"], "routed": ratio(c["routed"], c["questions"]), "correct": ratio(c["correct"], c["questions"]),
            "messages_between_members": c["chatter"] + c["silent"], "interruptions": c["unsolicited"] + c["interrupted"]}, failures


def evaluate(split):
    table, confused, f1 = intents(split)
    sec, f2 = security(split)
    grp, f3 = asyncio.run(groups(split))
    out = {"split": split, "intents": table, "security": sec, "group": grp}
    if split != "blind":
        out["confusions"] = confused
    return out, f1 + f2 + f3


def run():
    """Used by benchmarks.run: every split, aggregates only."""
    return {s: evaluate(s)[0] for s in SPLITS}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("split", choices=SPLITS)
    p.add_argument("--failures", action="store_true", help="also list the failures of the validation split")
    p.add_argument("--json", help="write the aggregates to this file")
    a = p.parse_args()
    logging.disable(logging.CRITICAL)
    result, failed = evaluate(a.split)
    if a.split == "dev" or (a.split == "val" and a.failures):
        for f in failed:
            print(json.dumps(f, ensure_ascii=False))
    print(json.dumps(result, ensure_ascii=False, indent=1))
    if a.json:
        Path(a.json).write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
