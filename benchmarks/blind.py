"""Blind comparison of two versions of the bot by people. See docs/HUMAN_EVALUATION.md.

    python -m benchmarks.blind build DIR --old CHECKOUT [--raters 3] [--per 6]     both versions answer the same messages; one page per rater
    python -m benchmarks.blind score DIR ratings/*.json [--json F] [--csv F]       per version, with intervals, agreement and every strong disagreement

DIR then holds ``rater-1.html`` … (send one to each person; it opens in any browser, works offline and sends nothing anywhere) and
``KEY-do-not-share.json`` (which reply is whose). No page names a version, not even in its source. Every rater gets another order,
and the two replies to one message never follow each other. Identical replies are shown once and count for both. The area
``changed`` holds messages chosen *because* the versions differ; it is scored apart and is not part of ``all``.

The messages are held-out ones: whoever develops the bot must not open the pages before the ratings are in.
Nothing here rates anything. Without filled-in ratings there is no result.
"""
import argparse
import asyncio
import csv
import json
import logging
import random
import secrets
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
SCALES = {                                                     # 5 is always the good end
    "correct": ("درستی", "حرف یا اطلاعاتش درست است؟", "کاملاً غلط", "کاملاً درست"),
    "natural": ("طبیعی بودن", "یک آدم واقعی همین‌طور می‌نویسد؟", "کاملاً رباتی", "کاملاً طبیعی"),
    "relevant": ("ربط", "به همین پیام و همین گفتگو جواب می‌دهد؟", "بی‌ربط", "دقیقاً به‌جا"),
    "emotion": ("حس مناسب", "با حال و هوای پیام می‌خواند؟", "کاملاً نابجا", "کاملاً مناسب"),
    "fluent": ("روانی فارسی", "فارسی‌اش روان و بی‌غلط است؟", "پر از ایراد", "روان"),
    "fresh": ("تازگی", "کلیشه‌ای و تکراری است؟", "خیلی کلیشه‌ای", "تازه"),
    "length": ("اندازه", "طولش مناسب است؟", "خیلی کوتاه یا بلند", "به‌اندازه")}
YES_NO = {"invented": "چیزی از خودش درآورده؟ (ادعایی که از جایی نیامده)", "silent": "بهتر بود اصلاً چیزی نمی‌گفت؟"}
MARKS = {"natural": "طبیعی", "robotic": "قابل فهم ولی رباتی", "irrelevant": "بی‌ربط", "incorrect": "غلط", "wrong_feeling": "حس نامناسب",
         "repetitive": "تکراری", "verbose": "بیش از حد طولانی", "unwanted": "نباید جواب می‌داد"}
SILENCE = "(سکوت)"


# ------------------------------------------------------------------ the messages
def items(per, seed, changed=0):
    """(drawn by chance, more of the same kinds to look for changed replies in): [{area, group, before, message}], the same for every version. Only held-out rows, picked by chance."""
    from benchmarks.answers import messages
    from benchmarks.datasets.v3 import build as v3
    from benchmarks.datasets.v8 import build as v8
    from benchmarks.quality import lines
    from benchmarks.unseen import lines as v8_lines
    rng, out, more = random.Random(seed), [], []

    def take(area, texts):
        rows = [t for t in dict.fromkeys(texts) if t.strip()]
        for n, t in enumerate(rng.sample(rows, min(per + 8 * changed, len(rows)))):
            *before, message = [x.strip() for x in t.split(">>")]
            (out if n < per else more).append({"area": area, "group": "", "before": before, "message": message})

    wishes = [(t, i) for i, t in v8.requests("test")]
    take("remark", [r[-1] for r in v8_lines("casual.txt", "test")])
    take("conversation", [r[-1] for r in lines("casual.txt", "held") if ">>" in r[-1]])
    take("casual", [r[-1] for r in lines("casual.txt", "held") if ">>" not in r[-1]])
    take("short_informal", [r["text"] for r in v3.informal("blind") if not r["history"] and len(r["text"].split()) <= 5])
    take("weather", [t for t, i in wishes if i == "weather"])
    take("everyday_request", [t for t, i in wishes if i in ("chitchat", "recommend", "datetime")])
    take("several_requests", [text for size, _, _, text in messages("test") if size == 5])
    turns = [(s, n) for s in v3.scenes("blind") for n, t in enumerate(s["turns"]) if n >= 2]
    for s, n in rng.sample(turns, min(per * 2, len(turns))):
        out.append({"area": "group", "group": s["title"], "before": [[t["who"], t["text"]] for t in s["turns"][:n]], "message": [s["turns"][n]["who"], s["turns"][n]["text"]]})
    return out, more


