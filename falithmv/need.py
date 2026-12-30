# -*- coding: utf-8 -*-
"""Is the web needed at all? The search engine is the last resort, never a way out of being unsure.

A sentence goes to the web only when somebody asks for a search, or when it asks for something that is true for
everybody, can be looked up outside, and does not hang on this conversation. «I did not understand it» is no reason.
"""
import re

from .fa_text import L, plain, tokens
from .segmenter import VERB_RX

_B, _E = rf"(?<![{L}])", rf"(?![{L}])"
# «سرچ کن ...», «تو گوگل بگرد»
EXPLICIT = re.compile(rf"{_B}(?:سرچ|جستجو|جست و ?جو|گوگل|search|google)(?: کن| بزن|ش کن| بکن)?{_E}|(?:تو|توی|از) (?:وب|اینترنت|نت|گوگل)(?: \S+){{0,3}} (?:ببین|بگرد|پیدا کن|نگاه کن|بخون|چک کن|دربیار)|"
                      rf"{_B}(?:ببین|بگرد|پیدا کن|نگاه کن|چک کن) (?:تو|توی|از) (?:وب|اینترنت|نت|گوگل){_E}")
_ASK_WEB = re.compile(r"^(?:خب |آره |اره |باشه |پس |لطفا |برو |میشه |حالا )*(?:(?:تو|توی) (?:وب|اینترنت|نت|گوگل) )?(?:(?:براش|برام|اینو|همینو|همین رو|این رو|دربارش|درباره ش|درباره اش) )?"
                      r"(?:سرچ|جستجو|گوگل|بگرد|search)(?: کن| بزن|ش کن| بکن| براش| برام| لطفا| ببین| دیگه)*$")
_STRIP = re.compile(rf"{_B}(?:لطفا |برو |میشه |برام |واسم )*(?:(?:تو|توی|از) (?:وب|اینترنت|نت|گوگل) ?)?(?:رو )?(?:سرچ کن|جستجو کن|گوگل کن|سرچ|جستجو|بگرد|گوگل بزن)(?: ببین| بگو| که| برام)*{_E}")

# who the sentence is about: the speaker, the bot, or something only this conversation knows
MINE = re.compile(rf"{_B}(?:من|منو|منم|ما|خودم|خودمون|برام|واسم|بهم|ازم|باهام|برای من|مال من){_E}|{_B}ن?(?:می|ب)[{L}]{{2,}}(?:م|یم){_E}|{_B}(?:کنم|کنیم|بشم|بشیم|شم|بدم|دارم|برم|بریم|شدم|کردم|زدم|رفتم|گفتم|بودم){_E}")
# «تو مصر با چی خرید میکنن»: «تو» is «in» when others do the verb. «خورشید», «سفید», «زیتون» carry no ending
YOURS = re.compile(rf"{_B}(?:تو(?! [{L}]+ (?:.* )?ن?می[{L}]+ن(?![{L}]))|تورو|بهت|ازت|خودت|باهات|هستی|بودی|داری|نداری|شدی|کردی|گفتی|نظرت|حالت|دلت|منظورت|شما|ن?می(?!آید|گوید|اید)[{L}]{{2,}}(?:ی|ید|ین)|(?!زیتون|نیوتون|پلوتون|فوتون|پروتون|کتون|ستون|مارتون)[{L}]{{2,}}تون|(?:هست|نیست|دار|ندار|کرد|گفت|رفت|بود|داد|خواست|زد|اومد|آماده ?ا)ید|باشید|باشین){_E}")
HERE = re.compile(rf"{_B}(?:(?:این|اون)(?! [{L}]+ که (?:می ?گن|می ?گید|معروف))|اینو|اونو|اینا|اونا|همین|همون|اینجا|اونجا|اینطوری|اینجوری|اینجور|اونجوری|بهش|ازش|باهاش|براش|واسش|حلش|درستش|بقیه|انگار|کسی هست|کسی میدونه|کی میدونه|از کجا معلوم){_E}")
ASKS = re.compile(rf"؟|\?|{_B}(?:چی|چیه|چیست|چه|کی|کیه|کیست|کجا|کجاست|کجاس|چرا|چطور|چطوری|چجوری|چگونه|چند|چنده|چندمه|چقدر|چقدره|کدوم|کدام|کدومه|آیا|بگو|توضیح بده|تعریف کن|معنی|درباره|راجع به|در مورد)")
OPINION = re.compile(rf"نظرت|{_B}(?:به ?نظرم|بنظرم|بنظرت|حیف|خفن|خوشگل|زشت|باحال|حق داره){_E}")
_HOWTO = re.compile(r"^(?:چطور|چطوری|چجوری|چگونه|چه ?جوری|از کجا|کجا) (?:میشه|می ?توان|میتونم|میتوانم|باید|می ?توانم)")

