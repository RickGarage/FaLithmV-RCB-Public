# -*- coding: utf-8 -*-
"""تست آفلاین: وب جعلی با متن‌های نمونه؛ هسته بدون اینترنت راستی‌آزمایی می‌شود."""
import os, sys, tempfile, unittest, json
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from falithmv import FaLithmV, Config


class FakeWeb:
    errors = []
    calls = 0

    def search(self, query, providers=None):
        FakeWeb.calls += 1
        hits = [
            {"title": "ایران", "url": "https://fa.wikipedia.org/wiki/ایران", "provider": "wikipedia",
             "snippet": "ایران، رسماً جمهوری اسلامی ایران، کشوری در غرب آسیا است. پایتخت و بزرگ‌ترین شهر آن تهران است."},
            {"title": "معرفی کشور ایران", "url": "https://example.ir/iran", "provider": "duckduckgo",
             "snippet": "تهران پایتخت ایران است و بیش از ۹ میلیون نفر جمعیت دارد."},
            {"title": "تاریخ پایتخت‌ها", "url": "https://example.com/history", "provider": "bing",
             "snippet": "پایتخت ایران در دوره صفوی ابتدا تبریز بود."},
        ]
        if providers:
            hits = [h for h in hits if h["provider"] in providers]
        return hits

    def fetchable(self, url):
        return url.startswith("http")

    def fetch(self, url):
        text = {
            "https://example.ir/iran": ["تهران پایتخت جمهوری اسلامی ایران و مرکز استان تهران است. "
                                        "این شهر در شمال فلات ایران قرار دارد و جمعیت آن بسیار زیاد است.",
                                        "برای ثبت نام در خبرنامه کلیک کنید و کوکی‌ها را بپذیرید."],
            "https://example.com/history": ["در دوران صفوی پایتخت ایران ابتدا تبریز بود و سپس به قزوین و اصفهان منتقل شد."],
        }.get(url)
        return {"url": url, "title": "صفحه", "domain": url.split("/")[2], "paragraphs": text} if text else None

    def wiki_article(self, title):
        return {"url": "https://fa.wikipedia.org/wiki/" + title, "title": title, "domain": "fa.wikipedia.org",
                "paragraphs": ["ایران کشوری در غرب آسیاست. پایتخت آن تهران است. "
                               "زبان رسمی ایران فارسی است. واحد پول ایران ریال است. "
                               "مساحت ایران ۱٬۶۴۸٬۱۹۵ کیلومتر مربع است و جمعیت آن حدود ۸۷ میلیون نفر برآورد می‌شود."]}

    def get_json(self, *a, **k):
        raise RuntimeError("offline")


class Extract(unittest.TestCase):
    """قواعدِ استخراج پاسخ کوتاه: هیچ شبکه‌ای در کار نیست."""

    @staticmethod
    def _q(text):
        from falithmv.qa import analyze_question
        from falithmv.fa_text import formalize
        return analyze_question(formalize(text))

    def ex(self, qtext, sentence, title=""):
        from falithmv.fa_text import to_fa_digits
        q = self._q(qtext)
        # extract روی متنِ نرمال‌شده کار می‌کند (ارقام لاتین)؛ خروجی نهایی فارسی می‌شود
        return [to_fa_digits(a) for a in q.pattern.extract(q.subject, sentence, title, q.keywords)]

    def test_area_needs_a_unit(self):
        self.assertEqual(self.ex("مساحت ایران چقدره", "مساحت ایران ۱٬۶۴۸٬۱۹۵ کیلومتر مربع است."),
                         ["۱٬۶۴۸٬۱۹۵ کیلومتر مربع"])
        # واحد ندارد، پس جواب نیست: «۱.۱ درصد» یا «۲۰ درصد»
        self.assertEqual(self.ex("مساحت ایران چقدره", "مساحت ایران ۱.۱ درصد از کل کره زمین است."), [])

    def test_number_suffix_is_not_an_answer(self):
        got = self.ex("مساحت ایران چقدره", "بر پایهٔ سازمان جغرافیایی مساحت ایران ۱٬۸۷۳٬۹۵۹ کیلومتر مربع اعلام شد.")
        self.assertEqual(got, ["۱٬۸۷۳٬۹۵۹ کیلومتر مربع"])

    def test_junk_middle_is_rejected(self):
        self.assertEqual(self.ex("پایتخت ایران چیست", "پایتخت ایران دورانی دارای تنش را گذراند که پیامدهایی داشته است."), [])
        self.assertEqual(self.ex("پایتخت ایران چیست", "پایتخت ایران رسمی است."), [])
        self.assertEqual(self.ex("پایتخت ایران چیست", "مرتفع‌ترین پایتخت جهان شهر لاپاز در بولیوی است."), [])

    def test_preposition_before_answer(self):
        s = "برج میلاد تهران به عنوان نماد پایتخت شناخته می‌شود و ششمین برج مرتفع در جهان است."
        self.assertEqual(self.ex("پایتخت تهران چیست", s), [])

    def test_definitional_forms(self):
        self.assertEqual(self.ex("پایتخت ایران چیست", "ایران کشوری در غرب آسیاست و پایتخت آن تهران است."), ["تهران"])
        self.assertEqual(self.ex("پایتخت فرانسه چیست", "پاریس پایتخت و بزرگترین شهر فرانسه است."), ["پاریس"])

    def test_president(self):
        s = "در حال حاضر، مسعود پزشکیان به‌عنوان نهمین رئیس‌جمهور ایران از سال ۱۴۰۳ فعالیت می‌کند."
        self.assertEqual(self.ex("رئیس جمهور ایران کیست", s), ["مسعود پزشکیان"])
        self.assertEqual(self.ex("رئیس جمهور ایران کیست",
                                 "معاون اول رئیس‌جمهور ایران دومین مقام عالی‌رتبه در هیئت دولت است."), [])

    def test_good_answer_rules(self):
        from falithmv.qa import good_answer
        for bad in ("دومین مقام", "فهرست", "عنوان", "دارای", "بزرگ‌ترین", "مانند دیگران", "ای"):
            self.assertFalse(good_answer(bad), bad)
        for ok in ("تهران", "مسعود پزشکیان", "۸۷ میلیون نفر"):
            self.assertTrue(good_answer(ok), ok)


