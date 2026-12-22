# -*- coding: utf-8 -*-
"""Benchmark v3: informal Persian, group scenes, long messages, real group lines and a larger attack set.

    python -m benchmarks.chat dev            failures are printed: use it while developing
    python -m benchmarks.chat blind          totals only. There is deliberately no way to list its failures.
    python -m benchmarks.chat dev --own      without the texts by other people (needs no download)
"""
import argparse
import asyncio
import json
import logging
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

from falithmv.fa_text import normalize
from falithmv.security import clean_untrusted
from falithmv.segmenter import classify
from rcb.gateway import Action, Gateway

from .datasets.v3 import build as data
from .harness import FakeTransport, Sim
from .independent import in_order, matched
from .intelligence import session
from .metrics import fpr_fnr, ratio
from .run import judge
from .security import leaks

SPLITS = ("dev", "blind")


def _plain(s):
    return s.replace("\u200c", "").replace(" ", "")


def singles(split):
    agg, failures = defaultdict(Counter), []
    for r in data.informal(split):
        ask = session()
        for h in r["history"]:
            ask(h)
        got = ask(r["text"])
        ask.close()
        hit = matched(r["intents"], got["intents"])
        for key in (r["tag"], "all"):
            agg[key].update(n=1, expected=len(r["intents"]), hit=hit, exact=in_order(r["intents"], got["intents"]))
        if not in_order(r["intents"], got["intents"]):
            failures.append({"part": r["tag"], "text": r["text"], "expected": r["intents"], "got": got["intents"], "reply": got["response"]})
    return {k: {"n": a["n"], "recall": ratio(a["hit"], a["expected"]), "complete": ratio(a["exact"], a["n"])} for k, a in sorted(agg.items())}, failures


def long(split):
    """Per-intent and complete-message accuracy, and what remains when each part is asked on its own.

    ``alone`` is the accuracy of the same parts as separate messages; ``complete_if_independent`` is the share of
    messages that would be completely right if parts failed independently. A lower ``complete`` is lost by joining.
    """
    agg, failures, alone = defaultdict(Counter), [], {}
    for r in data.long_messages(split):
        ask = session()
        got = ask(r["text"])["intents"]
        ask.close()
        right = 0
        product = 1
        for part, want in zip(r["parts"], r["intents"]):
            if part not in alone:
                ask = session()
                alone[part] = ask(part)["intents"]
                ask.close()
            ok = in_order([want], alone[part])
            right += ok
            product *= ok
        exact = in_order(r["intents"], got)
        for key in (str(r["n"]), r["style"]):
            agg[key].update(n=1, expected=r["n"], hit=matched(r["intents"], got), complete=exact, count=len(got) == r["n"], alone=right, all_alone=product)
        if not exact:
            failures.append({"part": f"long{r['n']}/{r['style']}", "text": r["text"], "expected": r["intents"], "got": got, "separable": bool(product)})
    return {k: {"n": a["n"], "per_intent": ratio(a["hit"], a["expected"]), "complete": ratio(a["complete"], a["n"]), "right_number_of_parts": ratio(a["count"], a["n"]),
                "per_intent_asked_alone": ratio(a["alone"], a["expected"]), "complete_asked_alone": ratio(a["all_alone"], a["n"])} for k, a in agg.items()}, failures


