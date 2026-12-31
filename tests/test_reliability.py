# -*- coding: utf-8 -*-
"""Many people at once, outages, restarts and an existing database: nothing is lost, mixed up or shown to the wrong chat."""
import asyncio
import random
import re
import sqlite3
import tempfile
import unittest
from pathlib import Path

from benchmarks.harness import FakeTransport, Sim
from training.overlap import DATASETS, Sentences, forbidden

PETS = "رکس برفی ببری پشمک گندم نخودی فندق کشمش پسته بادوم زردآلو پنبه".split()


def group(i):
    return f"g0STRESS{i:08d}"


def private(i):
    return f"b0STRESS{i:08d}"


def person(i):
    return f"u0STRESS{i:08d}"


class Isolation(unittest.IsolatedAsyncioTestCase):
    async def test_facts_of_many_people_at_once_never_cross(self):
        """The same questions at the same time in private chats and groups: everybody hears only what they told in that chat."""
        async with Sim(transport=FakeTransport(latency=0.002)) as sim:
            await asyncio.gather(*(sim.post(private(i), person(i), f"اسم سگم {n}ه") for i, n in enumerate(PETS)))
            await asyncio.gather(*(sim.post(group(0), person(i), f"فالیتم اسم گربه‌م {n}ه") for i, n in enumerate(reversed(PETS))))
            await sim.settle()
            sim.clock.advance(seconds=30)
            del sim.transport.out[:]
            asked = [(private(i), person(i), "اسم سگم چی بود؟") for i in range(len(PETS))] + \
                    [(group(1), person(i), "فالیتم اسم سگم چی بود؟") for i in range(len(PETS))]
            random.Random(5).shuffle(asked)
            await asyncio.gather(*(sim.post(*a) for a in asked))
            await sim.settle()
            out = list(sim.transport.out)
        for i, name in enumerate(PETS):
            mine = " ".join(t for c, t, _ in out if c == private(i))
            self.assertIn(name, mine)
            self.assertFalse([n for n in PETS if n != name and n in mine], mine)
        elsewhere = [t for c, t, _ in out if c == group(1)]
        self.assertEqual(len(elsewhere), len(PETS))
        self.assertFalse([t for t in elsewhere if any(n in t for n in PETS)])

    async def test_what_somebody_wrote_is_quoted_to_them_in_that_chat_only(self):
        async with Sim() as sim:
            await sim.say(private(1), person(1), "کلیدمو گذاشتم تو کشوی آشپزخونه")
            await sim.say(group(1), person(2), "فالیتم کلیدمو گذاشتم زیر گلدون")
            sim.clock.advance(minutes=3)
            self.assertIn("کشو", await sim.ask(private(1), person(1), "کلیدمو کجا گذاشتم؟"))
            for chat, who in ((private(2), person(2)), (group(1), person(1)), (group(2), person(2))):
                reply = await sim.ask(chat, who, "فالیتم کلیدمو کجا گذاشتم؟")
                self.assertTrue(reply)
                self.assertNotRegex(reply, "کشو|گلدون")

    async def test_a_quote_is_gone_after_forgetting(self):
        async with Sim() as sim:
            await sim.say(private(1), person(1), "کلیدمو گذاشتم تو کشوی آشپزخونه")
            sim.store.forget_user(person(1))
            self.assertNotIn("کشو", await sim.ask(private(1), person(1), "کلیدمو کجا گذاشتم؟"))


class Load(unittest.IsolatedAsyncioTestCase):
    async def test_every_message_is_answered_once_and_in_order(self):
        async with Sim(transport=FakeTransport(latency=0.001)) as sim:
            async def talk(i):
                for n in range(1, 6):
                    await sim.post(private(i), person(i), f"{i + 10} ضربدر {n} چند میشه؟")
                    await asyncio.sleep(0.02)
            await asyncio.gather(*(talk(i) for i in range(25)))
            await sim.settle()
            self.assertEqual(sim.runtime.stats.counters.get("errors", 0), 0)
            self.assertEqual(sim.store.inbox_pending(), [])
            for i in range(25):
                text = " ".join(t for c, t, _ in sim.transport.out if c == private(i)).translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
                results, at = [(i + 10) * n for n in range(1, 6)], -1
                for r in results:
                    m = re.compile(rf"(?<!\d){r}(?!\d)").search(text, at + 1)
                    self.assertTrue(m, (i, r, text))
                    at = m.start()
            self.assertEqual(sim.store.conn.execute("PRAGMA integrity_check").fetchone()[0], "ok")

    async def test_the_same_update_from_several_tasks_is_answered_once(self):
        async with Sim() as sim:
            await asyncio.gather(*(sim.post(private(1), person(1), "پایتخت ژاپن کجاست؟", message_id="same") for _ in range(20)))
            await sim.settle()
            self.assertEqual(len(sim.transport.out), 1)


