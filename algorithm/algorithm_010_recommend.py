# -*- coding: utf-8 -*-
"""Algorithm(10): پیشنهاد فیلم، کتاب، بازی و موسیقی از یک فهرست گزیده، با توجه به سلیقه و ژانر"""
import random
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import plain
from falithmv.intent import evidence
from rcb.persona import detect_tone

_DID = re.compile(r"(?<![آ-ی])(?:دید|خورد|خوند|پخت|درست کرد|بازی کرد|گوش (?:داد|کرد)|تموم کرد|خرید|گرفت|سفارش داد)(?:م|یم|ه بودم|ه بودیم)$")
_WISH = re.compile(r"معرفی|پیشنهاد|توصیه|بگو|بده|بگید|سراغ داری|بلدی|شبیه|مثل")
_ASK = re.compile(r"معرفی|پیشنهاد|(?:شام|ناهار|نهار|صبحانه|صبحونه|غذا) چی|چی (?:بخورم|بپزم|درست کنم|ببینم|بخونم|بازی کنم|گوش بدم|گوش کنم)|بگو ببینم|سراغ داری|بلدی|خوب چی|توصیه|(?:^| )(?:یه|یک|یکی|چند ?تا|دو تا) \S+(?: \S+){0,2} (?:بگو|بده|بنداز|بذار|میخوام)(?: |$)")
_KINDS = [("film", r"فیلم|سریال|سینما|انیمه|movie|چی ببینم"), ("book", r"کتاب|رمان|چی بخونم|book"),
          ("game", r"بازی|گیم|game"), ("music", r"آهنگ|موسیقی|موزیک|آلبوم|music|چی گوش"),
          ("food", r"غذا|شام|ناهار|نهار|صبحانه|صبحونه|خوراک|دسر|چی بخورم|چی بپزم|food")]
_KINDS = [(k, re.compile(p)) for k, p in _KINDS]
_MOOD = [(re.compile(p), t) for p, t in ((r"خنده ?دار|کمدی|طنز|بامزه|شاد|بخندیم|بخندم|حال و ?هوا|روحیه|دلم باز", "خنده"), (r"آروم|آرام|خواب|ریلکس|سبک", "آروم"),
                                        (r"رفیق|دوست(?:ام|ان|هام)|بچه ?ها|چند ?نفره|دورهمی", "چندنفره"), (r"ترسناک|وحشت", "ترسناک"), (r"کوتاه", "کوتاه"))]
_FA = {"film": "فیلم", "book": "کتاب", "game": "بازی", "music": "موسیقی", "food": "غذا"}
# (عنوان، دلیل کوتاه، برچسب‌ها)
ITEMS = {
    "film": [("جدایی نادر از سیمین", "یه درام ایرانی که اسکار هم گرفته", "درام ایرانی"), ("درباره‌ی الی", "معمایی و پرتنشه", "معمایی ایرانی درام"),
             ("اجاره‌نشین‌ها", "کمدی قدیمی که هنوزم می‌خندونه", "کمدی ایرانی خنده دار"), ("مارمولک", "هم خنده‌داره هم حرف داره", "کمدی ایرانی خنده دار"),
             ("تلقین", "علمی‌تخیلیه و مغز آدم رو درگیر می‌کنه", "علمی تخیلی"), ("بین ستاره‌ای", "فضاییه و احساسی", "علمی تخیلی فضا"),
             ("درخشش", "ترسناک کلاسیک کوبریک", "ترسناک"), ("احضار", "اگه ترسناک دوست داری", "ترسناک"),
             ("شهر اشباح", "انیمه‌ی میازاکیه، خیلی قشنگ", "انیمه فانتزی"), ("رستگاری در شاوشنک", "درباره‌ی امید و رفاقته", "درام"),
             ("پاراسایت", "پر از غافلگیریه", "درام معمایی کره ای"), ("دوازده مرد خشمگین", "همه‌ش تو یه اتاقه ولی میخکوب می‌شی", "درام")],
    "book": [("بوف کور", "نوشته‌ی صادق هدایت، کوتاه و سنگین", "ایرانی رمان"), ("سووشون", "رمان سیمین دانشور از شیراز زمان جنگ", "ایرانی رمان تاریخی"),
             ("شازده کوچولو", "کوتاهه ولی هر بار یه چیز تازه داره", "کوتاه"), ("۱۹۸۴", "از جورج اورول، تلخ و هوشمندانه", "رمان علمی تخیلی"),
             ("انسان خردمند", "تاریخ آدمیزاد به زبون ساده", "تاریخ علمی"), ("ملت عشق", "عاشقانه و عرفانیه", "عاشقانه رمان"),
             ("کیمیاگر", "کوتاه و انگیزشیه", "انگیزشی کوتاه"), ("قتل در قطار سریع‌السیر", "معمایی از آگاتا کریستی", "پلیسی معمایی جنایی"),
             ("راهنمای کهکشان برای اتواستاپ‌زن‌ها", "طنز علمی‌تخیلیه", "طنز علمی تخیلی خنده دار")],
    "game": [("ماینکرفت", "هر جور دلت بخواد می‌سازی", "ساختن چندنفره"), ("پرتال ۲", "معمایی و بامزه‌ست", "فکری معمایی"),
             ("استاردو ولی", "آروم و دلچسبه", "آروم"), ("راکت لیگ", "با رفیقا خیلی می‌چسبه", "چندنفره ورزشی"),
             ("هالو نایت", "سخته ولی خیلی خوش‌ساخته", "سخت اکشن"), ("شطرنج آنلاین", "رایگانه و همیشه حریف هست", "فکری رایگان موبایل"),
             ("ویچر ۳", "داستانش واقعاً قویه", "داستانی نقش آفرینی"), ("امانگ آس", "برای جمع دوستانه عالیه", "چندنفره موبایل")],
    "music": [("آلبوم شب، سکوت، کویر", "از شجریان و کیهان کلهر", "سنتی ایرانی آروم"), ("نینوا", "از حسین علیزاده، ساز و ارکستر", "سنتی ایرانی بی کلام"),
              ("چهار فصل ویوالدی", "کلاسیکی که همه‌جا جواب می‌ده", "کلاسیک بی کلام"), ("آلبوم Dark Side of the Moon", "راک کلاسیک از پینک فلوید", "راک خارجی"),
              ("Happy از فارل ویلیامز", "شاده و سخته باهاش یه جا بشینی", "شاد خنده"), ("Three Little Birds از باب مارلی", "سبک و خوش‌حاله", "شاد آروم خنده"),
              ("آهنگ‌های فرهاد مهراد", "صداش با حال‌وهوای شب می‌خونه", "ایرانی قدیمی")],
    "food": [("ماکارونی", "ساده‌ست و کمتر کسی بدش میاد", "سریع ساده"), ("املت", "ده دقیقه‌ای حاضره", "سریع ساده صبحانه"), ("قورمه‌سبزی", "وقت می‌بره ولی ارزشش رو داره", "ایرانی سنتی"),
             ("کتلت", "سردشم خوشمزه‌ست", "ایرانی ساده"), ("عدسی", "گرم و سبکه", "سبک گیاهی صبحانه ساده"), ("کشک بادمجون", "گیاهیه و با نون داغ عالیه", "گیاهی ایرانی سنتی"),
             ("سالاد شیرازی با کوکوسبزی", "سبک و تازه‌ست", "سبک گیاهی ایرانی"), ("جوجه‌کباب", "برای دورهمی جواب می‌ده", "چندنفره ایرانی کباب")],
}


