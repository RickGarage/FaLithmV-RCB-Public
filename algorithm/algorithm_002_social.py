# -*- coding: utf-8 -*-
"""Algorithm(2): سلام تنها، احوال‌پرسی، تشکر، خداحافظی"""
import re
from falithmv.base import BaseAlgorithm, Result

_HOW = re.compile(r"^(?:خوبی|خوبین|خوبید|چطوری|چطورید|احوالت|چه\s*خبر|تو\s*چطوری"
                  r"|حالت\s*(?:چطور|خوب)\w*|حال\s*(?:و\s*احوال|تو|شما|تون|کارت|من)\b)")
_THANKS = re.compile(r"^(?:خیلی\s*)?(?:ممنون|مرسی|سپاس|تشکر|دمت\s*گرم|مچکر|دستت\s*درد\s*نکنه)")
_BYE = re.compile(r"^(?:خداحافظ|خدانگهدار|بای|فعلا|بدرود|خدافظ)")
_PUNCT = re.compile(r"[؟?!.،,؛;…]+")


class Social(BaseAlgorithm):
    number = 2
    name = "social"
    description = "سلام، احوال‌پرسی، تشکر، خداحافظی"
    priority = 20

    def match(self, ctx):
        if ctx.greeting_only:
            return 1.0
        t = _PUNCT.sub(" ", ctx.flat).strip()
        return 0.9 if (_HOW.search(t) or _THANKS.search(t) or _BYE.search(t)) else 0.0

    def run(self, ctx):
        if ctx.greeting_only:
            g = ctx.greeting or ""
            from falithmv.fa_text import greeting_reply, flat
            base = greeting_reply(g)
            if flat(g).startswith("شب"):
                return Result(base, data={"greeting_included": True})
            return Result(f"{base} من FaLithmV هستم؛ چه کمکی از من برمی‌آید؟",
                          data={"greeting_included": True})
        t = _PUNCT.sub(" ", ctx.flat).strip()
        if _THANKS.search(t):
            return Result("خواهش می‌کنم!", data={"optional": True})
        if _BYE.search(t):
            return Result("خدانگهدار! موفق باشید.", data={"optional": True})
        return Result("ممنونم، خوبم! شما چطورید؟ هر چه می‌خواهید بپرسید.")
