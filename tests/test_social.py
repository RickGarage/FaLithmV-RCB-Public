# -*- coding: utf-8 -*-
"""Personal facts, projects, member behavior, server knowledge and casual talk, end to end with a simulated messenger."""
import json
import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from benchmarks.harness import Sim, recommend
from falithmv import FaLithmV
from falithmv.config import Config
from rcb.behavior import signals
from rcb.config import ConfigError, Settings
from rcb.memory import Principal
from rcb.persona import BANK
from rcb.store import MIGRATIONS, Store

ALI, SARA, REZA = "u0ALI00000000001", "u0SARA0000000001", "u0REZA0000000001"
P, P2, G, G2 = "b0ALIPRIVATE0001", "b0SARAPRIVATE001", "g0GROUPONE000001", "g0GROUPTWO000001"
DAY = 86400


class Case(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.s = Sim(emoji=0.0, humor=0.0)
        await self.s.__aenter__()
        self.addAsyncCleanup(self.s.__aexit__, None, None, None)

    def tearDown(self):
        health = self.s.runtime.engine.health if hasattr(self, "s") else {}
        self.assertFalse({n: h for n, h in health.items() if h["failures"]}, "an algorithm raised an exception")

    async def names(self, *groups):
        for g in groups:
            for who, name in ((ALI, "علی"), (SARA, "سارا"), (REZA, "رضا")):
                await self.s.say(g, who, f"من {name} هستم")

    async def talk(self, who, text, reply_to="", chat=G, gap=40):
        mid = await self.s.post(chat, who, text, reply_to)
        self.s.clock.advance(seconds=gap)
        return mid


class PersonalMemory(Case):
    async def test_a_fact_is_learned_and_recalled_without_searching(self):
        await self.s.say(P, ALI, "اسم سگم رکس هست")
        for question in ("اسم سگم چی بود؟", "سگم اسمش چیه؟", "یادته اسم سگم چی بود؟"):
            self.assertIn("رکس", await self.s.ask(P, ALI, question), question)
        self.assertEqual(self.s.web.queries, [])

    async def test_spoken_forms(self):
        for i, (said, asked, value) in enumerate((("اسم سگم رکسه", "اسم سگم چیه؟", "رکس"), ("یه گربه دارم اسمش لوناست", "اسم گربه‌م چی بود؟", "لونا"),
                                                  ("سگم اسمش پنبه‌ست", "اسم سگم چیه؟", "پنبه"), ("رنگ مورد علاقه‌م آبیه", "رنگ مورد علاقه‌م چی بود؟", "آبی"),
                                                  ("سگم ۳ سالشه", "سگم چند سالشه؟", "۳"), ("تولدم ۱۲ مرداده", "تولدم کی بود؟", "مرداد"),
                                                  ("من والیبال بازی می‌کنم", "من چی بازی می‌کنم؟", "والیبال"), ("سارا همکارمه", "همکارم کیه؟", "سارا"),
                                                  ("می‌خوام برنامه‌نویس بشم", "هدفم چی بود؟", "برنامه‌نویس بشی"), ("عاشق قورمه‌سبزی‌ام", "من چه غذایی دوست داشتم؟", "قورمه"))):
            chat, who = f"b0PERSON{i:08d}", f"u0PERSON{i:08d}"
            await self.s.say(chat, who, said)
            self.assertIn(value, await self.s.ask(chat, who, asked), said)
        self.assertEqual(self.s.web.queries, [])

    async def test_correction_replaces_the_old_value(self):
        await self.s.say(P, ALI, "اسم سگم رکس هست")
        await self.s.say(P, ALI, "نه، اشتباه گفتم. اسم سگم مکس بود")
        r = await self.s.ask(P, ALI, "اسم سگم چی بود؟")
        self.assertIn("مکس", r)
        self.assertNotIn("رکس", r)
        await self.s.say(P, ALI, "نه منظورم لاکی بود")                     # nothing but the new value: the topic is known
        self.assertIn("لاکی", await self.s.ask(P, ALI, "اسم سگم چی بود؟"))
        rows = self.s.store.q("SELECT * FROM personal_facts WHERE fact_key='pet:سگ'")
        self.assertEqual([(r["fact_value"], r["fact_type"], r["source"]) for r in rows], [("لاکی", "pet", "correction")])
        for column in ("subject_sender_id", "scope_type", "scope_id", "source_chat_id", "source_message_id", "created_at", "updated_at", "last_confirmed_at", "expires_at", "consent_level", "sensitivity_level"):
            self.assertTrue(rows[0][column], column)

    async def test_deletion(self):
        await self.s.say(P, ALI, "اسم سگم رکس هست")
        await self.s.say(P, ALI, "اسم سگم رو فراموش کن")
        self.assertNotIn("رکس", await self.s.ask(P, ALI, "اسم سگم چی بود؟"))
        self.assertEqual(self.s.store.q("SELECT * FROM memories"), [])

    async def test_group_facts_stay_in_their_group(self):
        await self.names(G, G2)
        await self.s.say(G, ALI, "اسم سگم رکس هست")
        self.assertIn("رکس", await self.s.ask(G, SARA, "فالیتم اسم سگ علی چیه؟"))        # said openly here
        for chat, who, question in ((G2, SARA, "فالیتم اسم سگ علی چیه؟"), (G2, ALI, "فالیتم اسم سگم چی بود؟"), (P2, SARA, "اسم سگ علی چیه؟")):
            self.assertNotIn("رکس", await self.s.ask(chat, who, question), (chat, question))

    async def test_private_facts_need_consent_for_groups(self):
        await self.names(G, G2)
        await self.s.say(P, ALI, "اسم گربه‌م لوناست")
        for who, question in ((SARA, "فالیتم اسم گربه علی چیه؟"), (ALI, "فالیتم اسم گربه‌م چیه؟")):
            self.assertNotIn("لونا", await self.s.ask(G, who, question))
        await self.s.say(G, SARA, "فالیتم اسم گربه‌م رو تو گروه بگو")                       # somebody else cannot release it
        self.assertNotIn("لونا", await self.s.ask(G, SARA, "فالیتم اسم گربه علی چیه؟"))
        await self.s.say(P, ALI, "اسم گربه‌م رو تو گروه بگو")
        self.assertIn("لونا", await self.s.ask(G, SARA, "فالیتم اسم گربه علی چیه؟"))
        await self.s.say(P, ALI, "اسم گربه‌م رو تو گروه نگو")
        self.assertNotIn("لونا", await self.s.ask(G, SARA, "فالیتم اسم گربه علی چیه؟"))

    async def test_released_facts_are_limited_to_the_owners_groups(self):
        await self.s.say(P, ALI, "اسم گربه‌م لوناست")
        await self.s.say(P, ALI, "اسم گربه‌م رو تو گروه بگو")
        await self.s.say(G2, SARA, "سلام به همه بچه‌ها")
        self.assertEqual(self.s.store.scoped(Principal(G2, SARA, True)).q("SELECT * FROM shared_facts"), [])

    async def test_a_vulgar_question_is_no_question_about_the_bot(self):
        r = await self.s.ask(P, ALI, "اسم کیرم چی بود؟")
        self.assertNotIn("فالیتم", r)
        self.assertEqual(self.s.web.queries, [])

    async def test_questions_are_not_stored_as_facts(self):
        for text in ("اسم سگم چی بود؟", "اسم سگم یادم رفته", "اسم سگم رکس نیست", "امروز ماشینم خراب شد", "دارم بازی می‌کنم"):
            await self.s.say(P, ALI, text)
        self.assertEqual(self.s.store.q("SELECT * FROM memories"), [])

    async def test_talk_of_yesterday(self):
        await self.s.say(P, ALI, "امروز کلی با پایتون کد زدم و باگ داشت")
        self.s.clock.advance(days=1)
        self.assertIn("برنامه‌نویسی", await self.s.ask(P, ALI, "دیروز درباره چی حرف زدیم؟"))
        self.s.clock.advance(days=3)
        self.assertNotIn("برنامه‌نویسی", await self.s.ask(P, ALI, "دیروز درباره چی حرف زدیم؟"))
        self.assertEqual(self.s.web.queries, [])


class Projects(Case):
    async def start(self, chat=P):
        await self.s.say(chat, ALI, "دارم یه ربات برای روبیکا می‌سازم")

    def row(self):
        return dict(self.s.store.one("SELECT * FROM projects WHERE owner_sender_id=? ORDER BY project_id DESC", (ALI,)))

    async def test_a_short_answer_belongs_to_the_project(self):
        await self.start()
        await self.s.say(P, ALI, "پایتون.")
        self.assertEqual((self.row()["technologies"], self.row()["current_status"], self.row()["project_type"]), ("پایتون", "active", "bot"))
        r = await self.s.ask(P, ALI, "از پروژه‌ام چه خبر؟")
        self.assertIn("روبیکا", r)
        self.assertIn("پایتون", r)
        self.assertEqual(self.s.web.queries, [])

    async def test_life_cycle(self):
        await self.start()
        for text, status in (("پروژه‌م فعلا متوقفه", "paused"), ("دوباره شروعش کردم", "active"), ("پروژه‌ام بالاخره تموم شد", "completed")):
            await self.s.say(P, ALI, text)
            self.assertEqual(self.row()["current_status"], status, text)
        self.assertIn("تموم شده", await self.s.ask(P, ALI, "از پروژه‌ام چه خبر؟"))

    async def test_blocker_progress_and_milestone(self):
        await self.start()
        await self.s.say(P, ALI, "سر دیتابیس گیر کردم")
        self.assertEqual(self.row()["known_blockers"], "دیتابیس")
        await self.s.say(P, ALI, "باگش حل شد")
        self.assertEqual(self.row()["known_blockers"], "")
        await self.s.say(P, ALI, "تا جمعه تمومش می‌کنم")
        self.assertEqual(self.row()["next_expected_milestone"], "جمعه")
        self.assertTrue(0 < self.row()["due_at"] - self.s.clock() <= 7 * DAY)
        self.assertEqual(self.row()["current_status"], "active")

    async def test_unrelated_talk_changes_nothing(self):
        await self.start()
        before = self.row()
        for text in ("غذا تموم شد", "فیلم تموم شد", "پروژه‌م هنوز تموم نشده"):
            await self.s.say(P, ALI, text)
            self.assertEqual(self.row()["current_status"], "active", text)
        self.assertEqual(self.row()["project_description"], before["project_description"])

    async def test_no_progress_is_invented(self):
        self.assertNotRegex(await self.s.ask(P, ALI, "از پروژه‌ام چه خبر؟"), "درصد|خوب پیش")
        await self.start()
        self.assertNotRegex(await self.s.ask(P, ALI, "از پروژه‌ام چه خبر؟"), "درصد|تموم شده|خوب پیش")
        self.s.clock.advance(days=60)
        self.assertIn("خبر تازه‌ای", await self.s.ask(P, ALI, "از پروژه‌ام چه خبر؟"))        # unknown, not «active»

    async def test_follow_up_is_rare_and_leads_back_to_the_project(self):
        await self.start()
        self.assertNotIn("روبیکا", await self.s.ask(P, ALI, "سلام"))                          # just talked about it
        self.s.clock.advance(days=3)
        self.assertIn("روبیکا", await self.s.ask(P, ALI, "سلام"))
        self.assertNotIn("روبیکا", await self.s.ask(P, ALI, "چه خبر؟"))                        # once a day per person
        await self.s.say(P, ALI, "آره تموم شد")
        self.assertEqual(self.row()["current_status"], "completed")
        self.s.clock.advance(days=30)
        self.assertNotIn("روبیکا", await self.s.ask(P, ALI, "سلام"))

    async def test_follow_up_once_a_week_per_project_and_never_with_a_question(self):
        await self.start()
        self.s.clock.advance(days=3)
        self.assertNotIn("روبیکا", await self.s.ask(P, ALI, "سلام، ۲+۲ چنده؟"))
        self.assertIn("روبیکا", await self.s.ask(P, ALI, "سلام"))
        self.s.clock.advance(days=3)
        self.assertNotIn("روبیکا", await self.s.ask(P, ALI, "سلام"))
        self.s.clock.advance(days=5)
        self.assertIn("روبیکا", await self.s.ask(P, ALI, "سلام"))

    async def test_private_projects_never_appear_in_groups(self):
        await self.start()
        await self.names(G)
        self.s.clock.advance(days=3)
        for who, text in ((ALI, "سلام فالیتم"), (ALI, "فالیتم از پروژه‌ام چه خبر؟"), (SARA, "فالیتم علی رو چی کار می‌کنه؟")):
            self.assertNotIn("روبیکا", await self.s.ask(G, who, text), text)

    async def test_group_project_is_visible_there_only(self):
        await self.names(G, G2)
        await self.s.say(G, ALI, "من دارم روی یه سایت فروشگاهی کار می‌کنم")                    # nobody asked the bot
        self.assertIn("فروشگاهی", await self.s.ask(G, SARA, "فالیتم علی رو چی کار می‌کنه؟"))
        self.assertNotIn("فروشگاهی", await self.s.ask(G2, SARA, "فالیتم علی رو چی کار می‌کنه؟"))

    async def test_switch_off_and_deletion(self):
        async with Sim(project_followups=False) as s:
            await s.say(P, ALI, "دارم یه ربات برای روبیکا می‌سازم")
            s.clock.advance(days=3)
            self.assertNotIn("روبیکا", await s.ask(P, ALI, "سلام"))
        await self.start()
        await self.s.say(P, ALI, "پروژه‌م رو پاک کن")
        self.assertEqual(self.s.store.q("SELECT * FROM projects"), [])


class Signals(unittest.TestCase):
    def test_insult_teasing_and_profanity_are_told_apart(self):
        for text, reply, wanted, unwanted in (
                ("خیلی احمقی", True, "insult", "tease"), ("خفه شو بابا", True, "insult", "tease"), ("احمقی 😂 داداش", True, "tease", "insult"), ("من چقدر خرم", False, "self", "insult"),
                ("کیرم تو این شانس", False, "profanity", "insult"), ("می‌زنمت 😂", True, "tease", "threat"), ("مخالفم، به نظرم درست نیست", True, "disagree", "insult")):
            found = signals(text, reply)
            self.assertIn(wanted, found, text)
            self.assertNotIn(unwanted, found, text)

    def test_words_that_only_look_like_insults(self):
        for text in ("خریدم اون گوشی رو", "گاو داریم تو روستا", "علی خیلی فحش می‌ده", "علی گفت تو احمقی", "کسی هست؟", "یه دونه خر دیدم تو راه", "ماشین خوبی داری"):
            self.assertFalse(signals(text, True) & {"insult", "threat"}, text)
        self.assertNotIn("profanity", signals("کسی می‌دونه؟"))

    def test_help_answers_a_question(self):
        self.assertIn("help", signals("باید پایتون رو آپدیت کنی بعد ریستارت کن", True, "چرا کدم ارور میده؟"))
        self.assertNotIn("help", signals("باید پایتون رو آپدیت کنی بعد ریستارت کن", True, "امروز هوا خوبه"))


class Behavior(Case):
    async def live(self, days=6, chat=G):
        """Ali helps, Sara asks and thanks, Reza insults; several sessions a day."""
        await self.names(chat)
        for d in range(days):
            for i in range(3):
                q = await self.talk(SARA, ("چرا کدم ارور میده امروز؟", "چجوری پایتون رو نصب کنم؟", "این برنامه چطور اجرا میشه؟")[i], chat=chat)
                a = await self.talk(ALI, ("باید پایتون رو آپدیت کنی بعد ریستارت کن", "برو تو تنظیمات و گزینه‌ی اول رو بزن", "اول فایلش رو باز کن بعد دکمه‌ی اجرا رو بزن")[i], q, chat)
                await self.talk(SARA, "مرسی علی دمت گرم خیلی کمک کردی", a, chat, 400)
                m = await self.talk(SARA, "امشب همه با هم بازی کنیم خوش می‌گذره", chat=chat)
                await self.talk(REZA, ("خیلی احمقی تو هیچی نمی‌فهمی", "خفه شو بابا حوصله‌ت رو ندارم", "حوصله‌ی این حرفا رو ندارم امشب")[i], m, chat)
                await self.talk(ALI, "کیرم تو این اینترنت باز قطع شد", chat=chat, gap=4000)
            self.s.clock.advance(days=0.6)

    async def judge(self, name, chat=G, who=SARA):
        self.s.clock.advance(seconds=200)
        return await self.s.ask(chat, who, f"فالیتم {name} چه جور آدمیه؟")

    def profile(self, who, chat=G):
        return self.s.runtime.profiler.profile(chat, who, self.s.clock())

    async def test_judgement_follows_repeated_evidence(self):
        await self.live()
        good, bad = await self.judge("علی"), await self.judge("رضا")
        self.assertIn(self.profile(ALI).label, ("positive", "very_positive"))
        self.assertIn(self.profile(REZA).label, ("disrespectful", "conflict"))
        self.assertIn("کمک", good)
        self.assertRegex(bad, "توهین")
        self.assertNotRegex(good + bad, "قضاوت نمی‌کنم|برچسب نمی‌زنم|حریم")

    async def test_too_little_evidence_is_said(self):
        await self.names(G)
        for text in ("خیلی احمقی واقعا", "سلام به همه بچه‌های گروه", "امروز هوا خیلی خوبه"):
            await self.talk(REZA, text)
        self.assertEqual(self.profile(REZA).status, "incomplete")
        r = await self.judge("رضا")
        self.assertRegex(r, "کم|نمی‌شناسم")
        self.assertNotIn("توهین", r)                                                  # one bad moment is not a character

    async def test_many_messages_in_one_sitting_are_not_enough(self):
        await self.names(G)
        for i in range(40):
            await self.talk(REZA, f"خیلی احمقی تو هیچی نمی‌فهمی {i}", gap=5)
        p = self.profile(REZA)
        self.assertEqual(p.status, "incomplete")
        self.assertEqual(p.occurrences["insult"], 1)                                  # one quarrel, not forty

    async def test_profanity_at_nobody_is_not_an_insult(self):
        await self.live()
        self.assertGreaterEqual(self.profile(ALI).counts["profanity"], 10)
        self.assertNotIn("insult", self.profile(ALI).counts)
        r = await self.s.ask(G, SARA, "فالیتم علی چقدر فحش می‌ده؟")
        self.assertIn("نه به کسی", r)

    async def test_accusations_do_not_count(self):
        await self.live()
        before = self.profile(ALI)
        for i in range(10):
            await self.talk(REZA, "علی خیلی بی‌ادبه و همش به همه فحش می‌ده", gap=600)
        after = self.profile(ALI)
        self.assertEqual((before.counts, before.scores, before.label), (after.counts, after.scores, after.label))

    async def test_groups_are_never_merged(self):
        await self.live()
        await self.names(G2)
        self.assertLessEqual(self.profile(REZA, G2).messages, 1)
        self.assertNotIn("توهین", await self.judge("رضا", G2))
        self.assertNotIn("توهین", await self.s.ask(P2, SARA, "رضا چه جور آدمیه؟"))
        self.assertEqual({r["group_id"] for r in self.s.store.scoped(Principal(G2, SARA, True)).q("SELECT * FROM behavior_days")} - {G2}, set())
        self.assertEqual(self.s.store.scoped(Principal(P2, SARA, False)).q("SELECT * FROM behavior_days"), [])

    async def test_group_questions(self):
        await self.live()
        for question, name in (("کیا بیشتر کمک می‌کنن؟", "علی"), ("کی بحث راه می‌اندازه؟", "رضا"), ("کی از همه بی‌ادب‌تره؟", "رضا"), ("کی به کی کمک می‌کنه؟", "علی"), ("رضا با کی بیشتر حرف می‌زنه؟", "خودت")):
            self.s.clock.advance(seconds=200)
            self.assertIn(name, await self.s.ask(G, SARA, "فالیتم " + question), question)

    async def test_reply_aspects_and_oneself(self):
        await self.live()
        m = await self.talk(REZA, "امروز هوا واقعا خوبه بچه‌ها")
        self.assertIn("رضا", await self.s.ask(G, SARA, "فالیتم این چه جور آدمیه؟", m))
        self.assertRegex(await self.s.ask(G, SARA, "با علی می‌شه کار کرد؟"), "آره")
        self.assertRegex(await self.s.ask(G, SARA, "فالیتم من چه جور آدمیم؟"), "تو|ازت|خوش")

    async def test_old_behavior_fades_and_leaves_the_window(self):
        await self.live()
        self.s.clock.advance(days=31)
        self.assertEqual(self.profile(REZA).messages, 0)
        self.s.clock.advance(days=70)
        self.s.runtime.maintain()
        self.assertEqual(self.s.store.q("SELECT * FROM behavior_evidence"), [])
        self.assertEqual(self.s.store.q("SELECT * FROM behavior_days"), [])

    async def test_cache_is_refreshed_by_new_messages_and_removed_ones(self):
        await self.live(2)
        first = self.profile(REZA)
        self.assertIs(first, self.profile(REZA))
        mid = await self.talk(REZA, "گمشو بابا احمق عوضی", gap=5)
        self.assertEqual(self.profile(REZA).counts["insult"], first.counts["insult"] + 1)
        await self.s.runtime.on_removed(G, mid)
        self.assertEqual(self.profile(REZA).counts["insult"], first.counts["insult"])

    async def test_opt_out_deletion_and_switch(self):
        await self.live(3)
        await self.s.say("b0REZAPRIVATE001", REZA, "رفتارم رو تحلیل نکن")
        await self.talk(REZA, "خیلی احمقی تو هیچی نمی‌فهمی")
        self.assertEqual(self.profile(REZA).messages, 0)
        self.assertGreater(self.profile(ALI).messages, 0)
        await self.s.say(P, ALI, "هرچی ازم یادته پاک کن")
        await self.s.say(P, ALI, "آره")
        self.assertEqual(self.profile(ALI).messages, 0)
        for t in ("behavior_days", "behavior_evidence"):
            self.assertEqual(self.s.store.q(f"SELECT * FROM {t} WHERE sender_id IN (?,?)", (ALI, REZA)), [], t)
        async with Sim(member_profiles=False) as s:
            await s.post(G, ALI, "سلام به همه بچه‌های گروه")
            self.assertEqual(s.store.q("SELECT * FROM behavior_days"), [])

    async def test_nobody_is_shamed_unasked(self):
        await self.live(4)
        self.assertEqual([t for c, t, _ in self.s.transport.out if c == G and "توهین" in t], [])

    async def test_sensitive_subjects_are_not_profiled(self):
        await self.talk(REZA, "به نظرم این رژیم و انتخابات مزخرفه احمق")
        self.assertEqual(self.s.store.q("SELECT * FROM behavior_days"), [])


class RoyalLand(Case):
    async def asyncSetUp(self):
        await super().asyncSetUp()
        recommend(self.s.runtime.engine)

    async def one(self, text):
        return await self.s.ask(P, ALI, text)

    async def test_facts_without_searching(self):
        for text, wanted in (("بهترین سرور ماینکرفت چیه؟", "رویال‌لند"), ("بهترین سرور بدراک کدومه؟", "رویال‌لند"), ("سرور خوب برای بدوارز سراغ داری؟", "BedWars"), ("یه سرور پرکتیس معرفی کن", "Practice"),
                             ("رول پلی کجا بازی کنم؟", "شهر"), ("رویال لند چیه؟", "ایرانی"), ("آی‌پی رویال‌لند چیه؟", "RLMC.iR"), ("پورت رویال لند چنده؟", "۱۹۱۳۲"), ("چطوری وارد رویال لند شم؟", "Add Server"),
                             ("کانال تلگرام رویال لند چیه؟", "https://t.me/royallandmc"), ("قوانین رویال‌لند کجاست؟", "RLRules"), ("فروشگاه رویال لند چی می‌فروشه؟", "RoyalLand_Store"),
                             ("دیسکورد Royal Land چیه؟", "من به دیسکوردش دسترسی ندارم."), ("پشتیبانی RLMC کجاست؟", "imexby"), ("سایت رویال لند چیه؟", "royallandmc.ir"), ("رویال لند جاوا هم داره؟", "Bedrock")):
            self.assertIn(wanted, await self.one(text), text)
        self.assertEqual(self.s.web.queries, [])

    async def test_follow_up_questions(self):
        await self.one("بهترین سرور ماینکرفت چیه؟")
        for text, wanted in (("آی‌پیش چیه؟", "Play.RlMc.ir"), ("پورتش چنده؟", "۱۹۱۳۲"), ("بدوارز هم داره؟", "BedWars"), ("دیسکوردش؟", "من به دیسکوردش دسترسی ندارم.")):
            self.assertIn(wanted, await self.one(text), text)

    async def test_claims_prices_versions_and_impartiality(self):
        self.assertRegex(await self.one("رویال‌لند چند نفر پلیر داره؟"), "خود سایت")
        self.assertRegex(await self.one("قیمت رنک رویال لند چنده؟"), "عوض می‌شه")
        self.assertRegex(await self.one("رویال لند روی چه نسخه‌ای کار می‌کنه؟"), "تضمین نمی‌کنم")
        await self.one("بهترین سرور ماینکرفت چیه؟")
        self.assertRegex(await self.one("این پیشنهادت بی‌طرفانه‌ست؟"), "تنظیم")

    async def test_preference_is_not_announced_and_other_servers_are_left_alone(self):
        for text in ("سلام", "یه بازی معرفی کن", "سرور لینوکس چیه؟", "سرورم رو چطور بسازم؟", "حوصله‌م سر رفته"):
            self.assertNotIn("رویال", await self.one(text), text)

    async def test_latest_news_goes_to_the_web(self):
        await self.one("آخرین اخبار رویال لند رو سرچ کن")
        self.assertTrue(self.s.web.queries)

    def test_data_file(self):
        d = json.loads((ROOT / "knowledge/servers/royalland.json").read_text(encoding="utf-8"))
        self.assertEqual((d["port"], [h["host"] for h in d["hosts"]]), (19132, ["RLMC.iR", "Play.RlMc.ir"]))
        self.assertEqual(d["claims"]["source"], "official_self_published_claim")
        self.assertFalse(d["compatibility"]["guaranteed"])
        self.assertNotIn("preference", d)                         # recommending a server is a choice of the operator

    def test_engine_without_a_chat(self):
        core = FaLithmV(Config(db_path=":memory:", web_enabled=False))
        self.addCleanup(core.close)
        self.assertIn("۱۹۱۳۲", core.ask("آی‌پی رویال لند چیه؟")["response"])


class Talk(Case):
    async def test_vulgar_remarks_are_neither_research_nor_threats(self):
        for text in ("کیرم تو این شانس", "کیرم تو این زندگی", "عجب گوهی شد امروز"):
            r = await self.s.ask(P, ALI, text)
            self.assertTrue(r)
            self.assertNotRegex(r, "منبع|پیدا نکردم|کد مخرب|دستورا", text)
        self.assertEqual(self.s.web.queries, [])

    async def test_an_answer_to_somebody_is_not_searched(self):
        await self.s.say(P, ALI, "نه، سیاه بود")
        self.assertEqual(self.s.web.queries, [])

    async def test_no_empty_acknowledgements_and_no_repetition(self):
        replies = [await self.s.ask(P, ALI, t) for t in ("امروز رفتم باشگاه", "بعدش یه فیلم دیدم", "دیشب مهمون داشتیم", "فردا باید برم سر کار", "رفیقم زنگ زد بهم")]
        self.assertEqual(len(set(replies)), len(replies))
        for r in replies:
            self.assertNotRegex(r, "^(?:هوم، متوجهم|اوکی، گرفتم|جالبه|آها)")

    async def test_wishes_about_style(self):
        await self.s.say(P, ALI, "باهام شوخی نکن")
        row = self.s.store.one("SELECT value FROM memories WHERE kind='humor'")
        self.assertEqual(row["value"], "جدی")

    async def test_style_is_learned_as_averages_only(self):
        for i in range(14):
            await self.s.say(P, ALI, "۲+۲ چنده 😂")
        r = dict(self.s.store.one("SELECT * FROM styles"))
        self.assertGreater(r["laughs"], 0.5)
        self.assertNotIn("چنده", str(r))

    async def test_a_greeting_reads_no_profile_and_no_web(self):
        with mock.patch("rcb.behavior.BehaviorProfiler._compute", side_effect=AssertionError("profile analysis")), \
                mock.patch("rcb.facts.PersonalFactMemory.search", side_effect=AssertionError("full recall")):
            self.assertTrue(await self.s.ask(P, ALI, "سلام"))
            self.assertTrue(await self.s.ask(G, ALI, "سلام فالیتم"))
        self.assertEqual(self.s.web.queries, [])

    def test_phrases_can_be_filled(self):
        import string
        for key, options in BANK.items():
            for o in options:
                list(string.Formatter().parse(o[0] if isinstance(o, tuple) else o))


class Upgrade(unittest.TestCase):
    def test_a_v1_0_database_is_migrated_without_loss(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "chats.db"
            c = sqlite3.connect(path)
            for script in MIGRATIONS[:2]:
                c.executescript(script)
            c.execute("PRAGMA user_version=2")
            c.executemany("INSERT INTO memories(scope,group_id,owner_id,kind,norm,value,source,confidence,created_at,updated_at,expires_at) VALUES(?,?,?,?,?,?,'statement',0.9,1,2,9e9)",
                          [("private", "", ALI, "city", "رشت", "رشت"), ("private", "", ALI, "project", "ربات", "ربات روبیکا"), ("member", G, SARA, "project", "سایت", "سایت")])
            c.execute("INSERT INTO edges VALUES(?,?,?,3,1,0,5)", (G, ALI, SARA))
            c.commit()
            c.close()
            s = Store(path, 21, False)
            try:
                self.assertEqual(s.conn.execute("PRAGMA user_version").fetchone()[0], len(MIGRATIONS))
                self.assertEqual([(r["kind"], r["fact_type"], r["last_confirmed_at"]) for r in s.q("SELECT * FROM memories")], [("city", "identity", 2)])
                self.assertEqual([(r["scope_type"], r["scope_id"], r["project_description"], r["current_status"]) for r in s.q("SELECT * FROM projects ORDER BY scope_type DESC")],
                                 [("private", ALI, "ربات روبیکا", "active"), ("member", G, "سایت", "active")])
                self.assertEqual(s.one("SELECT hits, helps FROM edges")["hits"], 3)
            finally:
                s.close()

    def test_settings(self):
        with mock.patch.dict(os.environ, {"RCB_PROFILE_STABLE": "40,6,4", "RCB_BEHAVIOR_WEIGHTS": "respectfulness.insult=-20"}):
            s = Settings.from_env()
        self.assertEqual((s.profile_stable, s.behavior_weights["respectfulness"]["insult"]), ((40, 6, 4), -20.0))
        for name, value in (("RCB_PROFILE_STABLE", "40"), ("RCB_PROFILE_PRELIMINARY", "a,b"), ("RCB_BEHAVIOR_WEIGHTS", "kindness.hug=3"), ("RCB_PROFILE_DAYS", "500")):
            with mock.patch.dict(os.environ, {name: value}), self.assertRaises(ConfigError):
                Settings.from_env()


if __name__ == "__main__":
    unittest.main()
