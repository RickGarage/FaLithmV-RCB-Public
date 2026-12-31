# -*- coding: utf-8 -*-
"""Algorithm(9): واکنش به حال کاربر (ناراحتی، عصبانیت، خستگی، خوشحالی، خبر بد)"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import plain
from falithmv.appraisal import appraise
from falithmv.remark import angle
from falithmv.situations import situation, valence
from rcb.persona import detect_tone

_CRISIS = re.compile(r"خودکشی|خودمو بکشم|نمیخوام زنده|میخوام بمیرم|به زندگیم پایان|آسیب بزنم به خودم|به خودم آسیب")
_LOSS = re.compile(r"فوت (?:کرد|شد)|وفات|تسلیت|(?:مامان|بابا|مادر|پدر|داداش|برادر|خواهر|پسر|دختر|بچه|همسر|شوهر|خانم|زن|عمو|عمه|خاله|دایی|دوست|رفیق|عزیز|سگ|گربه|بزرگ)[آ-ی]{0,4} (?:[آ-ی]+ ){0,4}از دست داد|مراسم ختم|درگذشت")
_SORRY = re.compile(r"(?:ببخشید|ببخش|معذرت|شرمنده|مزاحم)")
_NO_GRIEF = ("eager", "torn", "lost_out", "wronged")       # a missed bus or a cheating shop: talked about in chitchat, not mourned
_NOT_FELT = re.compile(r"(?:استرس|اضطراب|نگران|دلشوره|درد|تب)\S* .*(?:نبود\S*|نیست\S*|ندارم|نداشتم|نشدم)$|نگران نباش|نگران نیستم")
_MISSES_YOU = re.compile(r"دلم (?:هم )?(?:خیلی )?(?:برات|واست|برای تو) (?:خیلی )?تنگ|دوستت دارم|خیلی دوست دارم$")
_DID = re.compile(r"(?:^| )ن?(?:می ?)?(?:رفت|خرید|رسید|خورد|اومد|گرفت|دید|برگشت|نشست|خوند|نوشت|پخت|فرستاد|برد|آورد|گذاشت|رس|خر|یا|ر)(?:م|یم)$|(?:^| )(?:خونه|اینجا|اونجا|سر کار|اینترنت|آنلاین) نیست$")
_INSIDE = re.compile(r"(?:^| )(?:حال|دل|اعصاب|حوصله|روحیه|بغض|گریه|تنها|غم|غصه)")
_TIRED = re.compile(r"خسته|کم آوردم")
# وضعیت‌هایی که با «ناراحت» و «خوشحال» فرق دارند و جوابِ خودشان را می‌خواهند
_STATES = [(k, re.compile(p)) for k, p in (
    ("sick", r"سرما خورد(?:م|گی دارم)|مریض(?:م| شدم)|تب (?:دارم|کردم|هم دارم)|(?:(?:سر|دل|معده|گلو|کمر|دندون|پا|دست|گوش)م? ?)?(?:خیلی )?درد (?:میکنه|میکرد|دارم|داشت|داشتم|گرفته)|حالت تهوع|آنفولانزا|کرونا گرفتم|"
             r"چی بخورم (?:که )?(?:زودتر )?خوب (?:شم|بشم)"),
    ("anxious", r"استرس|اضطراب|نگرانم|دلشوره|میترسم|مضطرب"),
    ("bored", r"حوصله? ?(?:م|ام)(?:و| رو)? (?:سر رفته|سررفته|نمیکشه)|حوصله ندارم|بیکارم|کاری ندارم بکنم"),
    ("sleepless", r"خوابم (?:نمیاد|نمیبره|نمی ?بره)|بی ?خوابی|بیخواب"),
    ("tired", r"منم? (?:هم )?تموم شدم$"),
    ("birthday", r"تولدمه|تولد(?:م| من) (?:امروز|فردا|امشب)|(?:امروز|امشب) تولد ?(?:م|منه)"))]
_DEFAULT = {"sad": "متأسفم که این‌طور شد؛ اگر بخواهید می‌توانید بیشتر بگویید.", "angry": "حق دارید ناراحت باشید. چه شد؟",
            "happy": "چه خبر خوبی! تبریک می‌گویم.", "sick": "امیدوارم زود خوب شوید؛ من پزشک نیستم.", "anxious": "نگرانی‌تان را می‌فهمم.", "bored": "می‌خواهید جوک بگویم؟",
            "sleepless": "بی‌خوابی سخت است.", "birthday": "تولدتان مبارک!", "missed": "من هم خوشحالم که آمدید.", "tired": "خسته نباشید؛ کمی استراحت کنید.",
            "crisis": "نگرانتان شدم. لطفاً همین حالا با یک فرد قابل‌اعتماد یا اورژانس اجتماعی (۱۲۳) صحبت کنید.",
            "sorry_loss": "تسلیت می‌گویم."}


class Emotion(BaseAlgorithm):
    number = 9
    name = "emotion"
    intent = "emotion"
    ceiling = 0.99
    description = "همدلی متناسب با حال پیام"
    priority = 16

    @staticmethod
    def _key(ctx):
        if _CRISIS.search(ctx.plain) and not (ctx.kind == "question" and ctx.q.pattern):
            return "crisis"
        state = next((k for k, rx in _STATES if rx.search(ctx.plain)), "")
        if state and ctx.kind == "statement" and _NOT_FELT.search(ctx.plain):
            state = ""                                            # «استرسم از همیشه بیشتر نبود»
        if state and not (ctx.kind == "question" and (ctx.q.pattern or state != "sick")):
            return state
        if ctx.kind == "statement" and _MISSES_YOU.search(ctx.plain):
            return "missed"
        if ctx.kind not in ("statement",) or _SORRY.match(plain(ctx.raw)):
            return ""
        if _LOSS.search(ctx.plain):
            return "sorry_loss"
        if angle(ctx.plain) in _NO_GRIEF:
            return ""
        felt = appraise(ctx.segment)
        if felt in ("relief", "soothed", "regret", "grief", "trouble") or _MISSES_YOU.search(ctx.plain):
            return ""                                             # said better by what happened than by a mood
        tone = detect_tone(ctx.segment)
        if tone in ("sad", "angry") and felt in ("joy", "delight", "eager"):
            return ""
        but = re.search(r" (?:ولی|اما) (.+)$", ctx.plain)
        if but and detect_tone(but.group(1)) in ("sad", "happy") or but and "خوش گذشت" in but.group(1):
            return "happy" if "خوش گذشت" in but.group(1) else detect_tone(but.group(1))       # what comes after «ولی» counts
        if tone in ("sad", "angry") and _TIRED.search(ctx.plain):
            return "tired"
        return tone if tone in ("sad", "angry", "happy") else ""

    def match(self, ctx):
        key = self._key(ctx)
        return 0.99 if key == "crisis" else 0.95 if key in dict(_STATES) else 0.8 if key else 0.0

    def accepts(self, ctx):
        if ctx.kind == "statement" and _DID.search(ctx.plain) and not _INSIDE.search(ctx.plain) and not self._key(ctx) and not appraise(ctx.segment):
            return False                                         # «رفتم نون خریدم», «کسی خونه نیست»: says what happened and no word of how it feels
        # «رفتم بازار خرید کردم»: the model alone is no reason to congratulate somebody
        if ctx.facet("emotion") in ("sad", "anxious", "angry") and angle(ctx.plain) in _NO_GRIEF:
            return False                                         # «دل تو دلم نیست» is no sorrow
        if ctx.kind == "statement" and ctx.facet("emotion") in ("sad", "anxious", "angry", "tired") and not self._key(ctx):
            felt = appraise(ctx.segment)
            if felt in ("relief", "soothed", "regret", "joy", "delight", "eager", "grief", "trouble") or _MISSES_YOU.search(ctx.plain) or not felt and ctx.evidence.p < 0.9 and len(ctx.plain.split()) > 4:
                return False                                     # about a longer remark the model alone is a guess; «دمغم حسابی» or «بی‌کسی» says little else
        if ctx.kind == "question" and ctx.chat and ctx.chat.recollect(ctx.segment, ctx.kind)[1]:
            return False                                         # «داداشم کجا رفته؟»: they told it earlier and want to hear it, not to be comforted
        return not _SORRY.match(plain(ctx.raw)) and not (ctx.chat and ctx.facet("emotion") == "happy" and not self._key(ctx) and valence(ctx.plain) != "good" and ctx.evidence.p < 0.9)

    def run(self, ctx):
        key = self._key(ctx) or ctx.facet("emotion")
        s = situation(ctx.plain) if ctx.chat and key in ("sad", "angry", "happy", "anxious", "tired", "sleepless", "sick", "bored") else None
        if s and (key != "sick" or s["id"] == "body_ache"):       # what happened is known, so the answer is about that and not only about the mood
            options = s.get("bad" if key in ("sad", "angry") else valence(ctx.plain)) or s["react"]
            return Result(options[ctx.chat.pick(s["id"] + ":" + key, options)], 0.8,
                          data={"emotion": key, "key": "emotion:" + key, "focus": {"mood": key}, "topic": s["id"], "because": s["why"][0]})
        name = ctx.chat.first_name() if ctx.chat else None
        return Result(ctx.say(key, _DEFAULT[key], name=name), 0.8, data={"emotion": key, "key": "emotion:" + key, "focus": {"mood": key}})
