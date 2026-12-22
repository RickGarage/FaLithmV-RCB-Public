# -*- coding: utf-8 -*-
"""Algorithm(11): گپ معمولی — جوک، نظر، تعریف، انتقاد، حرف‌های خبری؛ تکیه‌گاه نهاییِ جمله‌هایی که پرسش نیستند"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.core import CLAIM

_RULES = [
    ("wrong", r"(?:اشتباه|غلط|چرت)(?: داری)? ?(?:گفتی|میگی|بود جوابت|جواب دادی)|جوابت (?:اشتباه|غلط)|اینکه (?:غلط|اشتباه)|^(?:غلطه|اشتباهه|نه اشتباهه|درست نیست)$"),
    ("insult", r"خنگی|احمقی|خیلی خری|بی ?مصرفی|به درد نمیخوری|بیشعوری|نفهمی|گیجی|خفه شو|مسخره ای|مزخرفی"),
    ("praise", r"باهوشی|کارت درسته|عاشقتم|دوستت دارم|خیلی خوبی$|چقدر خوبی|عالی (?:بودی|هستی)|بهترینی|آفرین|دمت گرم|باحالی|نازی|ایول داری"),
    ("joke", r"جوک|لطیفه|بخندون|یه چیز خنده ?دار"),
    ("opinion", r"(?:به )?نظرت|نظر ?(?:تو|خودت)|تو کدوم|کدوم(?:و| رو) (?:ترجیح|دوست)|دوست داری|طرفدار (?:چی|کی|کدوم)"),
    ("personal", r"چند سالته|سنت چنده|زن داری|شوهر داری|ازدواج کردی|دوست ?دختر داری|دوست ?پسر داری|کجا زندگی میکنی|اهل کجایی|بچه کجایی|غذا میخوری|میخوابی|مجردی|عاشق شدی"),
    ("ask_away", r"^(?:یه |یک |چند تا )?(?:سوال|کمک|راهنمایی)(?:ی|م)? ?(?:داشتم|دارم|میخوام|لازم دارم|کن|کنی)?$|^(?:میشه|میتونی|میتونم) (?:یه )?(?:سوال|کمک)[^؟]{0,12}$"),
]
_RULES = [(k, re.compile(p)) for k, p in _RULES]
_DEFAULT = {"wrong": "عذر می‌خواهم؛ لطفاً دقیق‌تر بگویید تا اصلاح کنم.", "insult": "اگر جوابم بد بود، بگویید کجایش اشتباه بود.",
            "praise": "لطف دارید!", "opinion": "من یک رباتم و نظر شخصی ندارم.", "personal": "من یک رباتم.", "ask_away": "بفرمایید.",
            "react": "متوجهم.", "called": "بله؟", "joke": "به یکی گفتند چرا ساعتت خوابیده؟ گفت شیفت شب بوده!"}


class Chitchat(BaseAlgorithm):
    number = 11
    name = "chitchat"
    intent = "chitchat"
    description = "گپ معمولی و واکنش به جمله‌های خبری"
    priority = 3

    @staticmethod
    def _key(ctx):
        if not ctx.plain:
            return "called"
        return next((k for k, rx in _RULES if rx.search(ctx.plain)), "ask_away" if ctx.kind == "filler" else "")

    def match(self, ctx):
        if ctx.greeting_only or ctx.extra.get("unresolved"):
            return 0.0
        if self._key(ctx):
            return 0.85
        # جمله‌ی خبری را در وب جستجو نمی‌کنیم؛ حرفِ آدم‌ها پرسش نیست
        return 0.3 if ctx.kind == "statement" and not ctx.q.pattern else 0.0

    def accepts(self, ctx):
        return True

    def run(self, ctx):
        key = self._key(ctx) or (ctx.facet("chitchat") if ctx.evidence.best == "chitchat" and ctx.evidence.p >= CLAIM else "react")
        data = {"key": key, "optional": key in ("react", "called", "ask_away")}
        if key == "joke":
            data["focus"] = {"again": "یه جوک بگو"}
        name = ctx.chat.first_name() if ctx.chat else None
        return Result(ctx.say(key, _DEFAULT[key], name=name), 0.6 if key != "react" else 0.4, data=data)