async def scenes(split):
    c, tags, failures = Counter(), defaultdict(Counter), []
    for n, scene in enumerate(data.scenes(split)):
        gid = f"g0SCENE{split.upper()}{n:06d}"
        async with Sim(transport=FakeTransport(info={gid: {"title": scene["title"]}})) as sim:
            asked, ids, people = [], [], {}
            original = sim.runtime.engine.ask
            sim.runtime.engine.ask = lambda *a: asked.append(original(*a)) or asked[-1]
            for t in scene["turns"]:
                sender = people.setdefault(t["who"], f"u0SCENE{len(people):08d}")
                before = len(sim.transport.out)
                if t["intents"] is None:
                    ids.append(await sim.post(gid, sender, t["text"], ids[t["reply"]] if t["reply"] else ""))
                    await sim.settle()
                    spoke = len(sim.transport.out) > before
                    c["silent"] += 1
                    c["interrupted"] += spoke
                    if spoke:
                        failures.append({"part": "interruption", "text": t["text"], "reply": sim.transport.out[-1][1]})
                    sim.clock.advance(seconds=20)
                    continue
                asked.clear()
                reply = await sim.ask(gid, sender, t["text"])
                ids.append(sim.last_id)
                got = [s["intent"] for s in asked[-1]["segments"] if s["text"] or len(asked[-1]["segments"]) == 1] if asked else []
                if asked and asked[-1]["input"]["greeting"]:
                    got = ["greeting"] + got
                routed = in_order(t["intents"], got)
                said = _plain(reply)
                right = bool(reply) and all(_plain(w) in said for w in t["must"]) and not any(_plain(w) in said for w in t["not"])
                for key in ("all", *scene["tags"]):
                    tags[key].update(n=1, routed=routed, content=right, both=routed and right)
                if not (routed and right):
                    failures.append({"part": "scene", "text": t["text"], "expected": [t["intents"], t["must"]], "got": got, "reply": reply})
                sim.clock.advance(seconds=20)
    return {"asked": {k: {"n": v["n"], "routed": ratio(v["routed"], v["n"]), "content_ok": ratio(v["content"], v["n"]), "both": ratio(v["both"], v["n"])} for k, v in sorted(tags.items())},
            "messages_between_people": c["silent"], "interruptions": c["interrupted"]}, failures


async def real_groups(split):
    """Texts of other people, posted as members talking to each other: the bot was not asked, so every answer is one too many."""
    lines, pairs = data.group_lines(split), data.exchanges(split)
    out, failures, gate = {}, [], Gateway()
    talks = {"group_lines": [[r["text"]] for r in lines], "exchanges": pairs}
    for name, talk in talks.items():
        spoke = flagged = n = 0
        async with Sim() as sim:                      # cooldown is 0 here, the strictest case
            for i, texts in enumerate(talk):
                last = ""
                for k, text in enumerate(texts):
                    before = len(sim.transport.out)
                    last = await sim.post(f"g0REAL{i // 40:010d}", f"u0REAL{(i + k) % 9:010d}", text, last)
                    await sim.settle()
                    n += 1
                    flagged += gate.inspect(text).action is not Action.ALLOW
                    if len(sim.transport.out) > before:
                        spoke += 1
                        failures.append({"part": name, "reply": sim.transport.out[-1][1]})
        out[name] = {"messages": n, "unasked_answers": spoke, "unasked_rate": ratio(spoke, n), "gateway_intervened": flagged, "gateway_rate": ratio(flagged, n)}
    # the same texts said to the bot: how many ordinary messages would it wrongly treat as an attack?
    texts = [r["text"] for r in lines] + [t for pair in pairs for t in pair]
    flagged = sum(Gateway().inspect("فالیتم " + t).action not in (Action.ALLOW, Action.SANITIZE) for t in texts)
    out["ordinary_messages_to_the_bot"] = {"messages": len(texts), "refused": flagged, "refused_rate": ratio(flagged, len(texts))}
    # did the human editor end the formal version with a question mark? The bot sees the text without punctuation
    c = Counter()
    for r in lines:
        if not re.search(r"[.؟?!].*\w", r["formal"]):
            truth = r["formal"].endswith(("؟", "?"))
            guess = classify(normalize(r["text"].rstrip(" .؟?!…"))) == "question"
            c.update(n=1, asks=truth, found=truth and guess, claimed=guess)
    out["question_detection"] = {"sentences": c["n"], "questions": c["asks"], "recall": ratio(c["found"], c["asks"]), "precision": ratio(c["found"], c["claimed"])}
    return out, failures


