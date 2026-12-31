# -*- coding: utf-8 -*-
"""Does the bot follow a conversation? Context, memory, casual talk, configured preferences, and how often it searches.

    python -m benchmarks.dialogue                 all splits; failures of «dev» are listed, of «held» only counted
    python -m benchmarks.dialogue --code DIR      the same questions to another version of the bot (its own checkout)

The scenes are in datasets/v4 and were written by the author of the code, before the dialogue layer. «others» are messages that other
people wrote (datasets/v3, blind split): a reply to a tweet is ordinary talk, so nearly all searches there are unwanted."""
import argparse
import asyncio
import json
import logging
import re
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "datasets" / "v4" / "dialogues.txt"
# phrases that fit every message and therefore answer none
STOCK = re.compile(r"بیشتر تعریف کن|بعدش چی شد|بقیه‌ش رو هم بگو|چی رو می‌خوای بدونی|منظورت رو نگرفتم|نفهمیدم چی شد|درست متوجه نشدم|تعریف کن ببینم|چطور مگه|چطور شد\?|چطور شد؟|"
                   r"اینم از این|عجب داستانی|ادامه بده|پس این‌جوریاست|پیدا نکردم|حدس هم نمی‌زنم|منبع درست|سلیقه‌ی واقعی ندارم|نظر شخصی که ندارم|گشتم ولی|یه جور دیگه بپرس|"
                   r"^(?:اوهوم|که این‌طور|آره خب|عجب|هوم، صحیح|آها، گرفتم|قبول|خب دنیاست دیگه|چی بگم والا|ای بابا|چه بد|چه خوب|ایول|نظرته، محترمه|از این زاویه نگاه نکرده بودم|سر این می‌شه کلی بحث کرد|بعضیا باهات مخالفن، بعضیا هم موافق|من اون‌قدر نمی‌دونم که بگم درسته یا نه|حرفت رو شنیدم|من وسط این بحث نمیام|خوندمش، ولی اون‌قدر بلد نیستم که نظر بدم|تا آخرش خوندم. نظر دقیقی ندارم راستش|راستش همه‌ش رو نگرفتم، ولی خوندم|زیاد بود، خلاصه‌ش رو بگی بهتر می‌تونم جواب بدم|تا تهش رفتم، سوادم نکشید|آدم چه چیزایی می‌شنوه|فکرشم نمی‌کردم|پس این‌جوری شده|از کسی چیزی بعید نیست|یه فیلم می‌شه ازش ساخت|سخته، قبول|حیف شد|آره، قشنگه|خوبه این|نمی‌دونم راستش|این رو نمی‌دونم|آهان|آها|آها، فهمیدم|متوجهم|حرفت رو می‌فهمم|آره، می‌شه این‌جوری هم دیدش|بستگی داره آدم از کدوم طرف نگاه کنه|آهان، پس این‌جوری شده|اوهوم، گوشم با توئه|به‌به، چه خوب|ایول، چه خوب|عالیه پس|خوبه پس|امیدوارم|صحیح|آها، باشه|پس این‌طوریه|عه، پس این‌جوریه|خوندمش|چه قشنگ|دلم سوخت|آخیش، خوبه)[ .!😄🙂😉👌]*$|"
                   r"اینو نگرفتم|متوجه نشدم چی گفتی|حرفت رو نفهمیدم|والا جوابی براش ندارم|از کجا بدونم")
WHO = {"S": "u0SARAdialogue001", "R": "u0REZAdialogue001", "": "u0ALIDialogue0001"}


def scenes(split=None):
    out = []
    for block in re.split(r"\n\s*\n", re.sub(r"(?m)^#.*\n", "", DATA.read_text(encoding="utf-8"))):
        lines = [x for x in block.strip().splitlines() if x.strip()]
        if not lines:
            continue
        head, turns = lines[0].split("|"), []
        for line in lines[1:]:
            scene, line = line.startswith("- "), re.sub(r"^- ", "", line)
            web, line = line.startswith("*"), line.lstrip("*")
            m = re.match(r"^([SR]): ", line)
            who, line = (m.group(1), line[3:]) if m else ("", line)
            text, _, want = line.partition(" => ")
            want, _, never = want.partition(" !! ")
            turns.append({"who": who, "text": text.strip(), "want": want.strip(), "never": never.strip(), "web": web, "judged": not scene})
        if split in (None, head[0]):
            out.append({"split": head[0], "area": head[1], "group": len(head) > 2, "turns": turns})
    return out


