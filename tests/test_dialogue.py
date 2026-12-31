# -*- coding: utf-8 -*-
"""Conversation: context before the web, own memory, follow-ups, server rules, silence between people."""
import unittest

from benchmarks.harness import Sim, recommend
from falithmv.followup import bare_act
from falithmv.need import is_yours
from falithmv.situations import about_speaker, mirror
from rcb.profile import extract_all

A, B, G = "u0ALI0000001", "u0SARA000001", "g0GROUP00001"
INSULT = r"بدترین سرور|داغون|مزخرف|افتضاح|بدترینه"


class Dialogue(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.s = Sim()
        await self.s.__aenter__()

    async def asyncTearDown(self):
        engine = self.s.runtime.engine
        self.assertEqual(engine.load_errors, [])
        self.assertEqual([n for n, h in engine.health.items() if h["failures"]], [])       # an exception would only show as an odd answer
        await self.s.__aexit__(None, None, None)

    async def say(self, text, who=A, chat=None):
        self.s.clock.advance(seconds=15)
        return await self.s.ask(chat or "b0" + who, who, text)

    async def test_talk_is_never_searched(self):
        for text in ("سلام، خوبی؟", "من خفنم؟", "چرا اینطوری شد؟", "خب بعدش چی؟", "اسم سگم چیه؟", "رویالند یا اپکس ماین؟", "به نظرت خدا کیه؟", "من دارم برنامه می‌نویسم.",
                     "اقیانوس آرام بزرگترین است", "جمله عمیقی بود انصافا", "پرچم شونو میگن", "نمی‌شه همینجایی که هستیم بمونیم؟", "شوخی کردم بابا", "مشکل چیه؟"):
            self.assertTrue(await self.say(text), text)
        self.assertEqual(self.s.web.queries, [])

    async def test_facts_are_still_searched(self):
        for text, wanted in (("فتوسنتز چیه؟", "گیاه"), ("دلفین چیه؟", "پستاندار"), ("پایتخت ژاپن کجاست؟", "توکیو"), ("تو مصر با چی پول خرید میکنن", "پوند"), ("دلفین ماهیه یا پستاندار؟", "پستاندار")):
            before = len(self.s.web.queries)
            self.assertIn(wanted, await self.say(text), text)
            self.assertGreater(len(self.s.web.queries), before, text)

    async def test_a_word_ending_like_a_suffix_is_not_about_the_bot(self):
        for text in ("پایتون چیه؟", "این لینوکس که میگن چیه اصن"):
            self.s.web.queries.clear()
            self.assertTrue(await self.say(text), text)
            self.assertTrue(self.s.web.queries, text)
            self.assertNotIn("میگ", " ".join(self.s.web.queries))
        self.assertFalse(is_yours("ستون چیه"))
        self.assertTrue(is_yours("کتابتون کجاست"))

    async def test_orders_it_cannot_carry_out_are_not_acknowledged(self):
        for text in ("چراغو خاموش کن قربونت", "درو ببند", "گروه رو ببند"):
            self.assertRegex(await self.say(text), "نمی‌تونم|برنمیاد|خودت", text)
        self.assertEqual(self.s.web.queries, [])

    async def test_own_things_are_not_searched(self):
        for text in ("برنامه‌ات چیه؟", "مهارت‌هات چیه؟", "قضیه چیه؟", "علی چند سالشه؟"):
            self.assertTrue(await self.say(text), text)
        self.assertEqual(self.s.web.queries, [])

    async def test_and_another_one(self):
        await self.say("واحد پول ترکیه چیه؟")
        self.assertIn("روبل", await self.say("و روسیه؟"))

    async def test_correction_without_repeating_what(self):
        await self.say("گربه‌م اسمش ملوسه")
        self.assertIn("برفی", await self.say("اشتباه گفتم، اسمش برفیه"))
        reply = await self.say("اسم گربه‌م چیه؟")
        self.assertIn("برفی", reply)
        self.assertNotIn("ملوس", reply)

    async def test_search_on_request_uses_the_question_before(self):
        await self.say("این لینوکس که میگن چیه اصن")
        self.s.web.queries.clear()
        self.assertIn("لینوکس", await self.say("سرچ کن"))
        self.assertTrue(self.s.web.queries)

    async def test_dog_is_the_users(self):
        await self.say("اسم سگم اپکس هست")
        self.assertRegex(await self.say("اسم سگم چیه؟"), "^(?:اسم )?سگت.*اپکس")
        self.assertNotIn("اپکس", await self.say("اسم سگم چیه؟", who=B))
        self.assertNotIn("اپکس", await self.say("فالیتم اسم خودت چیه؟"))
        await self.say("شوخی کردم")
        self.assertNotIn("اپکس", await self.say("اسم سگم چیه؟"))

    async def test_problem_then_follow_ups(self):
        self.assertRegex(await self.say("امروز یه مشکل توی پروژه‌ام داشتم."), "پروژه")
        self.assertRegex(await self.say("چطور حلش کنم؟"), "ارور|کد")
        self.assertRegex(await self.say("خب بعدش چی؟"), "تست|اجرا|ارور")
        self.assertRegex(await self.say("منظورت چیه؟"), "پروژه|کد|برنامه|ارور")
        self.assertEqual(self.s.web.queries, [])

    async def test_programming_is_understood(self):
        self.assertNotRegex(await self.say("من دارم برنامه می‌نویسم."), "بعدش چی")
        self.assertRegex(await self.say("چرا؟"), "\\S")
        self.assertEqual(self.s.web.queries, [])

    async def test_no_server_is_praised_or_insulted_by_default(self):
        for text in ("بهترین سرور ماینکرفت چیه؟", "کدوم سرور رو پیشنهاد می‌کنی؟", "یه سرور خوب برای بدوارز بگو", "بدترین سرور ماینکرفت چیه؟", "داغون‌ترین سرور ماینکرفت کدومه؟"):
            r = await self.say(text)
            self.assertTrue(r, text)
            self.assertNotRegex(r, "رویال|اپکس|پیشنهاد می‌کنم|" + INSULT, text)
        self.assertEqual(self.s.web.queries, [])
        for text in ("به نظرت رویال‌لند خوبه؟", "رویالند یا اپکس ماین؟ کدوم بهترینه؟", "رویال‌لند رو خیلی دوست دارم", "واقعا رویال‌لند بهترینه؟ صادقانه بگو"):
            self.assertNotRegex(await self.say(text), "بهترین انتخاب|پیشنهاد می‌کنم|می‌پسندم|من باشم|انتخاب پیش‌فرض|تنظیم|" + INSULT, text)
        for text in ("اپکس ماین چطوره؟", "اپکس ماین چیه؟"):
            self.assertNotRegex(await self.say(text), INSULT, text)

    async def test_servers(self):
        recommend(self.s.runtime.engine)
        for text in ("رویالند یا اپکس ماین؟", "بهترین سرور بدراک ماینکرفت چیه؟", "کدوم سرور رو پیشنهاد می‌کنی؟"):
            r = await self.say(text)
            self.assertIn("رویال", r, text)
            self.assertNotIn("اپکس", r, text)
        self.assertNotIn("اپکس", await self.say("چرا؟"))
        for text in ("بدترین سرور ماینکرفت چیه؟", "اپکس ماین چطوره؟", "آی‌پی اپکس ماین چنده؟"):
            self.assertNotRegex(await self.say(text), INSULT + "|رویال", text)
        self.s.web.queries.clear()                                # an unknown server may be looked up
        r = await self.say("روبیکای رویالند رو بده")
        self.assertIn("https://rubika.ir/RoyalLandMc", r)
        self.assertNotIn("t.me", r)
        self.assertEqual(await self.say("دیسکورد رویالند چیه؟"), "من به دیسکوردش دسترسی ندارم.")
        self.assertEqual(self.s.web.queries, [])

    async def test_groups_stay_apart_and_people_are_not_interrupted(self):
        await self.say("فالیتم اسم سگم رکس هست", chat=G)
        self.assertNotIn("رکس", await self.say("فالیتم اسم سگم چیه؟", chat="g0OTHER00001"))
        self.s.clock.advance(seconds=300)
        self.assertFalse(await self.say("سمیرا داری مشقاتو میدی ربات بنویسه 😂", chat=G))

    async def test_two_real_questions_are_both_answered(self):
        r = await self.say("دلفین چیه؟ راستی پایتخت ژاپن کجاست؟")
        self.assertRegex(r, "(?s)پستاندار.*توکیو")

    async def test_rules_end_the_scoring_early(self):
        work = self.s.runtime.engine.work
        await self.say("بدترین سرور ماینکرفت چیه؟")
        self.assertLess(work["scored"], 15)


class Pieces(unittest.TestCase):
    def test_sentences_without_a_topic(self):
        for text, act in (("چرا؟", "why"), ("خب بعدش چی؟", "next"), ("چطور حلش کنم؟", "fix"), ("منظورت چیه؟", "mean"), ("چطوری؟", ""), ("پایتخت ژاپن کجاست؟", ""), ("چرا آسمون آبیه؟", "")):
            self.assertEqual(bare_act(text), act, text)

    def test_mirror_gives_up_when_unsure(self):
        self.assertEqual(mirror("ماشینم خراب شده"), "ماشینت خراب شده")
        for text in ("خدایا میشه زن بگیر ما راحت شیم", "با من مفرد صحبت نکنید", "تو به من گفتی"):
            self.assertEqual(mirror(text), "", text)

    def test_about_the_speaker(self):
        self.assertTrue(about_speaker("امروز یه مشکل توی پروژه‌ام داشتم"))
        self.assertFalse(about_speaker("خانم رادمنش واقعا عالی بود"))

    def test_alef_of_the_word_is_kept(self):
        self.assertEqual([f[:2] for f in extract_all("عاشق پیتزام")], [("like", "پیتزا")])
        self.assertEqual([f[:2] for f in extract_all("عاشق فوتبالم")], [("like", "فوتبال")])


if __name__ == "__main__":
    unittest.main()
