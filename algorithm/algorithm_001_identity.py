# -*- coding: utf-8 -*-
"""Algorithm(1): پرسش درباره‌ی خودِ ربات — کی هستم، کی ساخته، چه کار بلدم، چه چیزی نیستم"""
import re
from falithmv.base import BaseAlgorithm, Result

_SKILL = (r"(?:مهارت|قابلیت|توانایی|وظیفه|وظایف|امکانات|هنر|کار)[^؟]{0,16}(?<![آ-ی])(?:داری|دارید|برخورداری|برخوردارید|بر عهده|به عهده|بلدی|انجام میدی|انجام می ?دهی)(?![آ-ی])|"
          r"(?:چه|چی) کمکی (?:از (?:تو|دستت) |ازت )?(?:برمیاد|بر میاد|میکنی|میتونی)")
_MAKER = r"(?:کی|چه کسی|که) ?(?:تو ?رو|تو را|تورو)? ?(?:ساختتت|ساختت|ساختدت|درستت کرده?|برنامه ?نویسیت کرده?|نوشتتت)|(?:از کی|از چه (?:زمانی|سالی|وقتی)|چند وقته) (?:وجود|به وجود|ساخته|درست|فعالیت|فعال)[^؟]{0,8}(?:داری|اومدی|آمدی|شدی|هستی|ی)$|(?:سازنده|خالق|برنامه ?نویس|توسعه ?دهنده) ?(?:ت|تون|تو|شما) (?:کیه|کیست|کیا|کیان|کی ?ه|کی هست)|(?:با|از) (?:چی|چه|چه زبونی) (?:ساختنت|ساخته شدی|نوشتنت)"
# «با کی رفتم شمال؟»: the speaker asks about themselves, whatever the model makes of «کی»
_THEMSELVES = re.compile(r"(?<![آ-ی])(?:با|از|به|پیش|دست|برای) (?:کی|کیا|چه کسی) (?:[آ-ی]+ ){0,3}(?!ساختم|نوشتم)[آ-ی]{2,}(?:تم|دم|تیم|دیم)(?: [آ-ی]+){0,2}[ ؟?]*$")
_PAT = re.compile(r"(تو|شما) (کی|که) ?(هستی|هستید|ای|هستین)|تو کیستی|اسم(ت|تان|تون|شما)? چیست|"
                  r"خودت(ان)? را معرفی|چهکار(ی|ها)? (میکنی|میتوانی|بلدی)|"
                  r"(تو )?(ربات|بات|آدم|انسان|هوش ?مصنوعی)(ی|ای|ید) *؟?$|(falithmv|فالیتم) (چیست|کیست)|کی (تو را|ترو) (ساخت|ساخته)|"
                  r"^(?:(?:یکم|یه کم|لطفا|بیشتر) )*(?:درباره|درباره ?ی|در مورد|راجع به) ?(?:تو|خودت|شما|خودتون|خودتان)(?: (?:یکم |بیشتر |یه کم )*(?:بگو|توضیح بده|توضیح بدید|حرف بزن|صحبت کن))?$|" + _SKILL + "|" + _MAKER, re.I)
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
        return 0.95 if _PAT.search(ctx.flat) and self.accepts(ctx) else 0.0

    def accepts(self, ctx):
        if re.match(r"^(?:(?:داری|الان|حالا|تو|خودت) )*(?:چه ?(?:کار|غلط)\S*|چیکار\S*|مشغول|سرگرم)(?: (?:داری|چی|چه کاری|الان|حالا)){1,3} (?:می ?کنی|هستی)(?: (?:الان|حالا))?[ ؟?]*$", ctx.plain):
            return False                                       # what it is doing now, not what it can do
        if ctx.kind == "thanks" and "؟" not in ctx.segment:
            return False
        if ctx.kind == "statement" and ctx.evidence.p < 0.6 and not any(re.search(rx, ctx.flat) for rx in (_SKILL, _MAKER, _PAT)):
            return False                                       # «این کارت من», «ممنونم که این کار رو می‌کنی»: said, not asked
        if _THEMSELVES.search(ctx.plain):
            return False
        return not re.match(r"^(?:الان |داری )?چه ?کار(?:ی|ها|ا)? (?:داری )?می ?کنی(?: الان)?[ ؟]*$", ctx.flat)          # «چیکار می‌کنی؟» is small talk

    def run(self, ctx):
        n = len(self.core)
        facet = "skills" if re.search(_SKILL, ctx.flat) else "maker" if re.search(_MAKER, ctx.flat) else ctx.facet("identity")
        intro = (f"من FaLithmV هستم؛ یک هسته‌ی فارسی‌زبان و الگوریتم‌محور (نه یک مدل زبانی). "
                 f"الان {n} الگوریتم دارم و هر ورودی را به مناسب‌ترین‌شان می‌سپارم. "
                 f"اگر جواب را ندانم در وب می‌گردم، می‌خوانم، تا مطمئن نشده‌ام جواب نمی‌دهم "
                 f"و هر داده‌ی مفیدی که ببینم در پایگاه‌دانشم ذخیره می‌کنم.")
        voice = {"name": "identity_name", "maker": "identity_maker", "skills": "identity_skills", "nature": "identity"}[facet]
        return Result(ctx.say(voice, _DEFAULT.get(facet, intro) if _PAT.search(ctx.flat) is None else intro, count=n),
                      data={"key": voice, "algorithms": [a.info() for a in self.core]})
