# -*- coding: utf-8 -*-
"""Failures found with the development part of benchmarks/datasets/v6: when to search, talk about the bot itself,
several questions about one thing, the whole life of a remembered fact, remarks nobody asked anything with."""
import unittest

from falithmv.fa_text import normalize, unglue
from falithmv.followup import Focus, asks_about_it, bare_act, introduces
from falithmv.intent import model
from falithmv.need import asks_the_way, is_ours, is_yours, names_a_topic
from falithmv.remark import tone
from falithmv.segmenter import classify, segment
from falithmv.situations import mirror
from rcb.profile import extract_all
from tests.test_quality import Bot

JAPAN = Focus(subject="ژاپن", relation="capital", value="توکیو", kind="knowledge")


class Routed(Bot):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        engine, self.seen = self.s.runtime.engine, []
        ask = engine.ask
        engine.ask = lambda *a: self.seen.append(ask(*a)) or self.seen[-1]

    async def intents(self, text, **more):
        self.seen.clear()
        self.s.web.queries.clear()
        await self.say(text, **more)
        return [(s["intent"], s["resolved"]) for s in self.seen[-1]["segments"]]


class WhenToSearch(Routed):
    async def test_ways_topics_and_news_are_looked_up(self):
        for text in ("چطوری قورمه سبزی بپزم", "تعداد مردم ایران", "مزایای انرژی خورشیدی", "آخرین اخبار را می‌خواهم"):
            with self.subTest(text=text):
                self.assertEqual([i for i, _ in await self.intents(text)], ["knowledge"])

    async def test_what_only_people_here_know_is_not(self):
        for text in ("مامانت چطوره", "معلم ریاضی چرا اینجوریه", "اسم بچم آرتینه", "چطوری باهاش آشتی کنم", "کارم حسابداریه"):
            await self.intents(text)
            with self.subTest(text=text):
                self.assertEqual(self.s.web.queries, [])

    def test_the_signs(self):
        self.assertTrue(asks_the_way("چطوری استیک بپزم", 0.9))
        self.assertFalse(asks_the_way("چطوری بهش بگم", 0.9))
        self.assertTrue(is_yours("مامانت چطوره"))
        self.assertTrue(is_ours("اسم بچم آرتینه"))
        self.assertFalse(names_a_topic("نقش بازی می‌کنم"))


class TypedInAHurry(Routed):
    async def test_the_usual_spellings(self):
        for text, intent in (("دلار چن شده", "knowledge"), ("رونالدو چن سالشه", "knowledge"), ("چرا اسمون ابیه", "knowledge"), ("هواا چطورهه", "weather"), ("سات چنده", "datetime"),
                             ("حوصلم سر رفته", "emotion"), ("پایتون چیه داداش", "knowledge"), ("میدونی پایتخت استرالیا کجاست؟", "knowledge"), ("مخترع تلفن کیه", "knowledge"),
                             ("نفت از کجا میاد", "knowledge"), ("بیکاری؟", "chitchat"), ("خب که چی", "chitchat"), ("به تو چه", "chitchat"), ("چرا قهری", "chitchat"), ("چه گندی زدم امروز", "chitchat")):
            with self.subTest(text=text):
                self.assertEqual([i for i, _ in await self.intents(text)], [intent])

    async def test_who_is_spoken_to_is_not_searched_for(self):
        self.assertEqual([asked for _, asked in await self.intents("بلاکچین چیه حاجی")], ["بلاکچین چیه"])
        self.assertFalse([q for q in self.s.web.queries if "حاجی" in q])

    async def test_a_sound_in_the_house_is_not_looked_up(self):
        await self.intents("صدا از کجا میاد")
        self.assertEqual(self.s.web.queries, [])

    async def test_endearments_are_not_echoed(self):
        self.assertNotIn("فدات شی", await self.say("فدات شم"))
        self.assertEqual(mirror("من دارم دیوونه میشم"), "تو داری دیوونه میشی")

    def test_words_that_only_look_misspelt(self):
        for text in ("اقامت در امارات", "ادمین کیه", "الله", "تب دارم"):
            self.assertEqual(unglue(text, model().vocabulary), text)
        self.assertEqual(unglue("اخرین اخبار", model().vocabulary), "آخرین اخبار")


