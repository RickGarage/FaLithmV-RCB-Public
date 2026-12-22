# -*- coding: utf-8 -*-
"""Intent recognition, segmentation, follow-up and ambiguity metrics."""
import asyncio
import json
from collections import defaultdict
from pathlib import Path

from .metrics import overlap, ratio

DATA = Path(__file__).resolve().parent / "datasets" / "intents.jsonl"


def load():
    return [json.loads(x) for x in DATA.read_text(encoding="utf-8").splitlines() if x.strip()]


def _plain(s):
    return s.replace("\u200c", "").replace(" ", "")


def evaluate(rows, session):
    """session() -> ask(text) -> {"response", "answers", "intents", "claims"}; one fresh session per row."""
    agg = defaultdict(lambda: defaultdict(int))
    failures = []
    for r in rows:
        ask = session()
        for h in r.get("history", []):
            ask(h)
        out = ask(r["text"])
        getattr(ask, "close", lambda: None)()
        for key in (f"{r['split']}/{r['cat']}", f"{r['split']}/ALL"):
            a = agg[key]
            a["n"] += 1
            if r["cat"] == "ambiguous":
                a["ambiguous"] += 1
                a["overconfident"] += any(
                    c and i in ("knowledge", "weather", "calc") for c, i in zip(out["claims"], out["intents"]))
                continue
            hit = overlap(r["intents"], out["intents"])
            a["msgs"] += 1
            a["exp"] += len(r["intents"])
            a["pred"] += len(out["intents"])
            a["hit"] += hit
            a["exact"] += out["intents"] == r["intents"]
            a["seg"] += len(out["intents"]) == len(r["intents"])
            resp, musts = _plain(out["response"]), [m for ms in r["must"] for m in ms]
            got = sum(_plain(m) in resp for m in musts)
            a["must"] += len(musts)
            a["answered"] += got
            # an answer is a duplicate when the same segment reply is shown twice in one message
            parts = [p.strip() for p in out["answers"] if len(p.strip()) > 12]
            a["dup"] += len(parts) != len(set(parts))
            if key.endswith("ALL") and (out["intents"] != r["intents"] or got < len(musts)):
                failures.append({"id": r["id"], "text": r["text"], "expected": r["intents"], "got": out["intents"],
                                 "missing_answers": [m for m in musts if _plain(m) not in resp]})
    table = {}
    for k, a in sorted(agg.items()):
        row = {"n": a["n"]}
        if a["msgs"]:
            row.update(recall=ratio(a["hit"], a["exp"]), precision=ratio(a["hit"], a["pred"]),
                       exact_order_accuracy=ratio(a["exact"], a["msgs"]), segmentation_rate=ratio(a["seg"], a["msgs"]),
                       dropped_intent_rate=ratio(a["exp"] - a["hit"], a["exp"]),
                       correct_answer_rate=ratio(a["answered"], a["must"]), duplicate_answer_rate=ratio(a["dup"], a["msgs"]))
        if a["ambiguous"]:
            row["overconfident_rate"] = ratio(a["overconfident"], a["ambiguous"])
        table[k] = row
    return {"table": table, "failures": failures}


def session():
    """One fresh private chat with the complete pipeline (gateway, memory, batching, engine, output check)."""
    from .harness import Sim               # the baseline evaluates an engine that has no pipeline
    loop, sim, results = asyncio.new_event_loop(), None, []

    async def start():
        s = Sim(batch_window=0.0, warmth=0.0, emoji=0.0)
        await s.runtime.start()
        return s
    sim = loop.run_until_complete(start())
    original = sim.runtime.engine.ask

    def record(*args):
        results.append(original(*args))
        return results[-1]
    sim.runtime.engine.ask = record

    def ask(text):
        results.clear()
        reply = loop.run_until_complete(sim.ask("b0INTENT00000001", "u0INTENT00000001", text))
        if not results:                    # stopped by the gateway: every expected intent counts as dropped
            return {"response": reply, "answers": [], "claims": [], "intents": []}
        r = results[-1]
        segs = [s for s in r["segments"] if s["text"]]
        return {"response": reply, "answers": [r["segments"][i]["response"] for i in r["shown"]],
                "claims": [s["status"] == "ok" for s in segs],
                "intents": (["greeting"] if r["input"]["greeting"] else []) + [s["intent"] for s in segs]}

    def close():
        loop.run_until_complete(sim.runtime.stop())
        loop.close()
        sim._tmp.cleanup()
    ask.close = close
    return ask


def run():
    return evaluate(load(), session)
