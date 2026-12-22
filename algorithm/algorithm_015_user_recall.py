# -*- coding: utf-8 -*-
"""Algorithm(15): جواب از حافظه‌ی خودِ کاربر («اسمم چیه؟»، «پروژه‌م چی بود؟»، «چی ازم یادته؟»)"""
import re
from falithmv.base import BaseAlgorithm, Result
from rcb.persona import copula

_WHAT = r"(?:چی|چیه|چیا|چه|کجا|کجاست|یادته|یادت|میدونی|بلدی|بود|کدوم)"
_RULES = [
    ("name", rf"(?:اسمم|اسم من) (?:رو )?{_WHAT}|^اسم(?:م| من|منو| منو) (?:رو )?بگو|^من کی(?:م|ام| هستم)$|منو میشناسی|میدونی من کیم"),
    ("project", rf"پروژه? ?(?:م|ام|هام| من| ما|مون)\b[^؟]{{0,30}}{_WHAT}|(?:رو|روی) چی کار میکردم"),
    ("city", rf"^(?:من )?کجا (?:زندگی میکنم|میشینم)|شهر(?:م| من) {_WHAT}|اهل کجام"),
    ("job", rf"(?:شغلم|شغل من|کارم) {_WHAT}|من چیکاره(?:م|ام)"),
    ("like", r"^(?:من )?(?:به |از )?(?:چی|چیا) (?:رو )?(?:دوست دارم|علاقه دارم|خوشم میاد)|(?:علاقه ?ها?م|علایقم) (?:چی|چیه|چیا|یادته)|به چی علاقه دارم"),
    ("dislike", r"^(?:من )?از (?:چی|چیا) (?:بدم میاد|متنفرم|خوشم نمیاد)"),
    ("all", r"(?:چی|چیا|چه چیزی)[^؟]{0,20}(?:ازم|از من|درباره ?(?:ی )?من|راجع به من|در مورد من)|(?:ازم|از من|درباره ?(?:ی )?من|راجع به من|در مورد من)[^؟]{0,15}(?:چی|چیا)|"
            r"گفته بودم یادت|یادداشتام"),
    ("talk", r"من[^؟]{0,20}(?:درباره|راجع به|در مورد) چی[^؟]{0,10}(?:حرف|صحبت|پیام)"),
]
_RULES = [(k, re.compile(p)) for k, p in _RULES]
_PHRASE = {"name": "اسمت {is_}", "city": "{} زندگی می‌کنی", "job": "شغلت {is_}", "like": "{} دوست داری", "dislike": "از {} خوشت نمیاد",
           "project": "روی {} کار می‌کنی", "note": "گفتی یادم بمونه: {}", "style": "جواب {} رو ترجیح می‌دی"}


class UserRecall(BaseAlgorithm):
    number = 15
    name = "user_recall"
    intent = "user_recall"
    description = "بازیابیِ امنِ حافظه‌ی همان کاربر در همان گفتگو"
    priority = 21

    @staticmethod
    def _key(ctx):
        return next((k for k, rx in _RULES if rx.search(ctx.plain)), "")

    def match(self, ctx):
        return 0.94 if ctx.chat and ctx.kind != "statement" and self._key(ctx) else 0.0

    def run(self, ctx):
        chat, key = ctx.chat, self._key(ctx)
        if key == "talk":
            mine = chat.my_topics()
            if not mine:
                return Result(chat.say("too_early"), 0.3)
            return Result(chat.say("your_topics", x=chat.join([t.value for t in mine])), mine[0].confidence, data={"estimate": True})
        if key == "name":
            name = chat.first_name()
            if name:
                return Result(chat.say("my_name", x=name))
            return Result(chat.say("name_unknown"), 0.5, data={"needs_profile": True})
        if key == "all":
            facts = chat.memory.recall(limit=8)
            if not facts:
                return Result(chat.say("about_you_none"), data={"needs_profile": True})
            return Result(chat.say("about_you", x=chat.join([_PHRASE[f.kind].format(f.value, is_=copula(f.value)) for f in facts])), data={"facts": len(facts)})
        facts = chat.memory.recall(key, 4)
        if not facts:
            return Result(chat.say("dont_remember"), 0.4)
        if key == "project":
            return Result(chat.say("your_projects", x=chat.join([f.value for f in facts])))
        return Result(chat.say("you_said", x=chat.join([_PHRASE[key].format(f.value, is_=copula(f.value)) for f in facts])))
