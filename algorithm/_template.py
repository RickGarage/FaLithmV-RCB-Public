# -*- coding: utf-8 -*-
"""
قالب یک الگوریتم تازه. این فایل با _ شروع می‌شود پس بار نمی‌شود.
کپی‌اش کن، اسمش را algorithm_<n>_<name>.py بگذار و number را یکتا انتخاب کن (۱۰۰۰ به بعد برای کاربران).
فایلِ بیرونی بدونِ تأیید اجرا نمی‌شود:  python main.py --trust algorithm/algorithm_1000_x.py
این نوع داخلِ خودِ ربات اجرا می‌شود و به همه‌چیز دسترسی دارد. برای کدِ دیگران _template_sandboxed.py را ببین.
"""
from falithmv.base import BaseAlgorithm, Result


class MyAlgorithm(BaseAlgorithm):
    number = 1000                 # شماره‌ی یکتا => Algorithm(1000)
    name = "my_algorithm"
    intent = "my_intent"          # برچسب نیت؛ در آمار و بنچمارک دیده می‌شود
    description = "توضیح کوتاه"
    priority = 0                  # در امتیاز برابر، بزرگ‌تر جلوتر است
    slow = False                  # True اگر شبکه می‌خواهد: بخش‌های کند موازی اجرا می‌شوند

    def match(self, ctx):
        """امتیاز ۰ تا ۱ برای «این بخش از پیام». باید سریع و بدون اثر جانبی باشد."""
        # ctx.plain = بدون نیم‌فاصله و کوچک‌شده ، ctx.formal = رسمی‌شده ، ctx.kind = question/request/statement ، ctx.q = تحلیل پرسش
        return 0.9 if "کلمه من" in ctx.plain else 0.0

    def run(self, ctx):
        # ctx.web / ctx.db / self.researcher / self.core.algorithm(n) در دسترس‌اند.
        # ctx.chat در روبیکا نمای محدودِ همین گفتگو است (memory، group(...)، history) و بیرون از آن None؛
        # هیچ راهی به گفتگوی دیگر ندارد و شناسه‌ها را هم نشان نمی‌دهد.
        # ctx.say(key, default, **slots) از بانک لحن (rcb/persona.py) جمله‌ای می‌سازد که تازگی گفته نشده است.
        return Result("جواب من", confidence=1.0, sources=[], data={})

    def on_data(self, ctx, item):
        # item = {"text","url","title","domain","origin"}  ->  True ذخیره، False دور بریز، None پیش‌فرض
        return None
