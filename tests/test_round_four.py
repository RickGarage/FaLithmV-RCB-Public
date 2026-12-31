# -*- coding: utf-8 -*-
"""Round 4: what a sentence is for, days of a forecast, the calendar, and messages with many questions. Checked is what a reply does."""
import re
import unittest
from datetime import date

from benchmarks.harness import Sim
from falithmv.horizon import FURTHEST, meant
from falithmv.purpose import purpose
from falithmv.segmenter import segment

A, HOME, GROUP = "u0ROUNDFOUR00001", "b0ROUNDFOUR00001", "g0ROUNDFOUR00001"


class Bot(unittest.IsolatedAsyncioTestCase):
    async def talk(self, *texts, web=None):
        async with Sim(web=web) if web else Sim() as sim:
            seen, original = [], sim.runtime.engine.ask
            sim.runtime.engine.ask = lambda *a: seen.append(original(*a)) or seen[-1]
            for t in texts:
                seen.clear()
                reply = await sim.ask(HOME, A, t)
                sim.clock.advance(seconds=20)
            return reply or "", [s for r in seen for s in r["segments"]], sim


class Purpose(Bot):
    def test_what_it_is_for(self):
        for text, want in (("یه چیزی بگم؟", "opens"), ("دیشب یه اتفاق عجیب افتاد", "opens"), ("یه خبر خوب دارم", "opens_good"), ("میشه یه کم باهام حرف بزنی؟", "company"),
                           ("راجع به فوتبال حرف بزنیم", "topic"), ("فقط خواستم بگم رسیدم", "informs"), ("شاید اخراجم کنن", "feared"), ("دارم پیانو یاد می‌گیرم", "begins"),
                           ("نمره‌م شد نوزده", "scored_high"), ("نمره‌م شد هفت", "scored_low"), ("دلم برای بابام تنگ شده", "longs"),
                           # and what is none of these
                           ("یه جوک بگو", ""), ("یه لیوان آب خوردم", ""), ("دعوا شروع کردم", ""), ("خبر داری ساعت چنده", ""), ("شاید برم بیرون", ""), ("کتاب رو خوندم", "")):
            with self.subTest(text=text):
                self.assertEqual(purpose(text), want)

    async def test_an_offer_to_tell_gets_no_joke(self):
        for text in ("یه چیزی بگم؟", "می‌خوام یه چیزی بهت بگم"):
            self.assertEqual((await self.talk(text))[1][0]["data"]["key"], "opens")

    async def test_what_begins_is_still_remembered(self):
        reply = (await self.talk("دارم آشپزی یاد می‌گیرم", "درباره من چی می‌دونی؟"))[0]
        self.assertIn("آشپزی", reply)

    async def test_a_fact_is_no_feeling(self):
        for text in ("کسی خونه نیست", "رفتم نون خریدم", "فکر کنم فردا نرسم"):
            reply, parts, _ = await self.talk(text)
            with self.subTest(text=text, reply=reply):
                self.assertEqual(parts[0]["intent"], "chitchat")
                self.assertNotRegex(reply, "متأسف|مبارک|سخته|دلم گرفت|خوش بگذره|موفق باشی|ایول")


class Forecast(Bot):
    def test_days(self):
        monday = date(2026, 12, 21)
        for text, want in (("هوای فردا", (1, 1)), ("پس‌فردا چتر ببرم", (2, 2)), ("شنبه هوا چطوره", (5, 5)), ("آخر هفته بارون میاد", (3, 4)), ("هفته آینده هوا چطوره", (5, 11)),
                           ("سه روز دیگه هوا چطوره", (3, 3)), ("شنبه هفته بعد", (5, 5)), ("دیروز هوا چطور بود", (-1, -1))):
            with self.subTest(text=text):
                self.assertEqual(tuple(meant(text, monday)[:2]), want)
        self.assertGreater(meant("ماه بعد هوا چطوره", monday).first, FURTHEST)
        self.assertIsNone(meant("هوای تهران چطوره", monday))

    async def test_a_day_that_is_not_forecast_gets_no_present_weather(self):
        for text in ("ماه بعد هوای تهران چطوره؟", "دیروز هوای تهران چطور بود؟"):
            reply, parts, _ = await self.talk(text)
            self.assertEqual(parts[0]["data"]["key"], "weather_limit")
            self.assertNotRegex(reply, r"[۰-۹\d]+ درجه")

    async def test_the_day_asked_for(self):
        reply = (await self.talk("پس‌فردا هوای شیراز چطوره؟"))[0]
        self.assertRegex(reply, "۱۴.*۲۶|۲۶.*۱۴")                      # the third day of the simulated service
        self.assertRegex((await self.talk("هوای تهران چطوره؟", "فردا چی؟"))[0], "تهران")

    async def test_a_missing_day_is_not_made_up(self):
        from benchmarks.fakeweb import FakeWeb

        class Short(FakeWeb):
            def get_json(self, url, **kw):
                got = super().get_json(url, **kw)
                if "daily" in got:
                    got["daily"] = {k: v[:1] for k, v in got["daily"].items()}
                return got
        reply = (await self.talk("پس‌فردا هوای شیراز چطوره؟", web=Short()))[0]
        self.assertNotIn("درجه", reply)

    async def test_the_group_stays_undisturbed(self):
        async with Sim() as sim:
            for t in ("الان بیرون چقدر گرمه", "امروز ژاکت لازم دارم یا کاپشن", "هفته بعد هوا سرد میشه", "یه چیزی بگم؟", "امروز یه اتفاق عجیب افتاد"):
                self.assertEqual(await sim.say(GROUP, A, t), [], t)


class Calendar(Bot):
    async def test_no_present_time_for_another_question(self):
        now = re.compile(r"^(?:الان |ساعت )?[۰-۹]{1,2}:[۰-۹]{2}")
        for text in ("فاصله زمانی تهران و توکیو چقدره؟", "چند روز تا پایان امسال مونده؟"):
            reply = (await self.talk(text))[0]
            self.assertNotRegex(reply, now, text)
            self.assertNotIn("-", reply)

    async def test_what_was_told_beats_the_calendar(self):
        self.assertIn("سه‌شنبه‌ها", (await self.talk("سه‌شنبه‌ها کلاس زبان دارم", "کلاس زبانم چه روزیه؟"))[0])


class ManyQuestions(Bot):
    def test_one_wish_stays_whole(self):
        for text, n in (("راستی درباره پرتقال و موز یه جوک بگو", 1), ("فاصله زمانی تهران و توکیو چقدره", 1), ("یه جوک بگو، ساعت چنده، پایتخت ژاپن کجاست", 3)):
            with self.subTest(text=text):
                self.assertEqual(len(segment(text)), n)

    async def test_what_cannot_be_answered_is_named(self):
        from benchmarks.fakeweb import FakeWeb
        reply = (await self.talk("پایتخت ژاپن کجاست؟\nمخترع تلفن کیه؟\nجمعیت ایران چقدره؟\n۵ ضربدر ۶ چند میشه؟", web=FakeWeb(fail=True)))[0]
        self.assertIn("۳۰", reply)
        for name in ("ژاپن", "تلفن", "ایران"):
            self.assertIn(name, reply)

    async def test_the_same_question_twice_has_one_answer(self):
        reply = (await self.talk("پایتخت ژاپن کجاست؟\n۵ ضربدر ۶ چند میشه؟\nپایتخت ژاپن کجاست؟"))[0]
        self.assertEqual(reply.count("توکیو"), 1)


if __name__ == "__main__":
    unittest.main()
