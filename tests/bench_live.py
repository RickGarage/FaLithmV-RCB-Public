# -*- coding: utf-8 -*-
"""بنچمارک زنده: زمانِ هر مرحله را جداگانه چاپ می‌کند (به اینترنت نیاز دارد).

    python3 tests/bench_live.py                 # حالت فعلی (سریع)
    python3 tests/bench_live.py --legacy         # رفتار قدیم برای مقایسه
    python3 tests/bench_live.py --repeat 2       # هر سؤال دو بار
    python3 tests/bench_live.py --db /tmp/x.db   # پایگاه‌دانش دلخواه

روی یک پایگاه‌دانشِ موقت کار می‌کند تا DB اصلی پروژه دست‌نخورده بماند.
"""
import argparse
import os
import statistics
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from falithmv import FaLithmV, Config          # noqa: E402

QUESTIONS = [
    "سلام حال تو چطوره؟",
    "پایتخت ایران کجاست؟",
    "واحد پول ژاپن چیست؟",
    "جمعیت برزیل چنده؟",
    "مساحت ترکیه چقدره؟",
    "بلندترین کوه ایران کجاست؟",
    "۲ + ۳ * ۴ چند میشه؟",
    "فلان‌چیز ناموجود ۱۲۳۴ چیست؟",
]


def build(db_path: str, legacy: bool):
    cfg = Config(db_path=db_path)
    if legacy:
        # همان چیزی که قبل از بهینه‌سازی بود: بدون مهلت، بدون خروجِ زودهنگام
        cfg.provider_timeout = 999.0
        cfg.time_budget = 45.0
        cfg.http_timeout = 6.0
        cfg.search_ttl = 0
        cfg.fast_paths = False
    core = FaLithmV(cfg)

    acc = {}
    orig = core.web.search

    def spy(query, providers=None, timeout=None):
        r = orig(query, providers=providers, timeout=timeout)
        for k, v in (core.web.last_ms or {}).items():
            if v:
                acc[k] = acc.get(k, 0) + v
        return r

    core.web.search = spy
    return core, acc


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=None)
    ap.add_argument("--legacy", action="store_true", help="رفتار قدیم (بدون مهلت/خروج زودهنگام)")
    ap.add_argument("--repeat", type=int, default=1)
    ap.add_argument("--questions", nargs="*", default=None)
    ap.add_argument("--keep", action="store_true", help="پایگاه‌دانش موقت را نگه دار")
    a = ap.parse_args()

    db = a.db or os.path.join(tempfile.gettempdir(), f"falithmv_bench_{os.getpid()}.db")
    fresh = not a.db and os.path.exists(db)
    if fresh:
        for suffix in ("", "-wal", "-shm"):
            try:
                os.remove(db + suffix)
            except OSError:
                pass
    core, acc = build(db, a.legacy)
    questions = a.questions or QUESTIONS
    rows = []
    print(f"حالت: {'قدیم (--legacy)' if a.legacy else 'فعلی'}   DB: {db}")
    print(f"{'#':>2}  {'سؤال':<34} {'وضعیت':<9} {'الگو':>4} {'اطمینان':>7} "
          f"{'کل':>7} {'جستجو':>7} {'صفحه':>4}  ارائه‌دهنده‌ها (ms)")
    print("-" * 118)
    for i in range(a.repeat):
        for q in questions:
            acc.clear()
            t0 = time.perf_counter()
            r = core.ask(q)
            wall = (time.perf_counter() - t0) * 1000
            prov = " ".join(f"{k}={v}" for k, v in sorted(acc.items()))
            rows.append({"ms": r["time"]["total_ms"], "wall": wall,
                         "search": r["time"]["search_ms"], "ok": r["status"] == "ok"})
            print(f"{len(rows):>2}  {q[:34]:<34} {r['status']:<9} {str(r['Algorithm']):>4} "
                  f"{r['confidence']:>7.2f} {r['time']['total_ms']:>6}ms "
                  f"{r['time']['search_ms']:>6}ms {r['search']['pages_read']:>4}  {prov}")
    total = [x["ms"] for x in rows]
    oks = sum(1 for x in rows if x["ok"])
    print("-" * 118)
    print(f"پرسش‌ها: {len(rows)}  |  جواب درست: {oks}  |  "
          f"میانگین: {statistics.mean(total):.0f}ms  |  میانه: {statistics.median(total):.0f}ms  |  "
          f"بدترین: {max(total)}ms")
    print(f"میانگین جستجو: {statistics.mean([x['search'] for x in rows]):.0f}ms  |  "
          f"میانگین واقعی دیواری: {statistics.mean([x['wall'] for x in rows]):.0f}ms")
    print("آمار DB:", core.db.stats())
    if not a.keep and fresh and not a.db:
        for suffix in ("", "-wal", "-shm"):
            try:
                os.remove(db + suffix)
            except OSError:
                pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
