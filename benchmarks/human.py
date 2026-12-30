"""Rating sheets for people, and what several raters agree on. See docs/HUMAN_EVALUATION.md.

    python -m benchmarks.human sheet conversations.csv            replies of the current code to the dev scenes
    python -m benchmarks.human sheet all.csv --with other.csv     mixes in a sheet made by another version, unlabelled
    python -m benchmarks.human sheet all.csv --unseen             adds the replies to the held casual remarks of v5
    python -m benchmarks.human score rater1.csv rater2.csv        averages, agreement and every strong disagreement

The bot never rates itself: without filled-in sheets there is no score.
"""
import argparse
import asyncio
import csv
import hashlib
import json
import random
import sys
from pathlib import Path

from .datasets.v3 import build as data
from .harness import FakeTransport, Sim

SCALES = {"natural": "1 = no Iranian would write this ... 5 = a friend could have written it",
          "fits": "1 = ignores what was said ... 5 = exactly answers the message in its context",
          "tone": "1 = wrong mood (jokes about sorrow, cold about joy) ... 5 = right mood",
          "length": "1 = far too short or long ... 5 = right"}
YES_NO = {"should_speak": "y / n: should a polite member have said anything here at all?"}
CONTEXT = 6


async def replies(split="dev"):
    rows = []
    for n, scene in enumerate(data.scenes(split)):
        gid = f"g0HUMAN{n:08d}"
        async with Sim(transport=FakeTransport(info={gid: {"title": scene["title"]}}), seed=11) as sim:
            people, seen = {}, []
            for t in scene["turns"]:
                answer = " / ".join(await sim.say(gid, people.setdefault(t["who"], f"u0HUMAN{len(people):08d}"), t["text"]))
                sim.clock.advance(seconds=20)
                if answer or t["intents"]:
                    rows.append({"group": scene["title"], "before": "\n".join(seen[-CONTEXT:]), "message": f"{t['who']}: {t['text']}", "reply": answer or "(silence)"})
                seen += [f"{t['who']}: {t['text']}"] + ([f"bot: {answer}"] if answer else [])
    return rows


async def remarks():
    """Replies to the held casual remarks. Developers must not read this part of a sheet before it has been rated."""
    from .quality import lines
    rows = []
    async with Sim(seed=11) as sim:
        for n, (_, _, text) in enumerate(lines("casual.txt", "held")):
            *before, text = [t.strip() for t in text.split(">>")]
            chat, who, seen = f"b0HUMAN{n:08d}", f"u0RATED{n:08d}", []
            for t in before:
                seen += [f"A: {t}", f"bot: {await sim.ask(chat, who, t)}"]
                sim.clock.advance(seconds=15)
            rows.append({"group": "(private chat)", "before": "\n".join(seen), "message": f"A: {text}", "reply": await sim.ask(chat, who, text) or "(silence)"})
    return rows


def sheet(path, other=None, unseen=False):
    rows = asyncio.run(replies()) + (asyncio.run(remarks()) if unseen else [])
    if other:                                                  # the raters must not know which version wrote what
        rows += [{k: r[k] for k in ("group", "before", "message", "reply")} for r in csv.DictReader(open(other, encoding="utf-8-sig"))]
        rows = list({(r["before"], r["message"], r["reply"]): r for r in rows}.values())
    for r in rows:
        r["id"] = hashlib.sha256("\0".join((r["before"], r["message"], r["reply"])).encode()).hexdigest()[:10]
    random.Random(5).shuffle(rows)
    fields = ["id", "group", "before", "message", "reply", *YES_NO, *SCALES, "comment"]
    with open(path, "w", encoding="utf-8-sig", newline="") as f:         # the mark makes Excel read Persian correctly
        w = csv.DictWriter(f, fields, restval="")
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} replies -> {path}")


def agreement(pairs, ordinal):
    """Cohen's kappa of two raters, quadratically weighted for the 1-5 scales. None when it is undefined."""
    if not pairs:
        return None
    a, b = [p[0] for p in pairs], [p[1] for p in pairs]
    cost = (lambda x, y: (x - y) ** 2) if ordinal else (lambda x, y: x != y)
    seen = sum(cost(x, y) for x, y in pairs) / len(pairs)
    chance = sum(cost(x, y) for x in a for y in b) / len(pairs) ** 2
    return round(1 - seen / chance, 3) if chance else None


def score(files):
    sheets = {}
    for f in files:
        rated = {}
        for r in csv.DictReader(open(f, encoding="utf-8-sig")):
            marks = {}
            for k in (*YES_NO, *SCALES):
                v = (r.get(k) or "").strip().translate(str.maketrans("۱۲۳۴۵", "12345")).lower()
                if not v:
                    continue
                if v not in (("y", "n") if k in YES_NO else tuple("12345")):
                    raise SystemExit(f"{f}, row {r['id']}: {k} = {v!r}")
                marks[k] = v if k in YES_NO else int(v)
            if marks:
                rated[r["id"]] = marks, f"{r['message']} -> {r['reply']}"
        sheets[Path(f).name] = rated
    out = {"raters": len(files), "rated": {f: len(r) for f, r in sheets.items()}, "scales": {}, "strong_disagreements": []}
    names = list(sheets)
    for k in (*YES_NO, *SCALES):
        values = [m[k] for r in sheets.values() for m, _ in r.values() if k in m]
        both = [(sheets[a][i][0].get(k), sheets[b][i][0].get(k), i) for n, a in enumerate(names) for b in names[n + 1:] for i in sheets[a] if i in sheets[b]]
        both = [x for x in both if x[0] is not None and x[1] is not None]
        kappas = [agreement([(x[0], x[1]) for x in both], k in SCALES)] if len(names) == 2 else [
            agreement([(sheets[a][i][0][k], sheets[b][i][0][k]) for i in sheets[a] if i in sheets[b] and k in sheets[a][i][0] and k in sheets[b][i][0]], k in SCALES)
            for n, a in enumerate(names) for b in names[n + 1:]]
        kappas = [x for x in kappas if x is not None]
        mean = sum(v == "y" for v in values) / len(values) if k in YES_NO and values else sum(values) / len(values) if values else None
        out["scales"][k] = {"ratings": len(values), "mean": None if mean is None else round(mean, 3), "kappa": round(sum(kappas) / len(kappas), 3) if kappas else None}
        first = next(iter(sheets.values()))
        out["strong_disagreements"] += [{"id": i, "scale": k, "ratings": [x, y], "text": first.get(i, ("", ""))[1]} for x, y, i in both if (abs(x - y) >= 2 if k in SCALES else x != y)]
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="do", required=True)
    s = sub.add_parser("sheet")
    s.add_argument("file")
    s.add_argument("--with", dest="other")
    s.add_argument("--unseen", action="store_true")
    s = sub.add_parser("score")
    s.add_argument("files", nargs="+")
    a = p.parse_args()
    if a.do == "sheet":
        sheet(a.file, a.other, a.unseen)
    else:
        print(json.dumps(score(a.files), ensure_ascii=False, indent=1))


if __name__ == "__main__":
    sys.exit(main())
