# -*- coding: utf-8 -*-
"""Algorithm(11): گپ معمولی — جوک، نظر، تعریف، انتقاد، حرف‌های خبری؛ تکیه‌گاه نهاییِ جمله‌هایی که پرسش نیستند"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import plain
from falithmv.core import CLAIM
from rcb.behavior import signals

_CARE = {"sad", "angry", "tired", "sick", "anxious", "sorry_loss", "crisis"}
_LAUGH = re.compile(r"[😂🤣😆😹😄😁]|خخ|ههه")
_RULES = [
    ("sorry", r"^(?:ببخشید|ببخش|معذرت|شرمنده|عذر|مزاحم(?:ت|تون)? شدم)(?! \S+ (?:چنده|کجاست|چیه))"),
    ("hush", r"^(?:لطفا |دیگه |میشه |یه کم )*(?:ساکت (?:شو|باش)|حرف نزن|هیس+|سکوت کن|چیزی نگو|زر نزن)(?: (?:دیگه|یه کم|بابا|لطفا|چند دقیقه|فعلا))*$"),
    ("slow", r"(?:دیر|کند|یواش) (?:جواب|حرف)|چرا جواب ?(?:نمیدی|نمی ?دی|ندادی)|چقدر (?:کندی|طولش میدی)"),
    ("peace", r"قهر (?:نکن|کردی|نباش)|ناراحت (?:نشو|شدی|نباش)|دلخور نشو|آشتی"),
    ("fine", r"^(?:خب |آره |اره )?(?:منم |من |من هم |ما هم )?(?:خوبم|خوبیم|بد نیستم|عالیم|عالی ام|سلامتی|شکر|خداروشکر|هستیم در خدمت)(?: (?:مرسی|ممنون|ممنونم|شکر|خداروشکر|هم|منم|خیلی|سلامتی))*$"),
    ("doubt", r"^(?:دروغ (?:نگو|میگی)|راست (?:میگی|میگین)|جدی(?: میگی)?|شوخی میکنی|مطمئنی|واقعا میگی|باور نمیکنم)$"),
    ("ack", r"^(?:باشه|باش|اوکی|اوک|ok|okay|حله|هوم|هممم*|اها|آها|اهان|آهان|خب|هیچی|همین|چشم|فهمیدم|گرفتم|که اینطور|عجب|اوهوم|آره|اره|نه|بله|صحیح|درسته|دقیقا|موافقم)(?: (?:باشه|اوکی|دیگه|پس|خب|آره|بابا|همین|حله|مرسی))*$"),
    ("unsure", r"^(?:خودمم |والا |واقعا |خب )?نمی ?دونم(?: (?:چیکار کنم|چی بگم|والا|دیگه|چی شده|چمه|چرا))?$"),
    ("wrong", r"(?:اشتباه|غلط|چرت)(?: داری)? ?(?:گفتی|میگی|بود جوابت|جواب دادی)|جوابت (?:اشتباه|غلط)|اینکه (?:غلط|اشتباه)|^(?:غلطه|اشتباهه|نه اشتباهه|درست نیست)$"),
    ("insult", r"خنگی|احمقی|خیلی خری|بی ?مصرفی|به درد نمیخوری|بیشعوری|نفهمی|گیجی|خفه شو|مسخره ای|مزخرفی"),
    ("praise", r"باهوشی|کارت درسته|عاشقتم|دوستت دارم|خیلی خوبی$|چقدر خوبی|عالی (?:بودی|هستی)|بهترینی|آفرین|دمت گرم|باحالی|نازی|ایول داری"),
    ("laugh", r"خنده ?دار (?:بود|جواب|گفتی)|خندیدم|خندوندی|مردم از خنده"),
    ("joke", r"جوک|لطیفه|بخندون|یه چیز خنده ?دار"),
    ("opinion", r"(?:به )?نظرت|نظر ?(?:تو|خودت)|تو کدوم|کدوم(?:و| رو) (?:ترجیح|دوست)|دوست داری|طرفدار (?:چی|کی|کدوم)"),
    ("personal", r"چند سالته|سنت چنده|زن داری|شوهر داری|ازدواج کردی|دوست ?دختر داری|دوست ?پسر داری|کجا زندگی میکنی|اهل کجایی|بچه کجایی|غذا میخوری|میخوابی|مجردی|عاشق شدی"),
    ("ask_away", r"^(?:یه |یک |چند تا )?(?:سوال|کمک|راهنمایی)(?:ی|م)? ?(?:داشتم|دارم|میخوام|لازم دارم|کن|کنی)?$|^(?:میشه|میتونی|میتونم) (?:یه )?(?:سوال|کمک)[^؟]{0,12}$"),
]
_RULES = [(k, re.compile(p)) for k, p in _RULES]
_WHAT_NOW = re.compile(r"^(?:خب |حالا |الان |پس |به ?نظرت |میگی )*(?:چیکار|چکار|چه کار|چی کار) کنم$")
_JOKE_VIEW = re.compile(r"بی ?مزه|بامزه|با ?حال|مسخره|لوس|(?:خوب|بد|بهتر|عالی|قدیمی|تکراری) (?:بود|نبود)|خندیدم|خنده دار")
_DEFAULT = {"hush": "چشم، ساکت می‌مانم.", "encourage": "قدم‌به‌قدم پیش بروید؛ از پسش برمی‌آیید.", "slow": "گاهی جستجو طول می‌کشد.", "peace": "دلخور نیستم.", "advice": "قدم‌به‌قدم پیش بروید.", "sorry": "اشکالی ندارد.", "fine": "چه خوب!", "doubt": "حقیقت را گفتم.", "ack": "باشه.", "unsure": "اشکالی ندارد؛ عجله‌ای نیست.", "laugh": "خوشحالم که خندیدید.",
            "joke_bad": "بعدی را بهتر می‌گویم.", "react_care": "می‌فهمم؛ گوش می‌دهم.", "react_happy": "چه خوب!",
            "wrong": "عذر می‌خواهم؛ لطفاً دقیق‌تر بگویید تا اصلاح کنم.", "insult": "اگر جوابم بد بود، بگویید کجایش اشتباه بود.",
            "praise": "لطف دارید!", "opinion": "من یک رباتم و نظر شخصی ندارم.", "personal": "من یک رباتم.", "vulgar": "ای بابا!", "ask_away": "بفرمایید.",
            "react": "متوجهم.", "called": "بله؟", "joke": "به یکی گفتند چرا ساعتت خوابیده؟ گفت شیفت شب بوده!"}


class Chitchat(BaseAlgorithm):
    number = 11
    name = "chitchat"
    intent = "chitchat"
    description = "گپ معمولی و واکنش به جمله‌های خبری"
    priority = 3

    @staticmethod
    def _key(ctx):
        if not re.search(r"\w", ctx.plain):                       # فقط شکلک، یا فقط صدا زدنِ ربات
            return "laugh" if _LAUGH.search(ctx.raw) else "ack" if ctx.raw.strip() else "called"
        focus = ctx.extra["focus"]
        if focus.again == "یه جوک بگو" and _JOKE_VIEW.search(ctx.plain):
            return "joke_bad" if re.search(r"بی ?مزه|مسخره|بد|لوس|قدیمی|تکراری|نخندیدم|نبود", ctx.plain) else "laugh"
        if ctx.kind == "statement" and dict(_RULES)["sorry"].match(plain(ctx.raw)) and not re.search(r"[؟?]", ctx.raw):
            return "sorry"
        key = next((k for k, rx in _RULES if rx.search(ctx.plain)), "ask_away" if ctx.kind == "filler" else "")
        if not key and not ctx.q.pattern:                         # فحش و شوخیِ زشت نه پرسشِ تحقیقی است نه تهدید
            seen = signals(ctx.segment)
            return "insult" if "insult" in seen else "vulgar" if "profanity" in seen else ""
        return key

    def match(self, ctx):
        if _WHAT_NOW.search(ctx.plain) and (ctx.extra["focus"].mood in _CARE or "نظرت" in ctx.plain):
            return 0.95
        if ctx.greeting_only:
            return 0.0
        if ctx.extra.get("unresolved"):                          # «کیرم تو این شانس»: «این» چیزی نمی‌پرسد
            return 0.94 if ctx.kind == "statement" and self._key(ctx) == "vulgar" else 0.0
        if self._key(ctx):
            return 0.85
        # جمله‌ی خبری را در وب جستجو نمی‌کنیم؛ حرفِ آدم‌ها پرسش نیست
        said = ctx.kind == "statement" or ctx.kind == "question" and ctx.evidence.best == "statement" and "؟" not in ctx.segment
        return 0.3 if said and not ctx.q.pattern else 0.0

    def accepts(self, ctx):
        return True

    def run(self, ctx):
        key = self._key(ctx) or (ctx.facet("chitchat") if ctx.evidence.best == "chitchat" and ctx.evidence.p >= CLAIM else "react")
        if key == "insult" and not self._key(ctx) and ctx.evidence.p < 0.7:
            key = "react"
        mood = ctx.extra["focus"].mood
        if _WHAT_NOW.search(ctx.plain):
            key = "advice"
        if key in ("react", "unsure", "ack") and mood in _CARE:
            key = "react_care"                                   # وسطِ درد دل «جالبه، خب بعدش؟» نمی‌گوییم
        elif key == "react" and mood in ("happy", "birthday"):
            key = "react_happy"
        data = {"key": key, "optional": key in ("react", "fine", "called", "ask_away", "ack", "react_care", "react_happy")}
        if key == "joke":
            data["focus"] = {"again": "یه جوک بگو"}
        name = ctx.chat.first_name() if ctx.chat else None
        return Result(ctx.say(key, _DEFAULT[key], name=name), 0.6 if key != "react" else 0.4, data=data)