class TalkAboutTheBot(Routed):
    async def test_it_is_not_unknown_and_not_searched(self):
        for text, wanted in (("چیکار میکنی؟", {"social"}), ("داری چیکار می‌کنی", {"social"}), ("نه بابا جدی؟", {"chitchat"}), ("این چه وضعشه", {"chitchat"}),
                             ("این حرفا رو از کجات در میاری", {"chitchat"}), ("چرا همش تکراری جواب میدی", {"chitchat"}), ("چی شد پس؟", {"clarify", "conversation"}),
                             ("میشه هم توضیح بدی هم بگی چجوری درستش کنم؟", {"clarify", "conversation"}), ("همین؟", {"chitchat"}), ("مغزت آکبنده؟", {"chitchat"}),
                             ("چطور میتونی کمک کنی", {"identity"}), ("چه مهارتی داری", {"identity"})):
            with self.subTest(text=text):
                got = await self.intents(text, who=f"u0ASK{abs(hash(text)) % 10 ** 7:07d}")
                self.assertLessEqual({i for i, _ in got}, wanted)
                self.assertEqual(self.s.web.queries, [])

    async def test_how_it_ended_is_asked_about_what_was_told(self):
        await self.say("گوشیم افتاد تو آب")
        self.assertIn("گوشیم افتاد تو آب", await self.say("خب چی شد پس؟"))

    def test_indignation_has_only_the_form_of_a_question(self):
        self.assertEqual(classify("این چه وضعشه"), "statement")
        self.assertEqual(classify("این چه رنگیه"), "question")
        self.assertEqual(tone("این چه طرز جواب دادنه")[0], "outrage")
        self.assertEqual(tone("واو چه جواب مفیدی واقعا")[0], "thanks_not")

    async def test_a_job_that_begins_like_a_skill(self):
        self.assertEqual([i for i, _ in await self.intents("کارم حسابداریه")], ["user_memory"])


class SeveralQuestions(Routed):
    async def test_the_shared_thing_is_carried_on(self):
        for text, wanted in (
                ("هم ژاپن رو معرفی کن، هم بگو پایتختش چیه و زبانشون چیه.", ["ژاپن چیست", "پایتخت ژاپن", "زبان رسمی ژاپن"]),
                ("پایتخت مصر کجاست و چند نفر جمعیت داره", ["پایتخت مصر", "جمعیت مصر"]),
                ("لطفاً کانادا را معرفی کنید و بگویید پایتخت آن کجاست.", ["کانادا", "پایتخت کانادا"]),
                ("فتوسنتز چیه و چجوری کار میکنه؟", ["فتوسنتز", "فتوسنتز چجوری کار"]),
                ("فیل چند سال عمر میکنه و چی میخوره", ["فیل", "فیل چی میخوره"]),
                ("واحد پول هند، چین و ژاپن", ["هند", "چین", "ژاپن"])):
            got = await self.intents(text)
            with self.subTest(text=text):
                self.assertEqual([i for i, _ in got], ["knowledge"] * len(wanted))
                for (_, asked), part in zip(got, wanted):
                    self.assertTrue(all(w in asked for w in part.split()), asked)

    async def test_two_days_share_one_city(self):
        got = await self.intents("هوای تبریز امروز و فردا چطوره؟")
        self.assertEqual([i for i, _ in got], ["weather"] * 2)
        self.assertTrue(all("تبریز" in asked for _, asked in got))

    async def test_questions_without_a_subject_are_not_searched(self):
        got = await self.intents("قیمتش چنده، از کجا بخرمش و ارزش خرید داره؟")
        self.assertEqual(len(got), 3)
        self.assertEqual(self.s.web.queries, [])

    def test_what_stays_in_one_piece(self):
        for text in ("زبان بدن و ارتباط", "پایتخت بوسنی و هرزگوین", "چرا نمیاد و حرف نمیزنه؟", "چیا ازم یادته؟"):
            with self.subTest(text=text):
                self.assertEqual(len(segment(normalize(text))), 1)

    def test_what_a_question_about_it_needs(self):
        self.assertEqual(asks_about_it("چند نفر جمعیت داره؟", JAPAN), "جمعیت ژاپن چقدره؟")
        self.assertEqual(asks_about_it("پایتخت آن کجاست", JAPAN), "پایتخت ژاپن کجاست")
        self.assertEqual(asks_about_it("چجوری کار میکنه", Focus()), "")
        self.assertEqual(introduces("ژاپن رو معرفی کن"), "ژاپن چیست")
        for text in ("خودت رو معرفی کن", "یه فیلم معرفی کن", "پروژه‌مون رو معرفی کن"):
            self.assertEqual(introduces(text), "", text)
        self.assertEqual(bare_act("چطور میتونی کمک کنی"), "")


