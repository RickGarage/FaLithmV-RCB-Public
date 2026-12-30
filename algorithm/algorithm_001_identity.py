# -*- coding: utf-8 -*-
"""Algorithm(1): پرسش درباره‌ی خودِ ربات — کی هستم، کی ساخته، چه کار بلدم، چه چیزی نیستم"""
import re
from falithmv.base import BaseAlgorithm, Result

_PAT = re.compile(r"(تو|شما) (کی|که) ?(هستی|هستید|ای|هستین)|تو کیستی|اسم(ت|تان|تون|شما)? چیست|"
                  r"خودت(ان)? را معرفی|چهکار(ی|ها)? (میکنی|میتوانی|بلدی)|"
                  r"(تو )?(ربات|بات|آدم|انسان|هوش ?مصنوعی)(ی|ای|ید) *؟?$|(falithmv|فالیتم) (چیست|کیست)|کی (تو را|ترو) (ساخت|ساخته)", re.I)
_DEFAULT = {
    "maker": "من پروژه‌ی متن‌باز FaLithmV هستم؛ آدم‌ها کدم را با پایتون نوشته‌اند.",
    "nature": "من FaLithmV هستم؛ یک رباتِ الگوریتم‌محور، نه انسان و نه مدل زبانی. احساس واقعی ندارم.",
}


class Identity(BaseAlgorithm):
    number = 1
    name = "identity"
    intent = "identity"
    ceiling = 0.95
    description = "معرفی هسته"
    priority = 10

    def match(self, ctx):
        return 0.95 if _PAT.search(ctx.flat) else 0.0

    def accepts(self, ctx):
        return True

    def run(self, ctx):
        n = len(self.core)
        facet = ctx.facet("identity")
        intro = (f"من FaLithmV هستم؛ یک هسته‌ی فارسی‌زبان و الگوریتم‌محور (نه یک مدل زبانی). "
                 f"الان {n} الگوریتم دارم و هر ورودی را به مناسب‌ترین‌شان می‌سپارم. "
                 f"اگر جواب را ندانم در وب می‌گردم، می‌خوانم، تا مطمئن نشده‌ام جواب نمی‌دهم "
                 f"و هر داده‌ی مفیدی که ببینم در پایگاه‌دانشم ذخیره می‌کنم.")
        voice = {"name": "identity_name", "maker": "identity_maker", "skills": "identity_skills", "nature": "identity"}[facet]
        return Result(ctx.say(voice, _DEFAULT.get(facet, intro) if _PAT.search(ctx.flat) is None else intro, count=n),
                      data={"key": voice, "algorithms": [a.info() for a in self.core]})