# «فتوسنتز چیه»: the form alone says what is wanted, so an unknown word is no reason to doubt it
_DEFINE = re.compile(rf"^(?P<x>[{L}]+(?: [{L}]+){{0,2}}) (?:چیه|چیست|یعنی چی|یعنی چه|چی هست)$")
_VAGUE = re.compile(rf"{_B}(?:اسم|شغل|کار|کارت|مشکل|برنامه|قضیه|داستان|ماجرا|موضوع|خبر|فاز|جریان|دلیل|هدف|بحث|حرف|نقشه|تکلیف|حال|حس|منظور|یه|یک|اینا|بعدی|ادامه|آخرش|فرق|نتیجه|جواب|سوال|الان|امروز|فردا|دیگه|که|هدیه|کادو|شام|ناهار){_E}")
# «دلفین ماهیه یا پستاندار»: which of two kinds something is. «این خوشمزه‌تره یا اون» is taste
_WHICH_KIND = re.compile(rf"^(?P<x>[{L}]+) (?P<k>[{L}]{{2,}})ه یا [{L}]+$")


def asks_definition(ctx) -> bool:
    t = ctx.plain
    if MINE.search(t) or YOURS.search(t) or OPINION.search(t) or HERE.search(t) or _VAGUE.search(t):
        return False
    m = _DEFINE.match(re.sub(rf"^این |{_E} که (?:می ?گن|می ?گید){_E}| (?:اصن|اصلا|دیگه|حالا)$", "", t))
    if m:                                                      # «گوشیم چیه»: something of theirs, unless the model knows better
        return not re.search(r"[متش]$", m.group("x")) or ctx.evidence.of("knowledge") >= 0.3
    m = _WHICH_KIND.match(t)
    return bool(m) and not re.search(r"تر$|^(?:خوب|بد|خوشمز|قشنگ|باحال)", m.group("k")) and ctx.evidence.of("knowledge") >= 0.35


def asks_search(text: str) -> bool:
    return bool(EXPLICIT.search(plain(text)))


def bare_search(text: str) -> bool:
    """«سرچ کن» alone: about the question before it."""
    return bool(_ASK_WEB.match(plain(text).strip(" ؟!.،,؛")))


def without_request(text: str) -> str:
    """The thing to look up, without «سرچ کن»."""
    p = plain(text)
    rest = re.sub(r"\s+", " ", _STRIP.sub(" ", p)).strip(" ؟!.،,؛")
    return rest if tokens(rest) else text


def web_need(ctx) -> str:
    """"asked" | "fact" | "" — why this sentence may be searched for."""
    t, q, ev = ctx.plain, ctx.q, ctx.evidence
    if not q.keywords or ctx.extra.get("unresolved") or ctx.kind in ("social", "thanks", "bye", "filler"):
        return ""
    if ctx.extra.get("search") or EXPLICIT.search(t):
        return "asked"
    knows = ev.of("knowledge")
    if q.pattern:                                             # «پایتخت ژاپن», «جمعیت ایران»: one checkable value
        return "" if MINE.search(t) or YOURS.search(t) or ev.best == "statement" and ev.p >= 0.8 else "fact"
    if asks_definition(ctx):
        return "fact"
    if OPINION.search(t) or YOURS.search(t) or HERE.search(t) or re.search(rf"{_B}یا{_E}", t) and knows < 0.85:
        return ""
    asks = bool(ASKS.search(ctx.segment) or ASKS.search(t))
    last = (tokens(t) or [""])[-1]
    if not asks and (knows < 0.8 and len(ctx.raw.split()) > 12 or (VERB_RX.search(last) or set(t.split()) & {"بود", "نبود", "میگن", "است", "نیست"}) and last not in ("شده", "شدهی")):
        return ""                                             # a clause with a verb and no question word tells something, whatever the model thinks
    if knows < 0.8 and len(ctx.raw.split()) > 40 and "؟" not in ctx.segment:
        return ""                                             # one clause of a long story
    if ctx.kind == "statement" or not asks:
        # «رود نیل», «قانون جاذبه‌ی نیوتن»: a bare name is a question, somebody's remark is not
        return "fact" if ev.best == "knowledge" and knows >= 0.6 and len(t.split()) <= 7 and not MINE.search(t) and not re.match(r"(?:نه|نخیر|آره|اره|بله|الکی|حیف|واقعا)[\s،,]", t) else ""
    if MINE.search(t):
        return "fact" if _HOWTO.match(t) and knows >= 0.8 else ""
    return "fact" if ev.best == "knowledge" and knows >= 0.5 else ""


def could_be_looked_up(ctx) -> bool:
    """A question left without an answer: is offering a search sensible, or is it simply something nobody can look up?"""
    return bool(ASKS.search(ctx.segment)) and not (YOURS.search(ctx.plain) or OPINION.search(ctx.plain) or HERE.search(ctx.plain)) and ctx.evidence.of("knowledge") >= 0.2