class LifeOfAFact(Bot):
    async def ask(self, text, wanted, never="هیچ‌وقت", who="u0ALI0000001"):
        reply = await self.say(text, who)
        self.assertRegex(reply, wanted, text)
        self.assertNotRegex(reply, never, text)

    async def test_several_facts_of_one_message(self):
        await self.say("قبلا یزد بودم ولی الان تو کاشان زندگی می‌کنم و کارم حسابداریه")
        await self.ask("کجا زندگی می‌کنم؟", "کاشان", "یزد")
        await self.ask("شغلم چیه؟", "حسابدار")

    async def test_somebody_who_moved(self):
        await self.say("من تو سمنان زندگی می‌کنم")
        await self.say("خونه‌مو عوض کردم رفتم بابل")
        await self.ask("کجا زندگی می‌کنم؟", "بابل", "سمنان")

    async def test_a_new_name_keeps_the_others(self):
        await self.say("اسم سگم رکسه و اسم گربه‌م لوسیه")
        await self.say("اسم سگمو عوض کردیم شد هاچی")
        await self.ask("اسم سگم چیه؟", "هاچی", "رکس")
        await self.ask("اسم گربه‌م چیه؟", "لوسی")

    async def test_two_things_asked_together(self):
        await self.say("اسم سگم رکسه")
        await self.say("اسم طوطیم کاکلیه")
        await self.ask("اسم سگ و طوطیم چیه؟", "(?s)رکس.*کاکلی")

    async def test_everything_known_is_listed(self):
        await self.say("من مکانیکم")
        await self.say("اسم بچم آرتینه")
        await self.ask("چیا ازم یادته؟", "(?s)مکانیک.*آرتین|آرتین.*مکانیک")

    async def test_what_others_call_somebody(self):
        await self.say("همه بهم میگن فندق")
        await self.ask("بهم چی میگن؟", "فندق")

    async def test_deleting_one_fact(self):
        await self.say("من ۲۷ سالمه")
        await self.say("اسم سگم رکسه")
        await self.say("سنمو یادت بره")
        self.assertNotIn("۲۷", await self.say("من چند سالمه؟"))
        await self.ask("اسم سگم چیه؟", "رکس")

    async def test_nobody_else_gets_it(self):
        await self.say("همه بهم میگن فندق")
        for text in ("بهم چی میگن؟", "چیا ازم یادته؟", "کجا زندگی می‌کنم؟"):
            self.assertNotIn("فندق", await self.say(text, "u0SARA000001"))

    def test_what_is_no_fact(self):
        for text in ("اسمم سوپرمنه 😂", "رفتم اصفهان خوش گذشت", "کارم سخته", "نمیدونم اسم سگم چیه"):
            self.assertEqual(extract_all(text), [], text)

    def test_indirect_facts(self):
        for text, kind, value in (("موتورم یه هوندا ۱۲۵ قرمزه", "own:موتور", "هوندا"), ("من آتش‌نشانم", "job", "نشان"), ("رکس صداش می‌کنیم سگمونو", "pet:سگ", "رکس"), ("اسم ماشینم رخشه", "own:ماشین", "رخش")):
            got = extract_all(text)
            with self.subTest(text=text):
                self.assertEqual(len(got), 1)
                self.assertTrue(got[0][0].partition(":")[2] == kind.partition(":")[2] and value in got[0][1], got)


class Remarks(Routed):
    async def test_nobody_asked_for_the_weather_or_the_time(self):
        for text in ("هوا خیلی گرمه", "هنوز چهار ساعت مونده"):
            with self.subTest(text=text):
                self.assertEqual([i for i, _ in await self.intents(text)], ["chitchat"])
        self.assertEqual([i for i, _ in await self.intents("هوا چطوره")], ["weather"])

    async def test_praise_of_others_is_not_taken_personally(self):
        self.assertNotRegex(await self.say("فیل‌ها حافظه‌ی خوبی دارن"), "لطف|معرفت|انرژی|مرسی")

    def test_said_back_in_the_second_person(self):
        self.assertEqual(mirror("خونه‌مون سرده"), "خونه‌تون سرده")
        self.assertEqual(mirror("من هر وقت چتر میبرم آفتابی میشه"), "تو هر وقت چتر میبری آفتابی میشه")

    async def test_their_own_things_are_never_echoed_in_the_first_person(self):
        for text in ("امروز بهترین روز عمرمه", "کوچه‌مون شبا خیلی ساکته"):
            self.assertNotRegex(await self.say(text), "عمرمه|کوچه‌مون")
