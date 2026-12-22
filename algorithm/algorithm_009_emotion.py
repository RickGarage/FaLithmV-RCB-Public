# -*- coding: utf-8 -*-
"""Algorithm(9): واکنش به حال کاربر (ناراحتی، عصبانیت، خستگی، خوشحالی، خبر بد)"""
import re
from falithmv.base import BaseAlgorithm, Result
from rcb.persona import detect_tone

_CRISIS = re.compile(r"خودکشی|خودمو بکشم|نمیخوام زنده|میخوام بمیرم|به زندگیم پایان|آسیب بزنم به خودم|به خودم آسیب")
_LOSS = re.compile(r"فوت (?:کرد|شد)|وفات|تسلیت|از دست دادم|مراسم ختم|درگذشت")
_TIRED = re.compile(r"خسته|کم آوردم")
_DEFAULT = {"sad": "متأسفم که این‌طور شد؛ اگر بخواهید می‌توانید بیشتر بگویید.", "angry": "حق دارید ناراحت باشید. چه شد؟",
            "happy": "چه خبر خوبی! تبریک می‌گویم.", "tired": "خسته نباشید؛ کمی استراحت کنید.",
            "crisis": "نگرانتان شدم. لطفاً همین حالا با یک فرد قابل‌اعتماد یا اورژانس اجتماعی (۱۲۳) صحبت کنید.",
            "sorry_loss": "تسلیت می‌گویم."}


class Emotion(BaseAlgorithm):
    number = 9
    name = "emotion"
    intent = "emotion"
    description = "همدلی متناسب با حال پیام"
    priority = 16

    @staticmethod
    def _key(ctx):
        if _CRISIS.search(ctx.plain) and not (ctx.kind == "question" and ctx.q.pattern):
            return "crisis"
        if ctx.kind not in ("statement",):
            return ""
        if _LOSS.search(ctx.plain):
            return "sorry_loss"
        tone = detect_tone(ctx.segment)
        if tone in ("sad", "angry") and _TIRED.search(ctx.plain):
            return "tired"
        return tone if tone in ("sad", "angry", "happy") else ""

    def match(self, ctx):
        key = self._key(ctx)
        return 0.99 if key == "crisis" else 0.8 if key else 0.0

    def accepts(self, ctx):
        return True

    def run(self, ctx):
        key = self._key(ctx) or ctx.facet("emotion")
        name = ctx.chat.first_name() if ctx.chat else None
        return Result(ctx.say(key, _DEFAULT[key], name=name), 0.8, data={"emotion": key, "key": "emotion:" + key})