class Recommend(BaseAlgorithm):
    number = 10
    name = "recommend"
    intent = "recommend"
    ceiling = 0.91
    description = "پیشنهاد فیلم، کتاب، بازی و موسیقی"
    priority = 13

    def accepts(self, ctx):
        return bool(_ASK.search(ctx.plain) or any(rx.search(ctx.plain) for _, rx in _KINDS) or ctx.evidence.p >= 0.6)

    @staticmethod
    def _wanted(ctx, tags):
        """برچسب‌هایی که خودِ جمله یا حالِ پیام می‌خواهد؛ اگر چیزی نگفته، سلیقه‌ای که خودِ کاربر گفته."""
        named = [t for rx, t in _MOOD if rx.search(ctx.plain)]
        named += [t for t in tags if len(t) > 2 and t in ctx.plain]
        if named:
            return named
        if ctx.extra["focus"].mood in ("sad", "angry", "tired", "anxious") or detect_tone(ctx.raw) in ("sad", "angry") or evidence(ctx.raw).facet("emotion") in ("sad", "tired") and evidence(ctx.raw).of("emotion") > .3:
            return ["خنده", "آروم", "کمدی", "فانتزی"]          # کسی که خسته یا دلگیر است فیلمِ تلخ نمی‌خواهد
        liked = " ".join(plain(m.value) for kind in ("like", "favorite:", "game", "hobby") for m in ctx.chat.memory.recall(kind)) if ctx.chat else ""
        return [t for t in tags if len(t) > 3 and t in liked]

    @staticmethod
    def _kind(ctx):
        return next((k for k, rx in _KINDS if rx.search(ctx.plain)), None)

    def match(self, ctx):
        return 0.91 if self._kind(ctx) and _ASK.search(ctx.plain) and not self._tells(ctx) else 0.0

    @staticmethod
    def _tells(ctx):
        """«دیشب یه فیلم قشنگ دیدم», «ناهار چی خوردم»: about what they did, no wish for a suggestion."""
        return bool(_DID.search(ctx.plain)) and not _WISH.search(ctx.plain)

    def accepts(self, ctx):
        return not self._tells(ctx)

    def run(self, ctx):
        kind = self._kind(ctx)
        if not kind:                                             # «یه گوشی خوب معرفی کن»: فیلم پیشنهاد نمی‌دهیم
            return Result(ctx.say("rec_ask", "در فیلم، کتاب، بازی، موسیقی و غذا می‌توانم پیشنهاد بدهم؛ کدام؟"), 0.5, data={"key": "rec_ask"})
        items = ITEMS[kind]
        own = plain(_FA[kind])
        wanted = self._wanted(ctx, [t for _, _, tags in items for t in tags.split() if t not in own])
        if "ترسناک" not in wanted:                               # not everybody likes horror: only on request
            items = [i for i in items if "ترسناک" not in i[2].split()]
        pool = [i for i in items if any(t in i[2].split() for t in wanted)] or items
        i = ctx.chat.pick("rec_" + kind, [p[0] for p in pool]) if ctx.chat else random.randrange(len(pool))
        title, why, _ = pool[i]
        asked = [t for rx, t in _MOOD if rx.search(ctx.plain)]
        near = ctx.say("rec_near", "دقیقاً همان مدل را ندارم.") + " " if asked and pool is items else ""
        return Result(near + ctx.say("rec_" + kind, f"{_FA[kind]} «{title}» را پیشنهاد می‌کنم؛ {why}.", x=title, w=why), 0.8,
                      data={"kind": kind, "title": title, "focus": {"kind": "recommend", "subject": title, "relation": "", "mood": "", "again": f"یه {_FA[kind]} معرفی کن"}})
