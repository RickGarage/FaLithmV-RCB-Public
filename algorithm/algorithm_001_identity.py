# -*- coding: utf-8 -*-
"""Algorithm(1): معرفی خود هسته (من کی هستم؟ چه کار می‌کنم؟)"""
import re
from falithmv.base import BaseAlgorithm, Result

_PAT = re.compile(r"(تو|شما) (کی|که) ?(هستی|هستید|ای|هستین)|تو کیستی|اسم(ت|تان|تون|شما)? چیست|"
                  r"خودت(ان)? را معرفی|چهکار(ی|ها)? (میکنی|میتوانی|بلدی)|"
                  r"(تو )?(ربات|بات|آدم|انسان|هوش ?مصنوعی)(ی|ای|ید) *؟?$|(falithmv|فالیتم) (چیست|کیست)|کی (تو را|ترو) (ساخت|ساخته)", re.I)


class Identity(BaseAlgorithm):
    number = 1
    name = "identity"
    intent = "identity"
    description = "معرفی هسته"
    priority = 10

    def match(self, ctx):
        return 0.95 if _PAT.search(ctx.flat) else 0.0

    def run(self, ctx):
        n = len(self.core)
        return Result(ctx.say("identity", count=n, default=
            f"من FaLithmV هستم؛ یک هسته‌ی فارسی‌زبان و الگوریتم‌محور (نه یک مدل زبانی). "
            f"الان {n} الگوریتم دارم و هر ورودی را به مناسب‌ترین‌شان می‌سپارم. "
            f"اگر جواب را ندانم در وب می‌گردم، می‌خوانم، تا مطمئن نشده‌ام جواب نمی‌دهم "
            f"و هر داده‌ی مفیدی که ببینم در پایگاه‌دانشم ذخیره می‌کنم."),
            data={"key": "identity", "algorithms": [a.info() for a in self.core]})
