# -*- coding: utf-8 -*-
"""Does every request of a long message get its own visible answer? The joined messages of v8, looked at one request at a time.

    python -m benchmarks.answers dev -v                   every fault: requests cut in two, answers that never reached the reply
    python -m benchmarks.answers val|test [--code DIR]    totals only

``benchmarks.unseen`` compares the *intents* of a joined message with the expected ones. That hides three faults: an answer that was
found and then dropped when the reply was put together, a request that was cut in the wrong place, and an answer given in the wrong
order. It also mixes two causes: a request that already fails when it is sent alone, and one that fails only in company. Here each
request is matched with the part of the message it came from:

- ``alone``      the same request, sent as its only message, is answered by the right algorithm
- ``whole``      the part has the words of this request and of no other
- ``answered``   right algorithm, an answer (not «I don't know») and its text is in the reply
- ``handled``    right algorithm, and either an answer or the honest word that this very thing could not be found. The simulated web knows
                 a dozen countries and six articles, so most questions of knowledge can only be handled here, never answered
- ``accounted``  answered, or the reply says about this very request that it could not be answered
- ``complete``   all requests answered, in order, and nothing else in the reply
- ``complete_or_honest``  all requests handled, in order, and nothing else in the reply
- ``possible``   all requests of the message are answered when sent alone: the most that better handling of long messages can reach
"""
import argparse
import json
import logging
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
STYLES = {"punctuated": ("؟ ", ". ", "! "), "lines": ("\n",), "commas": ("، ", "، بعدش ", "، راستی "), "mixed": ("؟ ", "\n", " و ", "، ", " بعد ")}


def messages(split):
    """(size, style, [(request, intent)], text): the draw of ``datasets/v8/build.py`` again, checked against the frozen file."""
    from benchmarks.datasets.v8 import build
    frozen = {r["id"]: r["text"] for r in map(json.loads, (HERE / "datasets" / "v8" / "native.jsonl").read_text(encoding="utf-8").splitlines())}
    rng, atoms = random.Random(f"{build.SEED}{split}"), defaultdict(list)
    for intent, text in build.requests(split):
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
            style = sorted(STYLES)[k % len(STYLES)]
            text = "".join(t + (rng.choice(STYLES[style]) if j < size - 1 else "") for j, (t, _) in enumerate(pick))
            if frozen[f"v8-{split}{size}-{k}"] != text:
                raise SystemExit("the requests do not match datasets/v8/native.jsonl")
            yield size, style, pick, text


def words(text):
    return set(re.findall(r"\w+", text.replace("\u200c", "")))


def asker():
    """ask(text) -> the whole result of the engine for one message in a fresh private chat."""
    import asyncio
    from benchmarks.harness import Sim

    def ask(text):
        async def one():
            async with Sim(batch_window=0.0, warmth=0.0, emoji=0.0) as sim:
                seen, original = [], sim.runtime.engine.ask

                def record(*args):
                    seen.append(original(*args))
                    return seen[-1]
                sim.runtime.engine.ask = record
                reply = await sim.ask("b0ANSWERS0000001", "u0ANSWERS0000001", text)
                return dict(seen[-1], reply=reply or "") if seen else {"segments": [], "shown": [], "reply": reply or "", "input": {}}
        return asyncio.run(one())
    return ask


def judge(pick, result):
    """[(part or None, whole, answered, accounted)] of every request, and the number of visible parts that belong to none."""
    parts, free = result["segments"], set(range(len(result["segments"])))
    shown, out, order = set(result["shown"]), [], []
    for text, intent in pick:
        w = words(text)
        near = max(free, key=lambda j: (len(w & words(parts[j]["text"])) / max(1, len(w | words(parts[j]["text"]))), -j), default=None)
        if near is None or not w & words(parts[near]["text"]):
            out.append((None, False, False, False, False))
            continue
        free.discard(near)
        s, got = parts[near], words(parts[near]["text"])
        right = s["intent"] in intent.split("/") and s["status"] == "ok" and near in shown
        twin = s.get("duplicate_of")                       # the very same question twice has one answer; two wishes for a joke are two
        alike = twin is not None and len(got & words(parts[twin]["text"])) / max(1, len(got | words(parts[twin]["text"]))) >= .6         # by its words: a bot may call too much a repetition
        right = right or alike and twin in shown and s["data"].get("key") != "joke" and s["intent"] in intent.split("/")
        named = " ".join(s["text"].strip(" ؟?!.،,").split()[:9]) in result["reply"] or near in shown
        handled = right or named and s["intent"] in intent.split("/")
        out.append((near, len(w & got) / len(w | got) >= .7, right, right or named, handled))
        order.append(near)
    return out, len(shown & free), order == sorted(order)


