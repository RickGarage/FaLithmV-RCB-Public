# -*- coding: utf-8 -*-
"""Algorithm(11): گپ معمولی — جوک، نظر، تعریف، انتقاد، حرف‌های خبری؛ تکیه‌گاه نهاییِ جمله‌هایی که پرسش نیستند"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import L, plain
from falithmv.core import CLAIM
from falithmv.need import ASKS, MINE, _ORIGIN, asks_definition, is_yours, web_need
from falithmv.purpose import purpose, topic_of
from falithmv.remark import angle, tone
from falithmv.appraisal import admires, appraise
from falithmv.situations import MINE_ENDING, about_speaker, mirror, notion, situation, valence
from rcb.behavior import signals
from rcb.insight import SENSITIVE
from rcb.profile import extract_all
import zlib

_CARE = {"sad", "angry", "tired", "sick", "anxious", "sorry_loss", "crisis"}
_LAUGH = re.compile(r"[😂🤣😆😹😄😁]|خخ|ههه")
# ---- talk about the bot and the two of us
_BANTER = [(k, re.compile(p)) for k, p in (
    ("so_what", r"^(?:خب |حالا )*(?:که چی|به (?:من|تو|ما) چه)(?: (?:حالا|بابا|اصلا|اصن))?$"),
    ("sulking", r"^(?:چرا |باز )*قهری(?: (?:با من|باهام|حالا|باز))?$"),
    ("idle", r"^(?:الان |تو )*(?:بیکاری|کار و زندگی نداری)(?: الان)?$"),
    ("joking", r"شوخی (?:کردم|بود|میکنم)|الکی گفتم|سر ?به ?سرت گذاشتم"),
    ("love_me", r"دوس(?:ت)?م داری|عاشقمی|دوستمی|قبولم داری"),
    ("roast_self", r"(?:خودت(?:و| رو)|از خودت) (?:مسخره|دست بنداز|بد بگو|انتقاد)"),
    ("no_mood", r"^(?:چرا |امروز )?(?:حال نداری|بی ?حالی|حوصله نداری|خسته ای|خوابی|ناراحتی|چته)(?: امروز)?$"),
    ("talk_much", r"(?:چقدر?|چه|خیلی|کم) (?:حرف (?:میزنی|بزن)|پرحرفی|وراجی)|پرحرف"),
    ("mocking", r"(?:مسخره|دست|سرکار|اسکل)(?:م| منو)? (?:میکنی|کردی|میندازی|گذاشتی)"),
    ("fed_up", r"از دستت (?:خسته|کلافه|دیوونه|عاصی)|(?:خسته|کلافه|دیوونه)م کردی|رو اعصابی"),
    ("shoo", r"^(?:برو )?(?:گم ?شو|بابا|ولم کن|دور شو)(?: بابا| دیگه)?$|^برو گم ?شو"),
    ("really", r"^(?!نه$|بابا$|جدی$)(?:(?:نه|بابا|واقعا|جدا|جدی|عه|وا|جون من|به خدا|راست میگی)(?: |$))+$"),
    ("play", r"(?:میای|پایه ای|بیا|میخوای)(?: باهم| با هم| یه دست| یکم)* بازی(?: کنیم| بکنیم)?$"),
    ("will_do", r"^(?:باشه|اوکی|حله|چشم|خب|مرسی|آها)[،, ]+(?:\S+ ){0,3}(?:میکنم|میرم|میدم|میزنم|میگم|میخونم|میبینم|میخرم|میشم|بکنم)$"),
    ("cool", r"^(?:ایول |واو |وای |به ?به )*(?:چه|چقدر|خیلی) (?:باحال|خفن|خوب|جالب|عالی|قشنگ)(?:ه|ی|یه)?$|^ایول$"),
    ("bot_likes", r"^(?:تو|خودت) (?:چی|به چی|از چی|چه) (?:دوست داری|علاقه داری|خوشت میاد)$"))]
_FROM_TONE = {"whence", "repeating", "outrage", "blow", "hassle", "win", "gasp", "guess", "promised", "confused", "astonished", "bad_day", "not_that", "dare", "poke", "thanks_not", "kind", "worry", "alone"}        # recognised although it is phrased like a question
_TONE_FIRST = {"whence", "repeating", "outrage", "blow", "win", "gasp", "guess", "worry", "alone", "confused", "thanks_not", "at_last"}
_FELT = {"blow": "sad", "hassle": "angry", "win": "happy", "worry": "sad", "alone": "sad", "bad_day": "sad", "at_last": "happy", "again": "angry", "left_over": "tired"}     # what the next message should know
_WORD = {w: g for g, ws in (("good", "خفن خوشگل باهوش جذاب بامزه باحال خوشتیپ زرنگ قوی مهربون خوب خاص شاخ گل ناز شیرین عاقل خوش‌اخلاق خوشگله"), ("bad", "خنگ زشت احمق بد تنبل ضعیف بیشعور کودن بی‌مزه چاق لاغر بازنده بدشانس نفهم خل دیوونه")) for w in ws.split()}
_VIEW = re.compile(rf"^(?:خب |راستی )?(?:به ?نظرت )?(?P<me>من|خودم)(?: واقعا| خیلی| هم)? (?:(?:آدم|بچه|پسر|دختر|رفیق) )?(?P<w>[{L}]{{2,10}}?)(?:یم|ی ام| هستم|ام|م)$")
_OR = re.compile(r"^(?:به ?نظرت |بین |از بین |کدوم بهتره |حالا |خب )*(?P<a>\S+(?: \S+){0,2}?)(?: بهتره| بهتر است| خوبه| بهترن)? یا (?P<b>\S+(?: \S+){0,2}?)(?: کدوم(?:ش|شون|و| رو)?)?(?: بهتره| بهترن| خوبه| رو دوست داری| دوست داری| رو ترجیح میدی| ترجیح میدی)?$|"
                 r"^کی بهتره (?P<c>من|تو) یا (?P<d>من|تو)$")
_RIVALS = [{"استقلال", "پرسپولیس", "آبی", "قرمز", "تراکتور", "سپاهان", "رئال", "بارسا", "بارسلونا", "رئال مادرید", "مسی", "رونالدو"}]
_DOING = re.compile(rf"^(?:نه|ن?[{L}]{{2,}}م)$")
_NOTION = re.compile(rf"یعنی چی|(?<![{L}])(?:چیه|چیست|چی هست|کیه|کیست|چی|میاره|میخره|وجود داره|هست|مهمه|نظرت|چطوره|ارزش داره)(?![{L}])")
_THIN = set("به نظرت بنظرت نظر تو چیه چی یعنی چیست کیه کیست هست معنی معنای واقعی میاره میخره آدم رو وجود داره مهمه درباره ی راجع در مورد از خب اصلا واقعا این که چطوره ارزش و".split())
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
    ("praise", r"^(?:فدات|قربونت|فدایی داری)(?: (?:شم|بشم|برم))?$|باهوشی|کارت درسته|عاشقتم|دوستت دارم|خیلی خوبی$|چقدر خوبی|عالی (?:بودی|هستی)|بهترینی|آفرین|دمت گرم|باحالی|نازی|ایول داری"),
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

_OURS = re.compile(rf"[{L}]{{2,}}(?:مون|مه)(?![{L}])|(?<![{L}])(?:هنوز|من|ما|منو|خودم)(?![{L}])")
# somebody or something is described: «علی آدم مؤدبیه», «این کوچه همیشه ساکته»
_DESCRIBES = re.compile(rf"^(?!نکنه |شاید |نه |آره |اره |خب |اگه |ولی |چون |که |من |تو |ما |شما |چه |عجب )(?:[{L}]+ ){{1,7}}(?:[{L}]{{2,}}(?:ه|ست|یه)|ندار[هن]|دار[هن]|نیست[ن]?|ن?می[{L}]{{2,}}(?:ه|ن))$")
_NOT_ECHOED = re.compile(rf"باورت|{MINE_ENDING}")
_VIEW_WORDS = re.compile(rf"(?<![{L}])(?:باید|نباید|همه|هیچ(?:کس| ?وقت)?|به ?نظرم|حتما|اصلا|قطعا|مهم|لازم|حق|بهتر(?:ه|ین)?|بدتر(?:ه|ین)?|[{L}]{{2,}}ترین)(?![{L}])")
_STORY = re.compile(rf"(?<![{L}])(?:گفت|گفتن|رفت|رفته|اومد|اومده|زد|کرد|کردن|شد|شده|داد|گرفت|بوده|رفتن|دیدن)(?![{L}])")


def _kind_of_remark(ctx, t):
    """What an unknown remark is, so that the bot does not nod at a claim it did not understand."""
    words = re.findall(rf"[{L}]+", t)
    if _LAUGH.search(ctx.raw):
        return "react_laugh"
    if len(words) > 22:
        return "react_long"
    if len(words) == 1 and ctx.raw_is_segment and len(words[0]) >= 4 and not re.search(r"م$|[!！]", t.strip()):
        return "fragment"
    return "react_view" if _VIEW_WORDS.search(ctx.plain) else "react_story" if _STORY.search(ctx.plain) else "react"


_UPSETS = ("grief", "trouble", "nuisance", "letdown", "dislike")
_NEGATED = re.compile(rf"(?<![{L}])(?:نیست[{L}]*|نبود[{L}]*|نشد[{L}]*|ندار[{L}]*|نداشت[{L}]*)(?![{L}])")


class Chitchat(BaseAlgorithm):
    number = 11
    name = "chitchat"
    intent = "chitchat"
    ceiling = 0.95
    description = "گپ معمولی و واکنش به جمله‌های خبری"
    priority = 3

    @staticmethod
    def _key(ctx):
        if not re.search(r"\w", ctx.plain):                       # فقط شکلک، یا فقط صدا زدنِ ربات
            return "laugh" if _LAUGH.search(ctx.raw) else "ack" if ctx.raw.strip() else "called"
        focus = ctx.extra["focus"]
        if focus.again == "یه جوک بگو" and _JOKE_VIEW.search(ctx.plain):
            return "joke_bad" if re.search(r"بی ?مزه|مسخره|بد|لوس|قدیمی|تکراری|نخندیدم|نبود", ctx.plain) else "laugh"
        key = next((k for k, rx in _BANTER if rx.search(ctx.plain)), "") if ctx.chat else ""
        if key:
            return key
        if ctx.kind == "statement" and dict(_RULES)["sorry"].match(plain(ctx.raw)) and not re.search(r"[؟?]", ctx.raw):
            return "sorry"
        if ctx.chat and ctx.plain in ("همین", "فقط همین", "همش همین") and "؟" in ctx.segment:
            return "not_that"
        key = next((k for k, rx in _RULES if rx.search(ctx.plain)), "ask_away" if ctx.kind == "filler" else "")
        if not key and not ctx.q.pattern:                         # فحش و شوخیِ زشت نه پرسشِ تحقیقی است نه تهدید
            seen = signals(ctx.segment)
            key = "insult" if "insult" in seen else "vulgar" if "profanity" in seen else ""
            if key or not ctx.chat or ctx.greeting_only:
                return key
            key, ctx.extra["slots"] = tone(ctx.segment, ctx.raw)
            if not key and not ctx.raw_is_segment and len(ctx.raw.split()) <= 14 and tone(ctx.raw)[0] in ("absurd", "gasp"):
                key = tone(ctx.raw)[0]                                   # the point of a joke is often in its other half
            return key if ctx.kind == "statement" or key in _FROM_TONE else ""
        return key

    def match(self, ctx):
        ctx.extra["said"] = own = self._own_view(ctx) if ctx.chat and not ctx.greeting_only and not ctx.extra.get("unresolved") else None
        if own:
            return 0.93
        ctx.extra["purpose"] = purpose(ctx.segment) if ctx.chat and not ctx.greeting_only and not ctx.q.pattern else ""
        if ctx.extra["purpose"] and extract_all(ctx.segment, ctx.raw):
            ctx.extra["purpose"] = ""                                # «دارم آشپزی یاد می‌گیرم»: something to remember, which algorithm 14 does
        if ctx.extra["purpose"]:
            return 0.96
        if _WHAT_NOW.search(ctx.plain) and (ctx.extra["focus"].mood in _CARE or "نظرت" in ctx.plain):
            return 0.95
        if ctx.greeting_only:
            return 0.0
        if ctx.extra.get("unresolved"):                          # «کیرم تو این شانس»: «این» چیزی نمی‌پرسد
            key = self._key(ctx)
            return 0.94 if ctx.kind == "statement" and key == "vulgar" or key in _FROM_TONE else 0.0
        key = self._key(ctx)
        if key:
            return 0.92 if key in dict(_BANTER) or key in _TONE_FIRST else 0.85
        # جمله‌ی خبری را در وب جستجو نمی‌کنیم؛ حرفِ آدم‌ها پرسش نیست
        said = ctx.kind == "statement" or not ASKS.search(ctx.segment) or ctx.kind == "question" and ctx.evidence.best == "statement" and "؟" not in ctx.segment
        return 0.3 if said and (not ctx.q.pattern or not ASKS.search(ctx.segment) and not web_need(ctx)) else 0.0      # «فقط دنبال پولشه» only looks like a question about money

    def accepts(self, ctx):
        if _ORIGIN.match(ctx.plain):                           # «نفت از کجا میاد» sounds like «اهل کجایی» to the model
            return False
        return True

    @staticmethod
    def _own_view(ctx):
        """(bank key or "", slots, text, because) for a question of taste or feeling, which nobody needs a search engine for."""
        t = ctx.plain
        m = _VIEW.match(t)
        group = m and _WORD.get(m.group("w"))
        if group:
            return "view_" + group, {"x": m.group("w")}, "", "چون به نظرم همینه؛ نظر منه، سند ندارم 😄"
        m = None if t.startswith("یا ") or asks_definition(ctx) else _OR.match(t)
        if m and "یا" in t and (ctx.raw_is_segment or "؟" in ctx.segment) and (m.group("c") or ctx.kind != "statement" or len(t.split()) <= 6):
            if m.group("c") or {m.group("a"), m.group("b")} == {"من", "تو"}:
                return "choose_us", {}, "", "چون تو فکر می‌کنی و من حساب می‌کنم."
            a, b = m.group("a"), m.group("b")
            if SENSITIVE.search(t):
                return "choose_no", {}, "", "چون انتخاب شخصیه."
            if any(a in r and b in r for r in _RIVALS):
                return "choose_rivals", {"x": a, "y": b}, "", "چون نصف گروه از دستم ناراحت می‌شن 😄"
            if _DOING.match(a.split()[-1]) or _DOING.match(b.split()[-1]):
                return None if situation(t) else ("choose_do", {"x": a, "y": b if b != "نه" else "نه"}, "", "چون معمولاً آدم از کارِ نکرده بیشتر پشیمون می‌شه.")
            if re.search(rf"[{L}]تر(?:ه|ن)?(?![{L}])", t.replace("بهتر", "")) or ctx.evidence.best in ("weather", "calc", "datetime"):
                return None                                      # «کدوم بزرگتره» has a true answer
            x, y = sorted((a, b)) if zlib.crc32(" ".join(sorted((a, b))).encode()) % 2 else sorted((a, b), reverse=True)     # the same choice every time
            return "choose", {"x": x, "y": y}, "", f"سلیقه‌ست دیگه؛ {x} بیشتر به دلم می‌شینه."
        n = notion(t) if _NOTION.search(t) and len(t.split()) <= 8 else None
        if n and len([w for w in t.split() if w not in _THIN]) <= 2 and not ctx.q.pattern:
            return "", {}, n["say"][ctx.chat.pick("notion:" + n["rx"], n["say"])], n["because"]
        s = situation(t) if ctx.kind != "statement" and re.search(r"(?<![آ-ی])(?:من|ما|باید|چرا همیشه|چرا همش)(?![آ-ی])|م(?: |$)", t) and re.search(r"چرا|چطور|چجوری|چیکار", t) else None
        if s:                                                    # «چرا همیشه من باید ظرف بشورم»: about their own life
            way = "why" if "چرا" in t else "fix"
            return "", {}, s[way][ctx.chat.pick(s["id"] + ":" + way, s[way])], s["why"][0]
        return None

    @staticmethod
    def _grounded(ctx):
        """(text, data) of a reaction to what was actually said; only when nothing is recognised a short «اوهوم» remains."""
        chat, t = ctx.chat, ctx.segment
        n, mine = len(t.split()), bool(MINE.search(ctx.plain)) or about_speaker(t)
        # a word like «کنکور» in a remark to or about others is no reason to wish them luck
        s = situation(t) if n <= 5 or n <= 25 and mine and not is_yours(ctx.plain) else None
        felt = "" if is_yours(ctx.plain) and "دلم" not in ctx.plain or _LAUGH.search(ctx.raw) else appraise(ctx.raw if n <= 24 and len(ctx.raw.split()) <= 24 else t)
        if felt == "grief" or felt == "trouble" and not s:
            return chat.say(felt), {"key": felt}
        mood = "bad" if felt in _UPSETS else "good" if felt in ("joy", "delight", "eager") else "" if felt else valence(t) if n <= 8 or mine else ""
        if mood == "bad" and not felt and _NEGATED.search(ctx.plain):
            mood = ""
        if s and not (felt in ("" if "مشکل" in ctx.plain else "letdown", "dislike", "joy", "delight", "eager", "relief") and mood not in s):      # the advice for a subject is no answer to a feeling
            options = s.get(mood) or s["react"]
            return options[chat.pick(s["id"] + ":" + (mood if mood in s else "react"), options)], {"topic": s["id"], "because": s["why"][0]}
        seen = "" if _LAUGH.search(ctx.raw) or is_yours(ctx.plain) else angle(ctx.raw if len(ctx.raw.split()) <= 24 else t, ctx.raw)
        if seen:
            return chat.say(seen), {"key": seen}
        if felt:
            return chat.say(felt), {"key": felt}
        m = mirror(t) if ctx.raw_is_segment and (n <= 5 or chat.pick("parrot", ("yes", "no")) == 0) else ""      # a long sentence said back every time is a parrot
        if mood == "good" and not MINE.search(ctx.plain) or mood and len(t.split()) > 14:
            mood = mood if mood == "bad" and len(t.split()) <= 14 else "nice" if len(t.split()) <= 14 else ""
        if m:
            return chat.say("mirror" + ("_" + mood if mood in ("bad", "good", "plan") else ""), m=m), {}
        kind = {"bad": "react_bad", "good": "react_happy", "nice": "react_good", "plan": "react_plan"}.get(mood) or _kind_of_remark(ctx, t)
        if kind in ("react", "react_view", "react_story") and ctx.raw_is_segment and _DESCRIBES.match(re.sub(r" ?به ?نظرم ?", "", ctx.plain)) and len(t.split()) <= 8 and not _NOT_ECHOED.search(ctx.plain) and not _OURS.search(ctx.plain) and not is_yours(ctx.plain) and not MINE.search(ctx.plain.replace("نظرم", "")):
            return chat.say("echo", m=re.sub(r"\s*به ?نظرم\s*$|^\s*به ?نظرم\s*", "", t).strip(" .!،")), {}               # «علی آدم مؤدبیه»: asked back with its own words
        return chat.say(x=t.strip(" .!؟،"), key=kind), {}

    def run(self, ctx):
        own = ctx.extra.get("said")
        if own:
            key, slots, text, because = own
            return Result(text or ctx.chat.say(key, **slots), 0.7, data={"key": key or "view", "because": because})
        meant = ctx.extra.get("purpose")
        if meant:
            mood = {"feared": "anxious", "scored_low": "sad", "opens_bad": "sad", "longs": "sad", "scored_high": "happy"}.get(meant)
            return Result(ctx.say(meant, "بفرمایید، گوش می‌دهم.", x=topic_of(ctx.segment)), 0.8, data={"key": meant, **({"focus": {"mood": mood}} if mood else {})})
        key = self._key(ctx) or (ctx.facet("chitchat") if ctx.evidence.best == "chitchat" and ctx.evidence.p >= CLAIM else "react")
        if key == "insult" and not self._key(ctx) and ctx.evidence.p < 0.7:
            key = "react"
        if key == "praise" and not self._key(ctx) and ctx.kind == "statement" and _DESCRIBES.match(ctx.plain) and not is_yours(ctx.plain):
            key = "react"                                        # «فیل‌ها حافظه‌ی خوبی دارن» praises the elephants
        if key == "opinion" and ctx.kind == "statement" and admires(ctx.segment):
            key = "react"
        mood = ctx.extra["focus"].mood
        if _WHAT_NOW.search(ctx.plain):
            key = "advice"
        if key == "react" and ctx.chat and situation(ctx.segment):
            pass                                                 # «گشنمه» gets its own answer whatever was felt before
        elif key in ("react", "unsure", "ack") and mood in _CARE and not (key == "react" and _DESCRIBES.match(ctx.plain) and not MINE.search(ctx.plain)):
            key = "react_care"                                   # وسطِ درد دل «جالبه، خب بعدش؟» نمی‌گوییم
        elif key == "react" and mood in ("happy", "birthday"):
            key = "react_happy"
        data = {"key": key, "optional": key in ("react", "fine", "called", "ask_away", "ack", "react_care", "react_happy")}
        if key == "cool" and not ctx.raw_is_segment and tone(ctx.raw)[0] in ("again", "bad_day"):
            data["optional"] = True                              # «چه عالی، سه ساعت تو صف بودم»: not meant
        if key == "joke":
            data["focus"] = {"again": "یه جوک بگو"}
        if ctx.chat and key == "react":
            text, more = self._grounded(ctx)
            return Result(text, 0.4, data={**data, **more})
        if ctx.chat and key == "opinion":
            s = situation(ctx.plain)
            if s:
                return Result(s["fix"][0], 0.6, data={**data, "topic": s["id"], "because": s["why"][0]})
            if re.search(r"(?:میشم|میتونم|میرسم|میبرم|میاد|میشه)$", ctx.plain):
                key = data["key"] = "encourage"
        if key in _FELT:
            data["focus"] = {"mood": _FELT[key]}
        name = ctx.chat.first_name() if ctx.chat else None
        return Result(ctx.say(key, _DEFAULT.get(key, "متوجهم."), name=name, **(ctx.extra.get("slots") or {})), 0.6 if key != "react" else 0.4, data=data)
