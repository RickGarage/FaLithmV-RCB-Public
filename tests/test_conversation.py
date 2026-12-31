# -*- coding: utf-8 -*-
"""Behaviour of a conversation: one thought in several messages, places, telling versus asking, things said earlier."""
import unittest

from benchmarks.harness import Sim
from falithmv.places import city_in, only_place
from falithmv.segmenter import compose

C, U = "b0TALK0000000001", "u0TALK0000000001"


class Talk(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.sim = Sim()
        await self.sim.__aenter__()
        self.seen, original = [], self.sim.runtime.engine.ask
        self.sim.runtime.engine.ask = lambda *a: self.seen.append(original(*a)) or self.seen[-1]

    async def asyncTearDown(self):
        await self.sim.__aexit__()

    async def turn(self, *texts, who=U, chat=C):
        """(intents, reply) of one turn; several texts are typed quickly one after another."""
        self.seen.clear()
        self.sim.clock.advance(seconds=20)
        reply = " ".join(await self.sim.burst(chat, who, texts))
        return [s["intent"] for r in self.seen for s in r["segments"]], reply

    async def test_what_are_you_doing_in_other_words(self):
        for n, t in enumerate(("چیکار می‌کنی؟", "چه خبر؟", "داری چیکار می‌کنی الان؟", "مشغول چی هستی؟", "الان سرگرم چه کاری هستی")):
            got, _ = await self.turn(t, chat=f"b0TALK{n + 10:010d}")
            self.assertEqual(got, ["social"], t)
        self.assertEqual((await self.turn("چه کارهایی بلدی؟"))[0], ["identity"])

    async def test_a_plan_is_no_goodbye(self):
        for t in ("باید برم دکتر", "فعلا کاری ندارم"):
            self.assertNotIn("social", (await self.turn(t))[0], t)
        self.assertEqual((await self.turn("من دیگه برم"))[0], ["social"])

    async def test_one_thought_in_several_messages(self):
        got, reply = await self.turn("پایتخت", "مصر", "کجاست")
        self.assertEqual(got, ["knowledge"])
        self.assertIn("قاهره", reply)

    async def test_separate_messages_stay_separate(self):
        got, reply = await self.turn("ساعت چنده؟", "پایتخت ژاپن کجاست؟")
        self.assertEqual(got, ["datetime", "knowledge"])
        self.assertIn("توکیو", reply)

    async def test_a_sigh_belongs_to_what_follows(self):
        got, _ = await self.turn("وای", "امروز حالم بده")
        self.assertEqual(got, ["emotion"])

    async def test_place_named_after_the_question(self):
        _, reply = await self.turn("بیرون سرده؟ مشهد منظورمه")
        self.assertIn("مشهد", reply)
        self.assertNotIn("تهران", reply)

    async def test_this_week_is_no_place(self):
        got, reply = await self.turn("هوا این هفته چطوره")
        self.assertEqual(got, ["weather"])
        self.assertIn("درجه", reply)

    async def test_telling_what_one_watched_is_no_wish(self):
        self.assertNotIn("recommend", (await self.turn("دیشب یه فیلم قشنگ دیدم"))[0])
        self.assertIn("recommend", (await self.turn("یه فیلم قشنگ معرفی کن"))[0])

    async def test_the_time_of_an_order_is_no_question(self):
        for t in ("فردا ساعت هفت صبح، چراغ اتاق رو برام روشن کن", "شنبه ساعت ده شب، تلویزیون پذیرایی رو خاموش کن"):
            self.assertNotIn("datetime", (await self.turn(t))[0], t)
        self.assertIn("datetime", (await self.turn("چراغ اتاق رو روشن کن، ساعت چنده؟"))[0])

    async def test_a_sum_goes_on(self):
        await self.turn("۲۰ ضربدر ۳")
        self.assertIn("۷۰", (await self.turn("به اضافه‌ی ۱۰"))[1])

    async def test_own_past_is_quoted_only_when_it_was_said(self):
        got, reply = await self.turn("دیروز ناهار چی خوردم؟")
        self.assertEqual(got, ["user_recall"])
        self.assertFalse(self.sim.web.queries)
        await self.turn("امروز ناهار پیتزا خوردم")
        self.assertIn("پیتزا", (await self.turn("ناهار چی خوردم؟"))[1])
        self.assertNotIn("پیتزا", (await self.turn("دیروز ناهار چی خوردم؟"))[1])          # another day
        self.assertNotIn("پیتزا", (await self.turn("شام چی خوردم؟"))[1])                     # another meal

    async def test_advice_fits_what_happened(self):
        await self.turn("تو امتحان رانندگی رد شدم")
        after = (await self.turn("چیکار کنم حالا؟"))[1]
        self.assertRegex(after, "دوباره|بعدی")


class Pieces(unittest.TestCase):
    def test_cities(self):
        self.assertEqual(only_place("رشتم"), "رشت")
        self.assertEqual(only_place("واسه یزد"), "یزد")
        self.assertEqual(only_place("یزد شهر قشنگیه"), "")
        self.assertEqual(city_in("کرمان الان گرمه"), "کرمان")
        self.assertEqual(city_in("بم صدای خوبی داره"), "")              # also an ordinary word

    def test_compose_keeps_finished_messages_apart(self):
        self.assertEqual(len(compose(["سلام", "یه جوک بگو", "ساعت چنده؟"]).split("\n")), 3)
        self.assertEqual(len(compose(["هوای", "شیراز", "چطوره"]).split("\n")), 1)


if __name__ == "__main__":
    unittest.main()
