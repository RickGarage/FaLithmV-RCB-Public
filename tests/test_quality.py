# -*- coding: utf-8 -*-
"""Every failure found while improving quality after v1.1.0 (see benchmarks/datasets/v5): own memory, casual talk, spelling, dates."""
import re
import unittest
from datetime import datetime, timedelta
from pathlib import Path

from algorithm.algorithm_003_datetime import MONTHS, TEHRAN, named_day, to_jalali
from benchmarks.harness import Sim
from falithmv.boundary import split
from falithmv.fa_text import unglue
from falithmv.intent import model
from falithmv.remark import tone
from falithmv.segmenter import classify, segment
from falithmv.situations import mirror
from rcb.profile import extract_all
from rcb.selftalk import wanted

ROWS = [line.split("|") for line in (Path(__file__).parent / "told_and_asked.txt").read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]


class Bot(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.s = Sim()
        await self.s.__aenter__()

    async def asyncTearDown(self):
        engine = self.s.runtime.engine
        self.assertEqual([n for n, h in engine.health.items() if h["failures"]], [])
        await self.s.__aexit__(None, None, None)

    async def say(self, text, who="u0ALI0000001", chat=None):
        self.s.clock.advance(seconds=15)
        return await self.s.ask(chat or "b0" + who, who, text)


class Memory(Bot):
    async def test_what_was_told_is_found_again(self):
        for i, (told, asked, *answers) in enumerate(ROWS):
            who = f"u0USER{i:06d}"
            await self.say(told, who)
            reply = await self.say(asked, who) or ""
            with self.subTest(told=told, asked=asked):
                self.assertRegex(reply.replace("\u200c", "") + " " + reply, "|".join(answers))
        self.assertEqual(self.s.web.queries, [])                          # nothing about a person is looked up

    async def test_another_person_is_never_answered_from_it(self):
        await self.say("اسم سگم رکسه، گربم پیشی، طوطیم کاکلی")
        for asked in ("اسم سگم چیه؟", "گربم اسمش چی بود؟", "طوطیم کیه؟"):
            self.assertNotRegex(await self.say(asked, "u0SARA000001"), "رکس|پیشی|کاکلی")

    async def test_correction_replaces_and_deletion_removes(self):
        await self.say("اسم خرگوشم پشمکه")
        await self.say("نه ببخشید پنبه")
        reply = await self.say("اسم خرگوشم چیه")
        self.assertIn("پنبه", reply)
        self.assertNotIn("پشمک", reply)
        await self.say("دیگه لازم نیست اسم خرگوشم یادت بمونه")
        self.assertNotRegex(await self.say("اسم خرگوشم چیه"), "پنبه|پشمک")

    def test_talk_is_not_a_fact(self):
        for text in ("دمت گرم", "دمتون گرم", "قربونت برم", "قدم رنجه کردی", "امروز کلاس دارم", "حوصله ندارم", "دارم می‌رم باشگاه", "یه سوال دارم", "کارم سخته", "من کارم زیاده", "من گرفتارم",
                     "دو تا کار دارم", "بابام اومد", "خواهرم خیلی اذیت می‌کنه", "تیممون سه هیچ باخت", "گوشیم خرابه", "سگم خیلی بامزست", "گربم مریضه", "اگه سگ داشتم اسمش رو می‌ذاشتم رکس"):
            self.assertEqual(extract_all(text), [], text)

    def test_a_given_date_is_not_a_question_about_the_person(self):
        self.assertEqual(wanted("تولد من در بیست و سوم خرداد امسال چند شنبه میشود"), [])
        self.assertEqual(wanted("تولدم کیه")[0], "birthday")


class Casual(Bot):
    TONES = {
        "worry": ("بابام تصادف کرده بیمارستانه", "حال مادربزرگم بد شد بستریش کردن"), "alone": ("هیچکس حالمو نمیپرسه", "یه هفته‌ست با هیچکس حرف نزدم"),
        "confused": ("گیج شدم اصن", "من که سر در نمیارم از این قبض برق"), "astonished": ("نههه باورم نمیشه", "شاخ درآوردم وقتی شنیدم"), "at_last": ("بالاخره تموم شد این پروژه", "بالاخره بسته‌م رسید!!"),
        "bad_day": ("چه روز گندی بود", "چقدر این هفته کش اومده"), "again": ("دوباره پنچر شدم وسط اتوبان", "باز نت قطعه"), "left_over": ("هنوز کلی درس مونده",),
        "dare": ("شرط می‌بندم نمی‌تونی",), "poke": ("حالا یه بار جوابمو دادی مغرور نشو", "تو که حواست نیست"), "kind": ("تو از رفیقام بیشتر به حرفم گوش میدی",), "promised": ("مگه نگفتی یادت میمونه؟",),
        "rival": ("یخچالمون از من بیشتر حرف میزنه",), "blow": ("از شرکت انداختنم بیرون", "سگم از پیشم رفت", "تو آزمون رانندگی رد شدم", "میخندم ولی از درون داغونم"), "win": ("قبولم کردن!", "گواهینامه‌مو گرفتمممم", "تیممون رفت فینال"), "gasp": ("چیییی؟!", "اوه اوه چی شد یهو"),
        "hassle": ("این پرینتر روانیم کرده", "پشت سرم حرف درآوردن"), "guess": ("حدس بزن تو جیبم چیه",), "absurd": ("مغزم فقط ساعت ۳ شب کار میکنه",), "special": ("بوی نون تازه بهترین بوی دنیاست", "پنجشنبه‌ها یه جور دیگه‌ست")}

    def test_tone_of_a_remark(self):
        for wanted_tone, texts in self.TONES.items():
            for text in texts:
                self.assertEqual(tone(text)[0], wanted_tone, text)

    def test_plain_remarks_and_questions_have_no_tone(self):
        for text in ("رفتم مدرسه", "رد شدم از خیابون", "بابا کمکم کرد", "عجب", "نه", "امشب مهمون داریم", "همسایه‌مون آدم خوبیه", "دوباره دارم میرم باشگاه", "پایتخت ژاپن کجاست؟", "ساعت چنده", "باورم نمیشه قبول شدم", "کتاب خیلی خوبی بود"):
            self.assertEqual(tone(text)[0], "", text)

    async def test_sorrow_is_never_answered_with_a_joke(self):
        for i, text in enumerate(self.TONES["worry"] + self.TONES["alone"] + self.TONES["blow"] + ("امروز بدجوری دلم گرفته",)):
            for j in range(4):
                self.assertNotRegex(await self.say(text, f"u0SAD{i}{j}000001"), "😂|😄|😏|مبارک|ایول")

    async def test_an_unknown_remark_gets_no_emoji(self):
        for i in range(12):
            self.assertNotRegex(await self.say("مادربزرگم دیروز از شهرستان برگشت خونه", f"u0PLAIN{i:02d}00001"), "😂|😄|😏")

    async def test_what_comes_after_but_counts(self):
        self.assertNotRegex(await self.say("خسته‌ام ولی خیلی خوش گذشت"), "درکت|سخت")

    async def test_one_joke_gets_one_reaction(self):
        self.assertLessEqual(len((await self.say("حقوقم اومد، سلام کرد رفت")).split()), 12)

    async def test_sarcasm_is_not_agreed_with(self):
        self.assertNotRegex(await self.say("چه عالی، سه ساعت تو صف بودم آخرشم تعطیل بود"), "باحاله|موافقم|قابل نداشت")

    def test_a_group_is_spoken_to_as_a_group(self):
        self.assertNotIn("تو ", mirror("ما رفتیم شمال") + " ")
        self.assertEqual(mirror("فک کنم باتریت تموم شده"), "")
        self.assertEqual(mirror("امروز لازمه همراه خودم چتر بردارم"), "")

    async def test_goodbyes(self):
        for i, text in enumerate(("ما رفتیم فعلا", "من دیگه برم", "خب من رفتم فعلا", "بابای تا فردا", "خدا نگه دار")):
            self.assertRegex(await self.say(text, f"u0BYE{i}000001"), "فعلا|خداحافظ|می‌بینمت|بای|مراقب|شب|برو|سلامت", text)


class Understanding(Bot):
    def test_remarks_stay_in_one_piece(self):
        for text in ("قورمه سبزی مامانم یه چیز دیگه‌ست", "چایی بعد ناهار یه چیز دیگه‌ست"):
            self.assertEqual(len(segment(text)), 1, text)
            self.assertEqual(len(split(text)), 1, text)
        self.assertEqual(len(segment("ساعت چنده یه چیز دیگه پایتخت ژاپن کجاست")), 2)
        self.assertEqual(classify("بالاخره فهمیدم چرا نمیشد"), "statement")
        self.assertEqual(segment("رفیق صمیمیم کاوه‌ست")[0].text, "رفیق صمیمیم کاوه‌ست")

    def test_long_messages_are_cut_and_dates_are_not(self):
        parts = lambda t: [x.text for x in segment(t)]                                     # noqa: E731
        self.assertEqual(parts("ساعت چنده یه آهنگ بذار"), ["ساعت چنده", "یه آهنگ بذار"])
        self.assertEqual(parts("هوا چطوره یه جوک بگو"), ["هوا چطوره", "یه جوک بگو"])
        self.assertEqual(parts("صد و بیست ضربدر دو و هوای تهران"), ["صد و بیست ضربدر دو", "هوای تهران"])
        for text in ("تاریخ بیست و هشت اسفند یک قرار تکراری برای تولد ماهان بساز", "ساعت ۵ و ده دقیقه", "هدفت چیه از این کار"):
            self.assertEqual(parts(text), [text])

    async def test_an_ill_pet_is_nobody_elses_business(self):
        for text in ("گربم مریضه", "مامانم کجاست", "طوطیم حرف نمی‌زنه"):
            await self.say(text)
        self.assertEqual(self.s.web.queries, [])

    def test_words_run_together_or_borrowed(self):
        known = model().vocabulary
        for text, fixed in (("هواچطوره؟", "هوا چطوره؟"), ("سعت چندع", "ساعت چنده"), ("یه movie خوب suggest کن", "یه فیلم خوب پیشنهاد کن")):
            self.assertEqual(unglue(text, known), fixed)
        for text in ("شجاع باش", "time.sleep در پایتون چیه", "game", "تاریخچه‌ی هنر", "@movie_bot رو دیدی"):
            self.assertEqual(unglue(text, known), text)

    async def test_questions_about_the_bot_are_not_unknown(self):
        for text, wanted_words in (("کی ساختتت؟", "برنامه|آدم|متن‌باز"), ("از چه مهارت هایی برخورداری", "هوا|حساب|وب"), ("چه وظایفی بر عهده داری", "هوا|حساب|وب"), ("درباره خودت توضیح بده", "الگوریتم|ربات"), ("از کِی وجود داری", "الگوریتم|متن‌باز")):
            self.assertRegex(await self.say(text), wanted_words, text)

    async def test_small_requests(self):
        self.assertIn("۵۶", await self.say("۸ در ۷ چنده؟"))
        self.assertIn("چتر", await self.say("امروز لازمه همراه خودم چتر بردارم"))

    async def test_is_it_friday(self):
        self.assertRegex(await self.say("عه مگه امروز جمعه نبود؟"), r"^(?:نه|آره|درسته)")

    def test_every_solar_date_is_found(self):
        start = datetime(2023, 1, 1, tzinfo=TEHRAN)
        for i in range(0, 2600, 3):
            day = start + timedelta(days=i)
            y, m, d = to_jalali(day.year, day.month, day.day)
            self.assertEqual(named_day(start, f"{d} {MONTHS[m - 1]} {y}").date(), day.date())
        now = datetime(2026, 12, 30, tzinfo=TEHRAN)
        self.assertEqual(str(named_day(now, "بیست و سوم خرداد امسال").date()), "2026-06-13")
        self.assertIsNone(named_day(now, "سی و دوم خرداد"))
        self.assertIsNone(named_day(now, "فردا چند شنبه است"))


if __name__ == "__main__":
    unittest.main()
