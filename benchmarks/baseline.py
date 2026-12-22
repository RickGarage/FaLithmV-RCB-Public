# -*- coding: utf-8 -*-
"""Measures the ORIGINAL engine (git commit below) on the same dataset, offline.

    python -m benchmarks.baseline            # writes benchmarks/results/baseline.json
The original sources are exported from git history into a temporary folder and executed in a
separate interpreter, so nothing of the current engine can influence the numbers.
"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

BASE_COMMIT = "b78e0306ebb65d13391ee4811ba404a4b18244c6"
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "benchmarks" / "results" / "baseline.json"
INTENT = {"memory": "knowledge", "web_research": "knowledge", "calculator": "calc", "learner": "learn"}


def child(engine_dir):
    import resource
    import time
    sys.path.insert(0, engine_dir)
    from falithmv import Config, FaLithmV
    from benchmarks.fakeweb import FakeWeb
    from benchmarks.intelligence import evaluate, load
    assert Path(sys.modules["falithmv"].__file__).is_relative_to(engine_dir), "wrong engine under test"

    def session():
        core = FaLithmV(Config(db_path=":memory:"), web=FakeWeb())

        def ask(text):
            r = core.ask(text)
            segs = [INTENT.get(s["algorithm_name"], s["algorithm_name"]) for s in r["segments"] if s["text"]]
            return {"response": r["response"], "answers": [s["response"] for s in r["segments"] if s["text"]],
                    "claims": [s["status"] == "ok" for s in r["segments"] if s["text"]],
                    "intents": (["greeting"] if r["input"]["greeting"] else []) + segs}
        return ask
    res = evaluate(load(), session)
    core = FaLithmV(Config(db_path=":memory:"), web=FakeWeb())
    perf = {}
    for name, text in (("greeting", "سلام"), ("calc", "۱۲ ضربدر ۸ چند میشه؟"), ("knowledge_cached", "پایتخت ژاپن کجاست؟"),
                       ("five_intents", "ساعت چنده؟ پایتخت ژاپن کجاست؟ ۲ + ۲ چنده؟ جمعیت ایران چقدره؟ تو کی هستی؟")):
        core.ask(text)
        ts = []
        for _ in range(200):
            t = time.perf_counter()
            core.ask(text)
            ts.append((time.perf_counter() - t) * 1000)
        ts.sort()
        perf[name] = {"p50_ms": round(ts[99], 3), "p95_ms": round(ts[189], 3)}
    slow = FaLithmV(Config(db_path=":memory:"), web=FakeWeb(latency=0.1))
    t = time.perf_counter()
    slow.ask("پایتخت ژاپن کجاست؟ پایتخت فرانسه کجاست؟ پایتخت آلمان کجاست؟ پایتخت مصر کجاست؟")
    perf["four_researches_100ms_web_ms"] = round((time.perf_counter() - t) * 1000)
    raw = core.db.conn.execute("SELECT COUNT(*) FROM history").fetchone()[0]
    print(json.dumps({"intelligence": res, "performance": perf,
                      "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
                      "raw_user_messages_kept_forever": raw,
                      "not_benchmarkable": {
                          "group_intelligence": "the original has no notion of a chat, group or member",
                          "memory_scopes": "one global database only; no user/group memory exists",
                          "security_gateway": "no input moderation layer exists",
                          "rubika": "no messenger integration exists",
                          "response_variation": "every reply is a single fixed template"}}, ensure_ascii=False))


def main():
    from benchmarks.env import environment
    with tempfile.TemporaryDirectory() as tmp:
        tar = subprocess.run(["git", "archive", BASE_COMMIT], cwd=ROOT, capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", tmp], input=tar, check=True)
        env = dict(os.environ, PYTHONPATH=str(ROOT))
        p = subprocess.run([sys.executable, "-c", f"from benchmarks.baseline import child; child({tmp!r})"],
                           cwd=tmp, env=env, capture_output=True, text=True)
        if p.returncode:
            raise SystemExit(p.stderr)
        data = json.loads(p.stdout.strip().splitlines()[-1])
    data = {"environment": environment(commit=BASE_COMMIT), **data}
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(data["intelligence"], ensure_ascii=False, indent=1))
    print(json.dumps(data["performance"], indent=1))


if __name__ == "__main__":
    main()