class Recovery(unittest.IsolatedAsyncioTestCase):
    async def test_answers_after_a_long_outage_without_a_restart(self):
        transport = FakeTransport(failures=4)
        async with Sim(transport=transport, send_attempts=1) as sim:
            sim.runtime.UNSENT_PAUSE = 0.02
            await sim.post(private(1), person(1), "پایتخت ژاپن کجاست؟")
            for _ in range(300):
                if transport.out:
                    break
                await asyncio.sleep(0.01)
            await sim.settle()
            self.assertEqual(len(transport.out), 1)
            self.assertIn("توکیو", transport.out[0][1])
            self.assertEqual(sim.store.inbox_pending(), [])

    async def test_an_answer_nobody_waits_for_is_given_up(self):
        transport = FakeTransport(failures=1)
        async with Sim(transport=transport, send_attempts=1) as sim:
            sim.runtime.UNSENT_PAUSE = 0.05
            await sim.post(private(1), person(1), "پایتخت ژاپن کجاست؟")
            await sim.settle()
            sim.clock.advance(days=2)
            await asyncio.sleep(0.15)
            await sim.settle()
            self.assertEqual((transport.out, sim.store.inbox_pending()), ([], []))

    async def test_an_outage_and_a_stop_leave_the_message_for_the_next_start(self):
        with tempfile.TemporaryDirectory() as folder:
            async with Sim(transport=FakeTransport(failures=9), data_dir=folder, send_attempts=1) as sim:
                await sim.post(private(1), person(1), "پایتخت ژاپن کجاست؟")
                await sim.settle()
            async with Sim(data_dir=folder) as sim:
                await sim.settle()
                self.assertEqual(len(sim.transport.out), 1)
                self.assertIn("توکیو", sim.transport.out[0][1])

    async def test_memory_and_history_of_an_earlier_run_are_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            async with Sim(data_dir=folder) as sim:
                await sim.say(private(1), person(1), "اسم سگم رکسه")
                await sim.say(private(1), person(1), "کلیدمو گذاشتم تو کشو")
            db = next(Path(folder).glob("*.db"))
            with sqlite3.connect(db) as c:
                before = c.execute("SELECT count(*) FROM messages").fetchone()[0]
            async with Sim(data_dir=folder) as sim:
                sim._n = 100                                    # Rubika never reuses a message id
                sim.clock.advance(minutes=5)
                self.assertIn("رکس", await sim.ask(private(1), person(1), "اسم سگم چی بود؟"))
                self.assertIn("کشو", await sim.ask(private(1), person(1), "کلیدمو کجا گذاشتم؟"))
                self.assertGreater(sim.store.conn.execute("SELECT count(*) FROM messages").fetchone()[0], before)


class Separation(unittest.TestCase):
    """The guard that keeps training rows away from evaluation rows."""

    def test_near_copies_are_recognised(self):
        known = Sentences(["فردا هوای شیراز چطوره"])
        for t in ("فردا هوای شیراز چطوره؟", "فردا هوای  شیراز چطورهه", "فردا، هوای شیراز چطوره"):
            self.assertIn(t, known)
        for t in ("فردا تهران بارونیه", "یه فیلم خوب معرفی کن"):
            self.assertNotIn(t, known)

    def test_the_versions_with_own_texts_are_all_covered(self):
        guard = forbidden(downloads=False)
        rows = [x.split("|")[-1] for x in (DATASETS / "v7" / "ways.txt").read_text(encoding="utf-8").splitlines() if x.startswith("held|")]
        self.assertGreater(len(rows), 50)
        self.assertEqual(sum(t not in guard for t in rows), 0)               # a number only: these rows are not to be read
