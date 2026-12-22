# -*- coding: utf-8 -*-
"""Algorithm(2): سلام تنها، احوال‌پرسی، تشکر، خداحافظی"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import flat, greeting_reply

_HOW = re.compile(r"^(?:خوبی|خوبین|خوبید|چطوری|چطورید|احوالت|چه\s*خبر|چخبر|سلامتی|خسته نباشی|چه کار(?:ا|ها)? میکنی|چهکار(?:ا|ها)? میکنی|چیکار(?:ا|ها)? میکنی|تو\s*چطوری"
                  r"|حالت\s*(?:چطور|خوب)\w*|حال\s*(?:و\s*احوال|تو|شما|تون|کارت|من)\b)")
_THANKS = re.compile(r"^(?:خیلی\s*)?(?:ممنون|مرسی|سپاس|تشکر|دمت\s*گرم|مچکر|دستت\s*درد\s*نکنه)")
_BYE = re.compile(r"^(?:خداحافظ|خدانگهدار|بای|فعلا|بدرود|خدافظ|شبت? ?بخیر|شب خوش)")
_NEWS = re.compile(r"^(?:چه\s*خبر|چخبر|سلامتی|چه ?کار|چیکار)")
_NIGHT = re.compile(r"^شب")
_PUNCT = re.compile(r"[؟?!.،,؛;…]+")


class Social(BaseAlgorithm):
    number = 2
    name = "social"
    intent = "social"
    description = "سلام، احوال‌پرسی، تشکر، خداحافظی"
    priority = 20

    def match(self, ctx):
        if ctx.greeting_only:
            return 1.0
        t = _PUNCT.sub(" ", ctx.flat).strip()
        return 0.9 if (_HOW.search(t) or _THANKS.search(t) or _BYE.search(t)) else 0.0

    def run(self, ctx):
        name = ctx.chat.first_name() if ctx.chat else None
        if ctx.greeting_only:
            g = ctx.greeting or ""
            base = greeting_reply(g)
            if flat(g).startswith("شب"):
                return Result(ctx.say("good_night", base, name=name), data={"greeting_included": True})
            return Result(ctx.say("greet", f"{base} من FaLithmV هستم؛ چه کمکی از من برمی‌آید؟", name=name),
                          data={"greeting_included": True})
        t = _PUNCT.sub(" ", ctx.flat).strip()
        if _THANKS.search(t):
            return Result(ctx.say("thanks", "خواهش می‌کنم!", name=name), data={"optional": True, "key": "thanks"})
        if _BYE.search(t):
            return Result(ctx.say("good_night" if _NIGHT.search(t) else "bye", "خدانگهدار! موفق باشید.", name=name),
                          data={"optional": not ctx.chat, "key": "bye"})
        key = "whats_up" if _NEWS.search(t) else "how_are_you"
        return Result(ctx.say(key, "ممنونم، خوبم! شما چطورید؟ هر چه می‌خواهید بپرسید.", name=name))