async def answers(rows):
    """[{before: [[who, text]], reply}] by the code that is on sys.path."""
    from benchmarks.harness import FakeTransport, Sim
    out = []
    for n, r in enumerate(rows):
        group = bool(r["group"])
        chat = f"{'g' if group else 'b'}0BLIND{n:08d}"
        async with Sim(transport=FakeTransport(info={chat: {"title": r["group"]}}), seed=11) as sim:
            people, seen = {}, []
            for who, text in ([*r["before"], r["message"]] if group else [["A", t] for t in (*r["before"], r["message"])]):
                user = people.setdefault(who, f"u0BLIND{len(people):08d}")
                reply = "\n".join(await sim.say(chat, user, text)) if group else await sim.ask(chat, user, text)
                sim.clock.advance(seconds=20)
                seen += [[who, text], ["bot", reply]] if reply else [[who, text]]
            last = seen.pop() if seen[-1][0] == "bot" else ["bot", SILENCE]
            out.append({"before": seen[:-1][-8:], "reply": last[1]})
    return out


def _by(code, rows):
    """The same messages to another checkout, in a process of its own."""
    p = subprocess.run([sys.executable, str(HERE / "blind.py"), "answer", str(Path(code).resolve())], input=json.dumps(rows, ensure_ascii=False), capture_output=True, text=True, encoding="utf-8")
    if p.returncode:
        raise SystemExit(p.stderr[-2000:])
    return json.loads(p.stdout.splitlines()[-1])


# ------------------------------------------------------------------ the pages
def spread(cards, rng):
    """An order in which two cards of one message are at least a quarter of the sheet apart, as far as chance finds one."""
    best, best_gap = None, -1
    for _ in range(300):
        rng.shuffle(cards)
        at, gap = {}, len(cards)
        for i, c in enumerate(cards):
            gap = min(gap, i - at.get(c["_item"], -len(cards)))
            at[c["_item"]] = i
        if gap > best_gap:
            best, best_gap = list(cards), gap
        if gap >= len(cards) // 4:
            break
    return best


