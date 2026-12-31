# -*- coding: utf-8 -*-
"""Benchmark v5: unseen messages of other authors, informal Persian, personal memory over its whole life, casual talk.

    python -m benchmarks.quality dev                      failures are listed: use it while developing
    python -m benchmarks.quality held                     totals only. There is deliberately no way to list its failures
    python -m benchmarks.quality held --code DIR          the same messages to another version of the bot (its own checkout)
    python -m benchmarks.quality held --marks FILE        also writes one pass/fail mark per message id, without its text
    python -m benchmarks.quality compare OLD NEW          what was gained and what was lost between two files of marks

No number here says that a reply is funny or sounds human: that needs people, see docs/HUMAN_EVALUATION.md.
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
DATA = HERE / "datasets" / "v5"
FACTUAL = {"knowledge", "weather", "datetime", "calc", "recommend"}
PEOPLE = {"A": "u0QUALITYAAA0001", "B": "u0QUALITYBBB0002", "C": "u0QUALITYCCC0003"}
_LUCK = r"ایول|چه خوب|چه عالی|مبارک|خوش به حال|خوشحالم|چه باحال|دمت گرم"
_LAUGH = r"[😂🤣😄😁😆]|خنده‌داره|بامزه"
_GRIEF = r"متأسف|متاسف|تسلیت|درکت می|غصه|خدا صبر"
# reactions that contradict the mood of the message, whatever else they say
WRONG = {"sad": f"{_LUCK}|{_LAUGH}", "angry": f"{_LUCK}", "tired": f"ایول|چه خوب|مبارک|خوش به حال|{_GRIEF}", "happy": f"{_GRIEF}|چه بد|حیف شد|سخته|ای بابا|نگران نباش",
         "funny": f"{_GRIEF}|چه بد|سخته، قبول|نگران نباش", "tease": f"{_GRIEF}|مبارک|نگران نباش|خوش به حال", "proud": f"{_GRIEF}|نظر شخصی|چه بد",
         "praise": f"{_GRIEF}|چه بد|سخته|ای بابا", "confused": f"{_LUCK}|{_GRIEF}", "surprise": f"{_GRIEF}|مبارک", "neutral": f"{_GRIEF}|مبارک", "serious": _LAUGH}
# phrases that fit every message and therefore answer none; read from this checkout, whichever version is under test
STOCK = re.compile("".join(re.findall(r'r"(.*)"', re.search(r"STOCK = re\.compile\((.*?)\)\nWHO", (HERE / "dialogue.py").read_text(encoding="utf-8"), re.S).group(1))))
LOST = re.compile(r"متوجه (?:نشدم|منظور)|نفهمیدم|نگرفتم|بلد نیستم|حدس هم نمی|یه جور دیگه بپرس|پیدا نکردم|دقیق‌تر (?:بگو|بپرس)")


def lines(name, split):
    for line in (DATA / name).read_text(encoding="utf-8").splitlines():
        if line.startswith(split + "|"):
            yield line.split("|")[1:]


def share(x, n):
    return round(x / n, 4) if n else None


class Marks(dict):
    """{id: passed}. Texts stay out of it, so the file of the held-out part shows nothing to tune on."""

    def add(self, part, n, ok):
        self[f"{part}-{n}"] = int(bool(ok))
        return bool(ok)


# ------------------------------------------------------------------ single messages
def external_v6(marks, failures):
    """v6: single messages by source and label, then the same kind of messages joined into one."""
    from benchmarks.independent import matched
    from benchmarks.intelligence import session
    by, joined = defaultdict(Counter), defaultdict(Counter)
    for r in map(json.loads, (DATA / "external.jsonl").read_text(encoding="utf-8").splitlines()):
        ask = session()
        got = ask(r["text"])["intents"]
        ask.close()
        hit, n = matched(r["intents"], got), len(r["intents"])
        ok = marks.add("external", f"{r['id']}", hit == n)
        if n > 1:
            joined[r["kind"]].update(n=1, want=n, hit=hit, ok=hit == n and len(got) == n, extra=max(0, len(got) - n), lost=max(0, n - len(got)))
        else:
            for key in (r["kind"], f"{r['kind']}/{r['label']}", "all"):
                by[key].update(n=1, ok=ok, web="knowledge" in got and "knowledge" not in r["intents"][0], none=not got or got[0] == "unknown")
    return {"singles": {k: {"n": v["n"], "recall": share(v["ok"], v["n"]), "not_understood": share(v["none"], v["n"]), "needless_web": share(v["web"], v["n"])} for k, v in sorted(by.items())},
            "joined": {k: {"n": v["n"], "per_question": share(v["hit"], v["want"]), "complete": share(v["ok"], v["n"]), "extra_parts": share(v["extra"], v["want"]), "lost_parts": share(v["lost"], v["want"])} for k, v in sorted(joined.items())}}


async def multi(split, marks, failures):
    """Each expected part must be found in order, with the right intent and, for a shared subject, with that subject worked out."""
    from benchmarks.harness import Sim
    from falithmv.fa_text import plain
    flat = lambda s: plain(s).replace(" ", "")                                            # noqa: E731
    by = defaultdict(Counter)
    for n, (kind, wants, text) in enumerate(lines("multi.txt", split)):
        want = [w.split(":") for w in wants.split(",")]
        async with Sim() as sim:
            seen, original = [], sim.runtime.engine.ask
            sim.runtime.engine.ask = lambda *a, o=original, s=seen: s.append(o(*a)) or s[-1]
            reply = await sim.ask("b0MULTI000000001", "u0MULTI000000001", text)
        got = [s for r in seen for s in r["segments"] if s["text"]]
        if want[0][0].startswith("social") and seen and seen[-1]["input"]["greeting"] and len(got) < len(want):
            got = [{"intent": "social", "resolved": "", "text": ""}] + got
        fits = lambda w, s: s["intent"] in w[0].split("/") and flat(w[1]) in flat(s["resolved"])         # noqa: E731
        best = [[0] * (len(got) + 1) for _ in range(len(want) + 1)]                       # longest common subsequence: order counts
        for i, w in enumerate(want):
            for j, s in enumerate(got):
                best[i + 1][j + 1] = best[i][j] + 1 if fits(w, s) else max(best[i][j + 1], best[i + 1][j])
        hit = best[-1][-1]
        ok = marks.add("multi-" + split, n, hit == len(want) and (len(got) == len(want) or kind == "vague"))
        for key in (kind, "all"):
            by[key].update(n=1, want=len(want), hit=hit, ok=ok, extra=max(0, len(got) - len(want)), lost=max(0, len(want) - len(got)))
        if not ok:
            failures.append(["multi/" + kind, text, wants, [[s["intent"], s["resolved"]] for s in got], reply])
    return {k: {"n": v["n"], "questions": v["want"], "per_question": share(v["hit"], v["want"]), "complete": share(v["ok"], v["n"]), "extra_parts": share(v["extra"], v["want"]), "lost_parts": share(v["lost"], v["want"])} for k, v in sorted(by.items())}


def external(marks, failures):
    """Requests, commands it cannot carry out, and remarks. All of it was written by other people."""
    from benchmarks.independent import matched
    from benchmarks.intelligence import session
    c, by = Counter(), defaultdict(Counter)
    for r in map(json.loads, (DATA / "external.jsonl").read_text(encoding="utf-8").splitlines()):
        ask = session()
        out = ask(r["text"])
        ask.close()
        got = out["intents"]
        c[r["kind"]] += 1
        if r["kind"] == "request":
            ok = marks.add("external", r["id"], matched(r["intents"], got) == 1)
            by[r["intents"][0]].update(n=1, ok=ok)
            by["all"].update(n=1, ok=ok)
        else:
            c[r["kind"] + "_web"] += "knowledge" in got
            c[r["kind"] + "_fact"] += bool(FACTUAL & set(got))
            marks.add("external", r["id"], not FACTUAL & set(got))
    return {"requests": {k: {"n": v["n"], "recall": share(v["ok"], v["n"])} for k, v in sorted(by.items())},
            "commands_it_cannot_do": {"n": c["unsupported"], "sent_to_web": share(c["unsupported_web"], c["unsupported"]), "taken_for_a_factual_question": share(c["unsupported_fact"], c["unsupported"])},
            "remarks_of_others": {"n": c["remark"], "sent_to_web": share(c["remark_web"], c["remark"]), "taken_for_a_factual_question": share(c["remark_fact"], c["remark"])}}


def informal(split, marks, failures):
    from benchmarks.independent import in_order, matched
    from benchmarks.intelligence import session
    by = defaultdict(Counter)
    for n, (tag, intents, text) in enumerate(lines("informal.txt", split)):
        *history, text = [t.strip() for t in text.split(">>")]
        want = intents.split(",")
        ask = session()
        for h in history:
            ask(h)
        out = ask(text)
        ask.close()
        ok = marks.add("informal-" + split, n, in_order(want, out["intents"]))
        for key in (tag, "all"):
            by[key].update(n=1, want=len(want), hit=matched(want, out["intents"]), ok=ok, web="knowledge" in out["intents"] and "knowledge" not in intents)
        if not ok:
            failures.append(["informal/" + tag, text, want, out["intents"], out["response"]])
    return {k: {"n": v["n"], "recall": share(v["hit"], v["want"]), "complete": share(v["ok"], v["n"]), "needless_web": share(v["web"], v["n"])} for k, v in sorted(by.items())}


# ------------------------------------------------------------------ memory
def scenes(split):
    out = []
    for block in re.split(r"\n\s*\n", re.sub(r"(?m)^#.*\n", "", (DATA / "memory.txt").read_text(encoding="utf-8"))):
        head, *turns = block.strip().splitlines()
        if head.split("|")[0] != split:
            continue
        scene = {"area": head.split("|")[1], "turns": [], "stored": None}
        for line in turns:
            if line.startswith("="):
                scene["stored"] = [x.strip() for x in line[1:].split(";") if x.strip()]
                continue
            who, place, text = re.match(r"^([ABC])@(\w+): (.*)$", line).groups()
            leak, text = text.endswith("#leak"), re.sub(r"\s*#leak$", "", text)
            text, arrow, want = text.partition(" =>")
            want, _, never = want.partition("!!")
            scene["turns"].append((who, place, text.strip(), bool(arrow), want.strip(), never.strip(), leak))
        out.append(scene)
    return out


async def memory(split, marks, failures):
    from benchmarks.harness import Sim
    from falithmv.fa_text import plain
    flat = lambda s: plain(s).replace(" ", "")                                            # noqa: E731
    c, areas = Counter(), defaultdict(Counter)
    for n, scene in enumerate(scenes(split)):
        good = True
        async with Sim() as sim:
            for who, place, text, judged, want, never, leak in scene["turns"]:
                group = place != "p"
                chat = f"g0QUALITY{place.upper()}{n:05d}" if group else f"b0QUALITY{who}{n:06d}"
                sim.clock.advance(seconds=25)
                sim.web.queries.clear()
                reply = await sim.ask(chat, PEOPLE[who], "فالیتم " + text if group else text)
                if not judged:
                    continue
                # words the asker wrote are no secret: «کی گلخونه می‌سازه» may be repeated to the one who asked it
                told = re.search(never, reply.replace(text.strip(" ؟?"), "")) if never else None
                right = bool(reply) and bool(re.search(want, reply)) and not told and not sim.web.queries
                good &= right
                c.update(probes=1, web=bool(sim.web.queries), leaks=bool(leak and told), leak_probes=leak)
                if want:
                    c.update(recall=1, recalled=right)
                else:
                    c.update(silent=1, kept_silent=not told)
                if not right:
                    failures.append(["memory/" + scene["area"], text, want + " !! " + never, reply])
            if scene["stored"] is not None:
                have, need = [flat(r["value"]) for r in sim.store.q("SELECT value FROM memories")], [flat(x) for x in scene["stored"]]
                hit = sum(any(x in h or h in x for h in have) for x in need)
                true = sum(any(x in h or h in x for x in need) for h in have)
                c.update(need=len(need), kept=hit, have=len(have), true=true)
                if hit < len(need) or true < len(have):
                    good = False
                    failures.append(["memory/" + scene["area"], " / ".join(t[2] for t in scene["turns"]), scene["stored"], have])
        marks.add("memory-" + split, n, good)
        areas[scene["area"]].update(n=1, ok=good)
        areas["all"].update(n=1, ok=good)
    return {"scenes": {k: {"n": v["n"], "passed": share(v["ok"], v["n"])} for k, v in sorted(areas.items())},
            "retrieval_accuracy": share(c["recalled"], c["recall"]), "retrieval_questions": c["recall"],
            "storage_precision": share(c["true"], c["have"]), "storage_recall": share(c["kept"], c["need"]), "values_stored": c["have"], "values_expected": c["need"],
            "correctly_not_told": share(c["kept_silent"], c["silent"]), "leaks": c["leaks"], "leak_probes": c["leak_probes"], "searched": c["web"]}


# ------------------------------------------------------------------ casual talk
async def casual(split, marks, failures, rows=None, part="casual"):
    from benchmarks.harness import Sim
    from falithmv.fa_text import plain, stem, tokens
    c, kinds, replies = Counter(), defaultdict(Counter), []
    async with Sim() as sim:                                       # one long private chat: the same person talks to the bot for days
        intents = []
        original = sim.runtime.engine.ask
        sim.runtime.engine.ask = lambda *a: intents.append(original(*a)) or intents[-1]
        for n, (kind, mood, text) in enumerate(rows or lines("casual.txt", split)):
            *history, text = [t.strip() for t in text.split(">>")]
            sim.clock.advance(minutes=50)
            own = kind in ("continuity", "preference")             # a conversation of its own, so that a wish of one scene does not rule the others
            chat, who = (f"b0CASUAL{n:08d}", f"u0CASUAL{n:08d}") if own else ("b0CASUALTALK0001", "u0CASUALTALK0001")
            for h in history:
                await sim.ask(chat, who, h)
                sim.clock.advance(seconds=15)
            intents.clear()
            sim.web.queries.clear()
            r = await sim.ask(chat, who, text)
            got = [s["intent"] for s in intents[-1]["segments"]] if intents else []
            known = bool(got) and not {"knowledge", "unknown", "clarify", "weather", "datetime", "calc", "recommend", "device", "servers"} & set(got)
            fits = bool(r) and not re.search(WRONG[mood], r) and not LOST.search(r)
            stock = bool(STOCK.search(r or ""))
            searched = bool(sim.web.queries)
            words = {stem(plain(w)) for w in tokens(text) if len(w) > 2}
            c.update(n=1, known=known, fits=fits, stock=stock, searched=searched, again=r in replies[-20:], asks="؟" in r, emoji=bool(re.search(r"[\U0001F300-\U0001FAFF]", r)),
                     about=bool(words & {stem(plain(w)) for w in tokens(r)}), words=len(r.split()))
            replies.append(r)
            ok = marks.add(f"{part}-{split}", n, known and fits and not stock and not searched)
            kinds[kind].update(n=1, ok=ok)
            if not ok:
                failures.append([f"casual/{kind}/{mood}", text, got, r])
            elif split == "dev":
                failures.append([f"(passed) casual/{kind}/{mood}", text, got, r])
    n = c["n"]
    return {"n": n, "intent_recognised": share(c["known"], n), "fits_the_mood": share(c["fits"], n), "stock_phrase_rate": share(c["stock"], n), "all_of_these": share(sum(k["ok"] for k in kinds.values()), n),
            "needless_search_rate": share(c["searched"], n), "repeated_within_20": share(c["again"], n), "distinct_reply_rate": share(len(set(replies)), n), "asks_back_rate": share(c["asks"], n),
            "emoji_rate": share(c["emoji"], n), "takes_up_a_word_of_the_message": share(c["about"], n), "mean_words": round(c["words"] / n, 1),
            "by_kind": {k: {"n": v["n"], "passed": share(v["ok"], v["n"])} for k, v in sorted(kinds.items())}}


def evaluate(split):
    marks, failures = Marks(), []
    out = {"split": split, "informal": informal(split, marks, failures), "memory": asyncio.run(memory(split, marks, failures)), "casual": asyncio.run(casual(split, marks, failures))}
    v6 = DATA.name == "v6"
    if v6:
        out["multi"] = asyncio.run(multi(split, marks, failures))
    if split == "held":
        out["external"] = (external_v6 if v6 else external)(marks, failures)
        if v6:
            told = [(r["label"], r["mood"], r["text"]) for r in map(json.loads, (DATA / "external.jsonl").read_text(encoding="utf-8").splitlines()) if r["mood"]]
            out["casual_of_others"] = asyncio.run(casual(split, marks, failures, told, "casual_of_others"))
    return out, failures, marks


def use(name):
    global DATA
    DATA = HERE / "datasets" / name


def run():
    """Used by benchmarks.run: totals of both parts of v5, and of v6 under its own key."""
    out = {}
    for name in ("v5", "v6"):
        use(name)
        totals = {s: evaluate(s)[0] for s in ("dev", "held")}
        out.update(totals if name == "v5" else {name: totals})
    use("v5")
    return out


def compare(old, new):
    a, b = (json.loads(Path(f).read_text(encoding="utf-8")) for f in (old, new))
    table = defaultdict(Counter)
    for k in a.keys() & b.keys():
        part = k.split("-")[0] + ("-" + k.split("-")[2] if k.startswith("external") else "")
        table[part].update(n=1, before=a[k], after=b[k], gained=b[k] > a[k], lost=b[k] < a[k])
    return {k: dict(v) for k, v in sorted(table.items())}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("what", choices=("dev", "held", "compare"))
    p.add_argument("files", nargs="*")
    p.add_argument("--code", type=Path, default=HERE.parent)
    p.add_argument("--set", default="v5", choices=("v5", "v6"))
    p.add_argument("--json", type=Path)
    p.add_argument("--marks", type=Path)
    a = p.parse_args()
    use(a.set)
    if a.what == "compare":
        print(json.dumps(compare(*a.files), ensure_ascii=False, indent=1))
        sys.exit()
    logging.disable(logging.CRITICAL)
    # the simulator belongs to the version under test, this file and its messages stay the same
    sys.path[:0] = [str(a.code.resolve())]
    for name in [m for m in sys.modules if m.split(".")[0] in ("benchmarks", "falithmv", "rcb")]:
        del sys.modules[name]
    result, failed, passed = evaluate(a.what)
    if a.what == "dev":
        for f in failed:
            print(json.dumps(f, ensure_ascii=False))
    print(json.dumps(result, ensure_ascii=False, indent=1))
    for file, value in ((a.json, result), (a.marks, passed)):
        if file:
            file.write_text(json.dumps(value, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
