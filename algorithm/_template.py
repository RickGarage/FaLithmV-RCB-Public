# -*- coding: utf-8 -*-
"""
قالب یک الگوریتم تازه. این فایل با _ شروع می‌شود پس بار نمی‌شود.
کپی‌اش کن، اسمش را algorithm_<n>_<name>.py بگذار و number را یکتا انتخاب کن (۱۰۰۰ به بعد برای کاربران).
"""
from falithmv.base import BaseAlgorithm, Result


class MyAlgorithm(BaseAlgorithm):
    number = 1000                 # شماره‌ی یکتا => Algorithm(1000)
    name = "my_algorithm"
    description = "توضیح کوتاه"
    priority = 0

    def match(self, ctx):
        # ctx.formal = متن رسمی‌شده ، ctx.flat = بدون نیم‌فاصله ، ctx.q = تحلیل پرسش
        return 0.9 if "کلمه‌ی_من" in ctx.formal else 0.0

    def run(self, ctx):
        # ctx.web / ctx.db / self.researcher / self.core.algorithm(n) در دسترس‌اند
        return Result("جواب من", confidence=1.0, sources=[], data={})

    def on_data(self, ctx, item):
        # item = {"text","url","title","domain","origin"}  ->  True ذخیره، False دور بریز، None پیش‌فرض
        return None