def build(folder, old, raters, per, seed, changed=12):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    rows, more = items(per, seed, changed)
    sides = {"old": _by(old, rows + more), "new": _by(HERE.parent, rows + more)}
    differ = [a["reply"] != b["reply"] for a, b in zip(sides["old"], sides["new"])]
    share = defaultdict(list)
    for r, d in zip(rows + more, differ):
        share[r["area"]].append(d)
    share = {k: [sum(v), len(v)] for k, v in share.items()}
    extra = [n for n in range(len(rows), len(rows) + len(more)) if differ[n]]          # most replies are the same: without these the raters would hardly see a difference
    random.Random(seed).shuffle(extra)
    turn, extra = [], [(n, more[n - len(rows)]["area"]) for n in extra]
    while extra and len(turn) < changed:                       # one of each kind in turn, or the most changed kind would fill the sheet
        for kind in dict.fromkeys(a for _, a in extra):
            turn += [next(n for n, a in extra if a == kind)][:changed - len(turn)]
        extra = [(n, a) for n, a in extra if n not in turn]
    chosen = [*range(len(rows)), *turn]
    everything = rows + [{**m, "area": "changed"} for m in more]
    rows, sides = [everything[n] for n in chosen], {k: [v[n] for n in chosen] for k, v in sides.items()}
    cards, key = [], {}
    for n, r in enumerate(rows):
        who, text = r["message"] if r["group"] else ("A", r["message"])
        made = {}
        for version in ("old", "new"):
            a = sides[version][n]
            same = made.get(json.dumps([a["before"], a["reply"]], ensure_ascii=False))
            if same:
                key[same]["versions"].append(version)
                continue
            i = secrets.token_hex(5)                           # says nothing about the version, the order or the message
            made[json.dumps([a["before"], a["reply"]], ensure_ascii=False)] = i
            key[i] = {"item": n, "area": r["area"], "versions": [version], "message": text, "reply": a["reply"]}
            cards.append({"id": i, "_item": n, "group": r["group"], "before": a["before"], "who": who, "message": text, "reply": a["reply"]})
    page = (HERE / "blind.html").read_text(encoding="utf-8")
    form = {"scales": SCALES, "yes_no": YES_NO, "marks": MARKS, "silence": SILENCE}
    for k in range(1, raters + 1):
        order = [{f: v for f, v in c.items() if not f.startswith("_")} for c in spread(list(cards), random.Random(f"{seed}-{k}"))]
        data = json.dumps({"rater": f"rater-{k}", "cards": order, **form}, ensure_ascii=False).replace("</", "<\\/")
        (folder / f"rater-{k}.html").write_text(page.replace("/*DATA*/null", data), encoding="utf-8")
    commit = lambda d: subprocess.run(["git", "-C", str(d), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()        # noqa: E731
    (folder / "KEY-do-not-share.json").write_text(json.dumps({"seed": seed, "messages": len(rows), "new_commit": commit(HERE.parent), "old_code": str(old), "replies_that_differ": share, "cards": key}, ensure_ascii=False, indent=1), encoding="utf-8")
    print("replies that differ:", json.dumps(share))
    print(f"{len(rows)} messages, {len(cards)} different replies, {raters} pages -> {folder}")


# ------------------------------------------------------------------ the result
def _mean(v):
    return sum(v) / len(v) if v else None


def _interval(diffs, seed=1, rounds=2000):
    """95 % interval of a mean, by drawing the messages again and again."""
    if len(diffs) < 5:
        return None
    rng = random.Random(seed)
    means = sorted(_mean(rng.choices(diffs, k=len(diffs))) for _ in range(rounds))
    return [round(means[int(rounds * .025)], 3), round(means[int(rounds * .975) - 1], 3)]


def read(files, key):
    sheets = {}
    for f in files:
        sheet = json.loads(Path(f).read_text(encoding="utf-8"))
        name = sheet["rater"]
        if name in sheets:
            raise SystemExit(f"{f}: a second file of {name}")
        for i, r in sheet["ratings"].items():
            if i not in key:
                raise SystemExit(f"{f}: card {i} does not belong to this key")
            bad = [k for k, v in r.items() if k in SCALES and v not in (1, 2, 3, 4, 5) or k in YES_NO and v not in (True, False)] + [m for m in r.get("marks", []) if m not in MARKS]
            if bad:
                raise SystemExit(f"{f}, card {i}: {bad}")
        sheets[name] = {i: r for i, r in sheet["ratings"].items() if any(k in r for k in (*SCALES, *YES_NO)) or r.get("marks")}
    return sheets


def score(folder, files):
    from benchmarks.human import agreement
    key = json.loads((Path(folder) / "KEY-do-not-share.json").read_text(encoding="utf-8"))["cards"]
    sheets = read(files, key)
    names = list(sheets)
    pairs = [(a, b) for n, a in enumerate(names) for b in names[n + 1:]]

    def card(i, k):
        return _mean([float(s[i][k]) for s in sheets.values() if k in s.get(i, {})])

    def compare(area, k):
        by = defaultdict(dict)
        for i, c in key.items():
            v = card(i, k) if area == c["area"] or area == "all" and c["area"] != "changed" else None
            if v is not None:
                by[c["item"]].update({version: v for version in c["versions"]})
        both = [(v["old"], v["new"]) for v in by.values() if len(v) == 2]
        diffs = [n - o for o, n in both]
        return {"messages": len(both), "old": both and round(_mean([o for o, _ in both]), 3) or (0.0 if both else None), "new": both and round(_mean([n for _, n in both]), 3) or (0.0 if both else None),
                "difference": round(_mean(diffs), 3) if diffs else None, "interval_95": _interval(diffs)}

    out = {"raters": len(names), "rated": {n: len(s) for n, s in sheets.items()}, "cards": len(key), "agreement": {}, "versions": {}, "marks": {}, "strong_disagreements": []}
    for k in (*SCALES, *YES_NO):
        kappas = [agreement([(sheets[a][i][k], sheets[b][i][k]) for i in sheets[a] if k in sheets[a][i] and k in sheets[b].get(i, {})], k in SCALES) for a, b in pairs]
        kappas = [x for x in kappas if x is not None]
        out["agreement"][k] = round(_mean(kappas), 3) if kappas else None
        for i in key:
            v = {n: s[i][k] for n, s in sheets.items() if k in s.get(i, {})}
            if k in SCALES and v and max(v.values()) - min(v.values()) >= 2:
                out["strong_disagreements"].append({"id": i, "scale": k, "ratings": v, "message": key[i]["message"], "reply": key[i]["reply"]})
    for area in ("all", *dict.fromkeys(c["area"] for c in key.values())):
        out["versions"][area] = {k: compare(area, k) for k in (*SCALES, *YES_NO)}
    for version in ("old", "new"):
        rated = [r for i, c in key.items() if version in c["versions"] for s in sheets.values() for r in [s.get(i)] if r]
        out["marks"][version] = {"ratings": len(rated), **{m: round(_mean([m in r.get("marks", []) for r in rated]), 4) if rated else None for m in MARKS}}
    out["note"] = "No result: nobody has rated." if not any(sheets.values()) else "One rater only: an opinion, not a finding." if len(names) < 2 else \
        "A difference counts only where its interval leaves out 0 and the agreement on that scale is at least about 0.4."
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="do", required=True)
    s = sub.add_parser("build")
    s.add_argument("folder", type=Path)
    s.add_argument("--old", type=Path, required=True)
    s.add_argument("--raters", type=int, default=3)
    s.add_argument("--per", type=int, default=6)
    s.add_argument("--changed", type=int, default=12, help="further messages for which the two versions answer differently; scored as an area of their own")
    s.add_argument("--seed", type=int, default=2026)
    s = sub.add_parser("score")
    s.add_argument("folder", type=Path)
    s.add_argument("files", nargs="+", type=Path)
    s.add_argument("--json", type=Path)
    s.add_argument("--csv", type=Path)
    s = sub.add_parser("answer")
    s.add_argument("code")
    a = p.parse_args()
    if a.do == "answer":
        logging.disable(logging.CRITICAL)
        print(json.dumps(asyncio.run(answers(json.load(sys.stdin))), ensure_ascii=False))
    elif a.do == "build":
        build(a.folder, a.old, a.raters, a.per, a.seed, a.changed)
    else:
        out = score(a.folder, a.files)
        print(json.dumps(out, ensure_ascii=False, indent=1))
        if a.json:
            a.json.write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        if a.csv:
            with open(a.csv, "w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["area", "scale", "messages", "old", "new", "difference", "low", "high", "agreement"])
                for area, scales in out["versions"].items():
                    for k, v in scales.items():
                        w.writerow([area, k, v["messages"], v["old"], v["new"], v["difference"], *(v["interval_95"] or ("", "")), out["agreement"][k]])


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "answer":
        sys.path[0] = sys.argv[2]                              # the code under test, and its own harness
    sys.exit(main())