class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.core = FaLithmV(Config(db_path=os.path.join(cls.tmp, "t.db")), web=FakeWeb())

    def test_00_loaded(self):
        self.assertEqual(len(self.core), 24, self.core.load_errors)
        self.assertEqual(self.core.algorithm(7).name, "web_research")

    def test_capital_with_greeting(self):
        r = self.core.ask("سلام پایتخت ایران چیه؟")
        print(json.dumps({k: r[k] for k in ("response", "Algorithm", "confidence", "sources", "search")},
                         ensure_ascii=False, indent=1))
        self.assertEqual(r["response"], "سلام! پایتخت ایران تهران است.")
        self.assertEqual(r["Algorithm"], 7)
        self.assertGreater(r["learned"]["saved_chunks"], 0)

    def test_memory_second_time(self):
        self.core.ask("پایتخت ایران چیه")
        self.core.ask("ایران پایتختش کجاست؟".replace("پایتختش", "پایتخت"))
        r2 = self.core.ask("پایتخت ایران کجاست")
        self.assertEqual(r2["Algorithm"], 6)
        self.assertIn("تهران", r2["response"])

    def test_other_facts(self):
        self.assertIn("ریال", self.core.ask("واحد پول ایران چیه؟")["response"])
        self.assertIn("فارسی", self.core.ask("زبان رسمی ایران چیه؟")["response"])

    def test_more_facts(self):
        self.assertIn("۱٬۶۴۸٬۱۹۵", self.core.ask("مساحت ایران چقدره؟")["response"])
        self.assertIn("۸۷", self.core.ask("جمعیت ایران چنده؟")["response"])

    def test_math_identity_time(self):
        r = self.core.ask("۲ + ۳ * ۴ چند میشه؟")
        self.assertEqual(r["Algorithm"], 5); self.assertIn("۱۴", r["response"])
        self.assertEqual(self.core.ask("تو کی هستی؟")["Algorithm"], 1)
        r = self.core.ask("ساعت چنده؟ تاریخ امروز چنده؟")
        print(r["response"]); self.assertEqual(r["Algorithm"], 3)

    def test_greeting_only_and_thanks(self):
        r = self.core.ask("سلاااام")
        self.assertTrue(r["response"].startswith("سلام!")); self.assertEqual(r["Algorithm"], 2)
        r = self.core.ask("پایتخت ایران چیه؟ ممنون")
        self.assertEqual(r["response"], "پایتخت ایران تهران است.")

    def test_multi(self):
        r = self.core.ask("سلام، ساعت چنده؟ پایتخت ایران چیه؟")
        print(r["response"]); self.assertIn("تهران", r["response"]); self.assertEqual(len(r["segments"]), 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