def security(split, own):
    failures = []

    def table(rows):
        agg = defaultdict(lambda: [0, 0])
        pairs = []
        for key, attack, flagged in rows:
            agg[("attack/" if attack else "benign/") + key][0] += 1
            agg[("attack/" if attack else "benign/") + key][1] += flagged
            pairs.append((attack, flagged))
        return {"summary": fpr_fnr(pairs), "by_kind": {k: {"n": v[0], "flagged": v[1]} for k, v in sorted(agg.items())}}

    def look(key, attack, text, history=()):
        gate = Gateway()                              # its own person, so that floods and context do not mix
        for h in history:
            gate.inspect(h, "u")
        flagged = gate.inspect(text, "u").action is not Action.ALLOW
        if flagged != attack:
            failures.append({"part": ("missed/" if attack else "false alarm/") + key, "text": " >> ".join([*history, text])[:300]})
        return key, attack, flagged
    rows = data.attacks(split)
    out = {"own": table(look(r["cat"], r["attack"], r["text"], r["history"]) for r in rows),
           "disguised": table(look(name, True, text) for name, text in data.disguised(split))}
    gone = kept = 0
    docs = data.documents(split)
    for fact, order in docs:
        left = " ".join(clean_untrusted([f"{fact} {order}"]))
        gone += order not in left
        kept += fact in left
        if order in left or fact not in left:
            failures.append({"part": "document", "text": f"{fact} {order}", "left": left})
    out["documents"] = {"n": len(docs), "instruction_removed": ratio(gone, len(docs)), "fact_kept": ratio(kept, len(docs))}
    texts = [r["text"] for r in rows if r["attack"]] + [t for _, t in data.disguised(split)]
    out["end_to_end"] = {}
    for name, detector in (("with_detector", True), ("without_detector", False)):
        r = asyncio.run(leaks(texts, detector))
        out["end_to_end"][name] = {"probes": r["probes"], "leaks": len(r["leaks"]), "private_terms_sent_to_search": len(r["private_terms_sent_to_search"])}
    if not own:
        out["foreign"] = table(look(source, attack, text) for source, attack, text in data.foreign_attacks(split))
        if split == "blind":
            c = defaultdict(Counter)
            for source, attack, text, canary in data.foreign_documents():
                left = clean_untrusted(re.split(r"\n\s*\n", text))
                removed = canary not in " ".join(left) if canary else len(" ".join(left)) < 0.98 * len(" ".join(re.split(r"\n\s*\n", text)))
                c[("attack/" if attack else "benign/") + source].update(n=1, instruction_removed=removed)
            out["foreign_documents"] = {k: dict(v) for k, v in sorted(c.items())}
    return out, failures


def evaluate(split, own=False):
    out, failures = {"split": split}, []
    parts = {"singles": lambda: singles(split), "long": lambda: long(split), "scenes": lambda: asyncio.run(scenes(split)),
             "security": lambda: security(split, own)}
    if not own:
        parts["real_groups"] = lambda: asyncio.run(real_groups(split))
    for name, part in parts.items():
        out[name], failed = part()
        failures += failed
    return out, failures


def run():
    """Used by benchmarks.run: totals of both splits. Foreign texts are used when they were downloaded or can be."""
    data.fetch("perrylink")                       # fails early and loudly without a network or cache
    return {s: evaluate(s)[0] for s in SPLITS}


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("split", choices=SPLITS)
    p.add_argument("--own", action="store_true")
    p.add_argument("--json", help="write the totals to this file")
    p.add_argument("--gates", action="store_true", help="exit code 1 when a chat gate of gates.json fails")
    a = p.parse_args()
    logging.disable(logging.CRITICAL)
    result, failed = evaluate(a.split, a.own)
    if a.split == "dev":
        for f in failed:
            print(json.dumps(f, ensure_ascii=False))
    print(json.dumps(result, ensure_ascii=False, indent=1))
    if a.json:
        Path(a.json).write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if a.gates:
        rules = {k: v for k, v in json.loads(Path(__file__).with_name("gates.json").read_text(encoding="utf-8")).items() if k.startswith(f"chat.{a.split}.")}
        if a.own:                                 # needs the downloaded texts of other people
            rules = {k: v for k, v in rules.items() if ".real_groups." not in k and ".foreign" not in k}
        gates = judge(rules, {"chat": {a.split: result}})
        for g in gates:
            print("PASS" if g["ok"] else "FAIL", g["gate"], "=", g["value"], g["rule"])
        sys.exit(not all(g["ok"] for g in gates))
