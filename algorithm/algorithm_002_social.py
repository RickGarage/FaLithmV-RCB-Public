# -*- coding: utf-8 -*-
"""Algorithm(2): سلام تنها، احوال‌پرسی، تشکر، خداحافظی"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import flat, greeting_reply
from falithmv.segmenter import _HOW_TO
from rcb.projects import dumps

_HOW = re.compile(r"^(?:(?:الان |داری )+(?=چیکار|چه ?کار))?(?:خوبی|خوبین|خوبید|چطوری|چطورید|احوالت|چه\s*خبر|چخبر|سلامتی|خسته نباشی|چه کار(?:ا|ها)? میکنی|چهکار(?:ا|ها)? میکنی|چیکار(?:ا|ها)? میکنی|تو\s*چطوری"
                  r"|(?:(?:داری|الان|حالا|تو|خودت) )*(?:چه ?(?:کار|غلط)\S*|چیکار\S*|مشغول|سرگرم)(?: (?:داری|چی|چه|چه کاری|الان|حالا)){1,3} (?:میکنی|هستی)(?: (?:الان|حالا))?$"
                  r"|حالت\s*(?:چطور|خوب)\w*|حال\s*(?:و\s*احوال|تو|شما|تون|کارت|من)\b)")
_THANKS = re.compile(r"^(?:خیلی\s*)?(?:ممنون|مرسی|سپاس|تشکر|دمت\s*گرم|مچکر|متشکر|لطف (?:کردی|دارید|داری)|دستت\s*درد\s*نکنه|مخلصم|مخلصیم|چاکرم|چاکریم|نوکرم|کوچیکتم)")
_BYE = re.compile(r"^(?:خداحافظ|خدانگهدار|بای(?![آ-ی])|فعلا(?= (?:بای|خداحافظ|خدافظ|دیگه|رفتم|من رفتم|شب|بابای)|(?: داداش| عزیزم| رفیق| بچه ?ها)?$)|بدرود|خدافظ|شبت? ?بخیر|شب خوش|با ?بای|خدا ?نگه ?دار|خدا حافظ|(?:خب |دیگه |پس )*(?:من|ما) (?:دیگه )?(?:رفتم|رفتیم|برم|بریم)(?: دیگه| فعلا| بخوابم| بخوابیم| خدافظ)*$|(?:خب |دیگه |پس )*(?:رفتم|رفتیم|برم) (?:دیگه|فعلا|بخوابم)$|(?:تا فردا|تا بعد|می ?بینمت|می ?بینمتون)$)")
_NEWS = re.compile(r"^(?:(?:داری|الان|حالا|تو|خودت) )*(?:چه\s*خبر|چخبر|سلامتی|چه ?کار|چه ?غلط|چیکار|مشغول|سرگرم)")
_PLAN = re.compile(r"(?<![آ-ی])(?:باید|نباید|مجبورم|قراره|میخوام|نمیخوام|کاری|کارم)(?![آ-ی])")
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
        if _HOW_TO.match(ctx.plain):
            return 0.0                                      # «چطوری قورمه سبزی بپزم» asks for a recipe
        return 0.9 if (_HOW.search(t) or _THANKS.search(t) or _BYE.search(t)) else 0.0

    def accepts(self, ctx):
        # «باید برم دکتر» tells a plan; the model alone hears a goodbye in every «برم»
        return not (ctx.facet("social") == "bye" and _PLAN.search(ctx.plain))

    def _what(self, ctx, t):
        """thanks | bye | night | greet | news | how"""
        for what, rx in (("thanks", _THANKS), ("bye", _BYE), ("news", _NEWS), ("how", _HOW)):
            if rx.search(t):
                return "night" if what == "bye" and _NIGHT.search(t) else what
        return ctx.facet("social")

    def run(self, ctx):
        r = self._answer(ctx)
        # «سلام» or «چه خبر؟» after some days: the one moment to ask about their project (rate-limited in rcb/projects.py)
        if ctx.chat and r.data.pop("open", False) and ctx.raw_is_segment | ctx.greeting_only:
            p = ctx.chat.projects.follow_up()
            if p:
                due = p.due_at and p.due_at < ctx.chat.now
                key = "follow_due" if due else "follow_blocked" if p.known_blockers else "follow_project"
                r.response += " " + ctx.chat.say(key, x=p.title, m=p.next_expected_milestone)
                r.data["focus"] = {"kind": "project", "subject": "", "relation": "", "value": dumps(p)}
        return r

    def _answer(self, ctx):
        name = ctx.chat.first_name() if ctx.chat else None
        if ctx.greeting_only:
            g = ctx.greeting or ""
            base = greeting_reply(g)
            if flat(g).startswith("شب"):
                return Result(ctx.say("good_night", base, name=name), data={"greeting_included": True})
            return Result(ctx.say("greet", f"{base} من FaLithmV هستم؛ چه کمکی از من برمی‌آید؟", name=name),
                          data={"greeting_included": True, "open": True})
        t = _PUNCT.sub(" ", ctx.flat).strip()
        what = self._what(ctx, t)
        if what == "greet":
            return Result(ctx.say("greet", greeting_reply(ctx.plain), name=name), data={"greeting_included": True, "key": "greet", "open": True})
        if what == "thanks":
            return Result(ctx.say("thanks", "خواهش می‌کنم!", name=name), data={"optional": True, "key": "thanks"})
        if what in ("bye", "night"):
            return Result(ctx.say("good_night" if what == "night" else "bye", "خدانگهدار! موفق باشید.", name=name),
                          data={"optional": not ctx.chat, "key": "bye"})
        key = "whats_up" if what == "news" else "how_are_you"
        return Result(ctx.say(key, "ممنونم، خوبم! شما چطورید؟ هر چه می‌خواهید بپرسید.", name=name), data={"open": True})
