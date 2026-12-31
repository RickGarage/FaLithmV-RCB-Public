"""Runs the benchmark suite.

    python -m benchmarks.run                       everything; writes results/latest.json and REPORT.md
    python -m benchmarks.run security memory       only these categories (results/partial.json, no report)
    python -m benchmarks.run --gates my.json       other quality gates

Exit code 1 when a quality gate fails. ``python -m benchmarks.baseline`` measures the original engine.
"""
import argparse
import asyncio
import importlib
import inspect
import json
import logging
import random
import sys
import time
from pathlib import Path

from . import SEED
from .env import environment

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
CATEGORIES = ("intelligence", "group", "security", "memory", "social", "conversation", "naturalness", "performance", "rubika", "independent", "chat", "dialogue", "quality", "understanding", "unseen", "answers")


def lookup(data, path):
    """Follows a dotted path; ``failed`` is derived from ``passed``/``of``."""
    for key in path.split("."):
        if key == "failed":
            return data["of"] - data["passed"]
        data = data[key]
    return data


def judge(gates, results):
    out = []
    for path, rule in gates.items():
        if path.split(".")[0] not in results:
            continue
        value = lookup(results, path)
        shown = len(value) if "max_len" in rule else value
        ok = (shown <= rule["max_len"] if "max_len" in rule else shown == rule["equals"] if "equals" in rule
              else rule.get("min", float("-inf")) <= shown <= rule.get("max", float("inf")))
        out.append({"gate": path, "rule": rule, "value": shown, "ok": ok})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("categories", nargs="*", help=", ".join(CATEGORIES))
    ap.add_argument("--gates", default=HERE / "gates.json", type=Path)
    args = ap.parse_args()
    unknown = set(args.categories) - set(CATEGORIES)
    if unknown:
        ap.error("unknown category: " + ", ".join(sorted(unknown)))
    logging.getLogger().addHandler(logging.NullHandler())          # simulated outages are expected; results are what counts
    data = {"environment": environment(), "config": "defaults of rcb.config.Settings, seed 7; overrides are in benchmarks/harness.py"}
    results, begin = {}, time.perf_counter()
    for name in args.categories or CATEGORIES:
        random.seed(SEED)
        t = time.perf_counter()
        value = importlib.import_module(f"benchmarks.{name}").run()
        results[name] = asyncio.run(value) if inspect.iscoroutine(value) else value
        print(f"{name:13} {time.perf_counter() - t:6.1f} s", flush=True)
    data["environment"]["duration_s"] = round(time.perf_counter() - begin, 1)
    data["results"], data["gates"] = results, judge(json.loads(args.gates.read_text(encoding="utf-8")), results)
    RESULTS.mkdir(exist_ok=True)
    out = RESULTS / ("partial.json" if args.categories else "latest.json")
    out.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    if not args.categories:
        from .report import write
        write(data)
    failed = [g for g in data["gates"] if not g["ok"]]
    for g in data["gates"]:
        print("PASS" if g["ok"] else "FAIL", g["gate"], "=", g["value"], g["rule"])
    print(f"{len(data['gates']) - len(failed)}/{len(data['gates'])} gates passed -> {out.relative_to(HERE.parent)}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
