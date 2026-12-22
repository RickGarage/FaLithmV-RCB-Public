# -*- coding: utf-8 -*-
"""Latency, throughput and resources. Internal processing, simulated web and simulated Rubika latency are kept apart."""
import asyncio
import os
import resource
import tempfile
import time
from pathlib import Path

from falithmv.config import Config

from .fakeweb import FakeWeb
from .harness import FakeTransport, Sim
from .metrics import pct

U, P = "u0PERF0000000001", "b0PERF0000000001"
TURNS = {
    "greeting": "سلام", "calc": "۱۲ ضربدر ۸ چند میشه؟", "knowledge_cached": "پایتخت ژاپن کجاست؟",
    "five_intents": "ساعت چنده؟ پایتخت ژاپن کجاست؟ ۲ + ۲ چنده؟ جمعیت ایران چقدره؟ تو کی هستی؟",
}


def spread(ms):
    return {"n": len(ms), "p50_ms": round(pct(ms, 50), 2), "p95_ms": round(pct(ms, 95), 2), "p99_ms": round(pct(ms, 99), 2)}


async def timed(sim, chat, who, text):
    t = time.perf_counter()
    await sim.say(chat, who, text)
    return (time.perf_counter() - t) * 1000


async def load_test(users, per_user, data_dir):
    """``users`` people in as many private chats write at the same time; every message is a separate turn."""
    engine = Config(db_path=str(Path(data_dir) / f"k{users}.db"))
    done, start = {}, {}

    class Timed(FakeTransport):
        async def send(self, chat_id, text, reply_to=""):
            done.setdefault(chat_id, []).append(time.perf_counter())
            return await super().send(chat_id, text, reply_to)
    async with Sim(Timed(), data_dir=os.path.join(data_dir, str(users)), engine=engine, batch_window=0.0, concurrency=8) as sim:
        for text in TURNS.values():
            await sim.say(P, U, text)
        done.clear()
        texts, lat = list(TURNS.values()), []

        async def user(i):
            chat, who = f"b0LOAD{i:010d}", f"u0LOAD{i:010d}"
            for k in range(per_user):
                start[chat] = time.perf_counter()
                await sim.post(chat, who, texts[(i + k) % len(texts)])
                while len(done.get(chat, ())) <= k:
                    await asyncio.sleep(0.0005)
                lat.append((done[chat][k] - start[chat]) * 1000)
        t, cpu = time.perf_counter(), time.process_time()
        await asyncio.gather(*(user(i) for i in range(users)))
        wall = time.perf_counter() - t
        return {**spread(lat), "turns_per_second": round(users * per_user / wall, 1), "cpu_percent_of_one_core": round(100 * (time.process_time() - cpu) / wall),
                "errors": sim.runtime.stats.counters.get("errors", 0), "lost": users * per_user - len(lat)}


async def run():
    out = {}
    with tempfile.TemporaryDirectory() as tmp:
        async with Sim(data_dir=os.path.join(tmp, "a"), engine=Config(db_path=os.path.join(tmp, "k.db")), batch_window=0.0) as sim:
            await sim.say(P, U, TURNS["five_intents"])
            out["internal_turn"] = {}
            for k, t in TURNS.items():
                out["internal_turn"][k] = spread([await timed(sim, P, U, t) for _ in range(200)])
            inspect = []
            for _ in range(500):
                t = time.perf_counter()
                sim.runtime.gateway.inspect(TURNS["five_intents"])
                inspect.append((time.perf_counter() - t) * 1000)
            out["gateway"] = spread(inspect)
            writes, reads, ingest = [], [], []
            for i in range(500):
                t = time.perf_counter()
                sim.store.add_message("g0PERF0000000001", f"x{i}", U, "user", time.time(), "متن آزمایشی برای پایگاه داده")
                writes.append((time.perf_counter() - t) * 1000)
                t = time.perf_counter()
                sim.store.recent("g0PERF0000000001", 30)
                reads.append((time.perf_counter() - t) * 1000)
            for i in range(300):
                t = time.perf_counter()
                await sim.post("g0PERF0000000002", U, f"این باگ پایتون شماره {i} رو درست کردم")
                ingest.append((time.perf_counter() - t) * 1000)
            out["database"] = {"write": spread(writes), "read_30_messages": spread(reads)}
            out["silent_group_message"] = spread(ingest)
        async with Sim(data_dir=os.path.join(tmp, "b"), batch_window=0.0, web=FakeWeb(latency=0.1)) as sim:
            out["four_researches_100ms_web_ms"] = round(await timed(
                sim, P, U, "پایتخت ژاپن کجاست؟ پایتخت فرانسه کجاست؟ پایتخت آلمان کجاست؟ پایتخت مصر کجاست؟"))
        async with Sim(FakeTransport(latency=0.15), data_dir=os.path.join(tmp, "c"), batch_window=0.0) as sim:
            out["calc_with_150ms_rubika_ms"] = round(await timed(sim, P, U, TURNS["calc"]))
        async with Sim(data_dir=os.path.join(tmp, "d")) as sim:
            out["with_default_batching_ms"] = None
            sim.runtime.batcher.window = 1.2
            out["with_default_batching_ms"] = {"statement_or_greeting": round(await timed(sim, P, U, "سلام")),
                                               "finished_question": round(await timed(sim, P, U, TURNS["calc"]))}
        out["concurrent_users"] = {str(n): await load_test(n, 8, tmp) for n in (1, 5, 10, 25, 50)}
        # network outage: replies wait and are delivered exactly once
        async with Sim(FakeTransport(failures=3), data_dir=os.path.join(tmp, "e")) as sim:
            t = time.perf_counter()
            r = await sim.say(P, U, TURNS["calc"])
            out["recovery"] = {"send_failures_before_success": 3, "delivered": len(r), "seconds": round(time.perf_counter() - t, 2)}
        # crash with an unanswered message: the next start answers it
        d = os.path.join(tmp, "f")
        first = Sim(FakeTransport(failures=99), data_dir=d, send_attempts=1)
        async with first:
            await first.say(P, U, TURNS["calc"])
        async with Sim(data_dir=d) as sim:
            await sim.settle()
            out["recovery"]["answered_after_restart"] = len(sim.transport.out)
    out["peak_rss_mb"] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    return out
