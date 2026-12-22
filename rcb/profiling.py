# -*- coding: utf-8 -*-
"""``python main.py --profile``: where time and memory go on *this* machine. No network, no token, temporary data only."""
import asyncio
import os
import sys
import tempfile
import time
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

from .runtime import Incoming, Runtime

MESSAGES = ("سلام خوبی؟", "۱۲ ضربدر ۱۲ چنده؟", "امروز خیلی خسته‌م", "یه فیلم معرفی کن", "ساعت چنده؟ امروز چندمه؟ یه جوک بگو",
            "دیشب با بچه‌ها رفتیم سینما خیلی خوب بود", "سلام اسمت چیه و چه کارایی بلدی؟ ۲+۲ چنده؟ مرسی")
P = "b0PROFILE{:09d}"


def rss_mb():
    """Resident memory now (Linux), else the peak, else None."""
    try:
        return int(Path("/proc/self/statm").read_text().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1e6
    except (OSError, ValueError, AttributeError):
        pass
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak / (1e6 if sys.platform == "darwin" else 1e3)
    except ImportError:                                       # Windows
        return None


class _Meter:
    """Wraps a method and adds up its exclusive use; installed only while profiling."""

    def __init__(self):
        self.total, self.calls = defaultdict(float), defaultdict(int)

    def wrap(self, owner, method, label):
        inner = getattr(owner, method)

        def timed(*a, **kw):
            t = time.perf_counter()
            try:
                return inner(*a, **kw)
            finally:
                self.total[label] += time.perf_counter() - t
                self.calls[label] += 1
        setattr(owner, method, timed)


class _Silent:
    def __init__(self):
        self.sent = 0

    async def send(self, chat_id, text, reply_to=""):
        self.sent += 1
        return f"p{self.sent}"

    async def chat_info(self, chat_id):
        return {}


async def _talk(runtime, transport, users, rounds):
    n, begin = 0, time.perf_counter()
    for r in range(rounds):
        for u in range(users):
            n += 1
            await runtime.on_message(Incoming(P.format(u), f"m{time.time_ns()}{u}", f"u0PROFILE{u:09d}", MESSAGES[(u + r) % len(MESSAGES)], time.time()))
        await runtime.batcher.drain()
    return n, time.perf_counter() - begin


async def profile(settings, out=print):
    with tempfile.TemporaryDirectory() as folder:
        s = replace(settings, data_dir=Path(folder), batch_window=0.0, repeat_limit=10 ** 6, flood_messages=10 ** 6,
                    engine=replace(settings.engine, db_path=str(Path(folder) / "knowledge.db"), web_enabled=False))
        start, cpu0, t0 = rss_mb(), time.process_time(), time.perf_counter()
        transport = _Silent()
        runtime = Runtime(s, transport)
        await runtime.start()
        out(f"start: {time.perf_counter() - t0:.2f} s, {time.process_time() - cpu0:.2f} s CPU")
        await _talk(runtime, transport, 1, len(MESSAGES))                      # loads the intent model and compiles patterns
        loaded = rss_mb()

        cpu = time.process_time()
        n, wall = await _talk(runtime, transport, 1, 200)
        out(f"one user: {1000 * wall / n:.2f} ms per message, {1000 * (time.process_time() - cpu) / n:.2f} ms CPU")
        n, wall = await _talk(runtime, transport, 300, 5)
        grown = rss_mb()
        out(f"300 users at once: {n / wall:.0f} messages/s with {s.concurrency} workers")
        n, _ = await _talk(runtime, transport, 300, 15)
        if start is not None:
            out(f"memory: {start:.0f} MB before start, {loaded:.0f} MB loaded, {grown:.0f} MB after 300 users, {rss_mb():.0f} MB after {n} more messages")
        out(f"database: {Path(s.db_path).stat().st_size / 1e6:.1f} MB for {runtime.store.one('SELECT COUNT(*) n FROM messages')['n']} stored messages")

        meter = _Meter()
        meter.wrap(runtime.gateway, "inspect", "security gateway")
        meter.wrap(runtime.engine, "plan", "splitting into intents")
        meter.wrap(runtime.store, "add_message", "database: write message")
        meter.wrap(runtime.store, "inbox_add", "database: recovery inbox")
        meter.wrap(runtime.store, "set_focus", "database: topic of the conversation")
        for algo in runtime.engine:
            meter.wrap(algo, "match", f"algorithm {algo.number:02d} {algo.name}: match")
            meter.wrap(algo, "run", f"algorithm {algo.number:02d} {algo.name}: run")
        n, wall = await _talk(runtime, transport, 1, 700)
        out(f"\n{'part':52} {'ms/message':>10} {'share':>6} {'calls':>7}")
        for label, total in sorted(meter.total.items(), key=lambda x: -x[1])[:14]:
            out(f"{label:52} {1000 * total / n:10.3f} {100 * total / wall:5.1f}% {meter.calls[label]:7}")
        out("\nWeb research is not part of this: it adds the latency of the search provider (up to RCB_SEARCH_BUDGET seconds).")
        await runtime.stop()