async def talk(split):
    from benchmarks.harness import Sim, recommend
    rows, algos = [], Counter()
    for n, scene in enumerate(scenes(split)):
        async with Sim() as sim:
            if scene["area"] == "server":
                recommend(sim.runtime.engine)                        # the recommendation is a setting; by default there is none
            runs = count_runs(sim.runtime.engine, algos)
            for name, who in ((("سارا", "S"), ("رضا", "R")) if scene["group"] else ()):
                await sim.say(f"g0DIALOGUE{n:07d}", WHO[who], f"من {name} هستم")
            for t in scene["turns"]:
                chat = f"g0DIALOGUE{n:07d}" if scene["group"] else f"b0DIALOGUE{n:07d}"
                sim.web.queries.clear()
                sim.clock.advance(seconds=20)
                before = time.process_time()
                r = await sim.ask(chat, WHO[t["who"]], t["text"])
                ms = 1000 * (time.process_time() - before)
                if not t["judged"]:
                    continue
                searched = bool(sim.web.queries)
                relevant = bool(r) and bool(re.search(t["want"], r)) and not (t["never"] and re.search(t["never"], r))
                stock = bool(STOCK.search(r or ""))
                rows.append({**{k: t[k] for k in ("text", "web")}, "split": scene["split"], "area": scene["area"], "reply": r, "searched": searched, "stock": stock,
                             "ok": relevant and searched == t["web"] and not (stock and not t["web"]), "ms": ms})
            runs()
    return rows, algos


def count_runs(engine, algos):
    """How many algorithms look at a message and how many run."""
    before = dict(getattr(engine, "work", {}) or {})

    def done():
        algos.update({f"run:{n}": h["runs"] for n, h in engine.health.items()})
        algos.update({k: v - before.get(k, 0) for k, v in (getattr(engine, "work", {}) or {}).items()})
    return done


async def others(limit=400):
    """Messages written by other people, each sent to the bot in a private chat of its own."""
    from benchmarks.datasets.v3 import build as v3
    from benchmarks.harness import Sim
    texts = list(dict.fromkeys(q for pair in v3.exchanges("blind", limit) for q in pair[:1]))[:limit]
    texts += list(dict.fromkeys(r["text"] for r in v3.group_lines("blind")))[:limit]
    searched, stock, replies = 0, 0, Counter()
    async with Sim() as sim:
        for i, t in enumerate(texts):
            sim.web.queries.clear()
            r = await sim.ask(f"b0OTHERS{i:09d}", f"u0OTHERS{i:09d}", t) or ""
            searched += bool(sim.web.queries)
            stock += bool(STOCK.search(r))
            replies[r] += 1
    n = len(texts)
    return {"n": n, "searched": searched, "search_rate": round(searched / n, 4), "stock_phrase_rate": round(stock / n, 4),
            "most_common_reply_share": round(replies.most_common(1)[0][1] / n, 4), "distinct_reply_rate": round(len(replies) / n, 4)}


async def routing():
    """Single questions: which ones are looked up?"""
    from benchmarks.harness import Sim
    n, searched = Counter(), Counter()
    async with Sim() as sim:
        for i, line in enumerate(x for x in (DATA.parent / "routing.txt").read_text(encoding="utf-8").splitlines() if not x.startswith("#")):
            kind, text = line.split("|")
            sim.web.queries.clear()
            await sim.ask(f"b0ROUTING{i:07d}", f"u0ROUTING{i:07d}", text)
            n[kind] += 1
            searched[kind] += bool(sim.web.queries)
    return {k: {"n": n[k], "searched": searched[k], "search_rate": round(searched[k] / n[k], 4)} for k in n}


def summary(rows, show):
    out, share = {}, lambda x, n: round(x / n, 4) if n else None                                       # noqa: E731
    for area in ["all"] + sorted({r["area"] for r in rows}):
        part = [r for r in rows if area in ("all", r["area"])]
        plain = [r for r in part if not r["web"]]
        out[area] = {"n": len(part), "passed": share(sum(r["ok"] for r in part), len(part)), "unwanted_search_rate": share(sum(r["searched"] for r in plain), len(plain)),
                     "wanted_search_rate": share(sum(r["searched"] for r in part if r["web"]), len(part) - len(plain)), "stock_phrase_rate": share(sum(r["stock"] for r in plain), len(plain))}
    replies = Counter(r["reply"] for r in rows)
    ms = sorted(r["ms"] for r in rows)
    out["distinct_reply_rate"], out["cpu_ms_p50"], out["cpu_ms_p95"] = share(len(replies), len(rows)), round(ms[len(ms) // 2], 2), round(ms[int(len(ms) * 0.95)], 2)
    if show:
        out["failures"] = [{k: r[k] for k in ("area", "text", "reply", "searched")} for r in rows if not r["ok"]]
    return out


async def run():
    out = {}
    for split in ("dev", "held"):
        rows, algos = await talk(split)
        out[split] = summary(rows, split == "dev")
        out[split]["algorithms_run_per_message"] = round(sum(v for k, v in algos.items() if k.startswith("run:")) / max(1, sum(len(s["turns"]) for s in scenes(split))), 2)
        if algos.get("messages"):
            out[split]["algorithms_scored_per_segment"] = round(algos["scored"] / algos["segments"], 2)
    out["routing"] = await routing()
    out["others"] = await others()
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--code", type=Path, default=HERE.parent)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    logging.disable(logging.CRITICAL)
    # the simulator belongs to the version under test, this file and its scenes stay the same
    sys.path[:0] = [str(args.code.resolve())]
    result = asyncio.run(run())
    if args.out:
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=1))