def evaluate(split, verbose=False):
    ask, alone, out, marks = asker(), {}, {}, {}
    for n, (size, style, pick, text) in enumerate(messages(split)):
        for t, intent in pick:
            if t not in alone:
                alone[t] = judge([(t, intent)], ask(t))[0][0][2]
        result = ask(text)
        each, extra, ordered = judge(pick, result)
        c = out.setdefault(str(size), Counter())
        ok = all(x[2] for x in each) and not extra and ordered
        fair = all(x[4] for x in each) and not extra and ordered
        c.update(messages=1, requests=size, alone=sum(alone[t] for t, _ in pick), whole=sum(x[1] for x in each), answered=sum(x[2] for x in each),
                 accounted=sum(x[3] for x in each), only_in_company=sum(alone[t] and not x[2] for (t, _), x in zip(pick, each)), extra=extra,
                 out_of_order=not ordered, complete=ok, complete_or_honest=fair, handled=sum(x[4] for x in each), possible=all(alone[t] for t, _ in pick))
        marks[f"answers_{split}-{size}-{n}"] = int(fair)
        if verbose:
            for (t, intent), (j, whole, answered, *_) in zip(pick, each):
                if not whole or alone[t] and not answered:
                    s = result["segments"][j] if j is not None else {}
                    print(json.dumps([size, style, "cut" if not whole else "hidden" if j not in result["shown"] else "other", t, intent, s.get("intent"), s.get("text"), s.get("data", {}).get("key")], ensure_ascii=False))
    share = lambda c, k, of: round(c[k] / c[of], 4)                                    # noqa: E731
    return {size: {"messages": c["messages"], **{k: share(c, k, "requests") for k in ("alone", "whole", "answered", "handled", "accounted", "only_in_company", "extra")},
                   **{k: share(c, k, "messages") for k in ("possible", "complete", "complete_or_honest", "out_of_order")}} for size, c in out.items()}, marks


def feelings(split):
    """Short informal messages that carry a feeling (v3). ``by_emotion`` counts the expected algorithm, as ``benchmarks.chat`` does; ``answered`` also counts a
    reply that small talk chose for that very feeling or event. The two differ when a feeling is understood by another part of the bot."""
    from benchmarks.datasets.v3 import build as v3
    from falithmv.appraisal import KINDS
    own, c = {*KINDS, "hassle", "blow", "bad_day", "alone", "worry", "again", "left_over", "wronged", "lost_out", "torn", "win", "at_last", "react_care", "feared", "longs", "scored_low", "scored_high"}, Counter()
    for r in v3.informal(split):
        if r["intents"] == ["emotion"] and not r["history"]:
            parts = asker()(r["text"])["segments"]
            named = any(s["intent"] == "emotion" for s in parts)
            c.update(n=1, by_emotion=named, answered=named or any(s["data"].get("key") in own or s["data"].get("topic") for s in parts))
    return {"n": c["n"], **{k: round(c[k] / c["n"], 4) for k in ("by_emotion", "answered")}} if c["n"] else {"n": 0}


def run():
    return {"messages": evaluate("test")[0], "feelings": feelings("blind")}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("split", choices=("dev", "val", "test"))
    p.add_argument("-v", action="store_true")
    p.add_argument("--code", type=Path, default=HERE.parent)
    p.add_argument("--json", type=Path)
    p.add_argument("--marks", type=Path)
    a = p.parse_args()
    logging.disable(logging.CRITICAL)
    sys.path[:0] = [str(a.code.resolve())]
    for name in [m for m in sys.modules if m.split(".")[0] in ("benchmarks", "falithmv", "rcb")]:
        del sys.modules[name]                              # the code under test comes from --code
    table, passed = evaluate(a.split, a.v and a.split == "dev")
    print(json.dumps(table, indent=1))
    for file, value in ((a.json, table), (a.marks, passed)):
        if file:
            file.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")
