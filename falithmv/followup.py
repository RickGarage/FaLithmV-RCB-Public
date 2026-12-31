# -*- coding: utf-8 -*-
"""Follow-up understanding: rewrites a dependent question into a self-contained one.

«جمعیتش چقدره؟» -> «جمعیت ژاپن چقدره؟»      «فرانسه چی؟» -> «پایتخت فرانسه»      «فردا چی؟» -> «هوای برلین فردا»
"""
import re
from dataclasses import asdict, dataclass
from typing import Optional

from .fa_text import L, ZWNJ, STOP, plain, tokens
from .intent import evidence
from .segmenter import ATTR

RELATION_FA = {"capital": "پایتخت", "currency": "واحد پول", "language": "زبان رسمی", "population": "جمعیت",
               "area": "مساحت", "president": "رئیس جمهور"}
_TOPIC = rf"{ATTR}|پول|زبون|هوا|آب و هوا|آبوهوا|هوای|دما|تاریخچه|قیمت|تاریخ"
_SUFFIX = re.compile(rf"(?<![{L}])(?P<t>{_TOPIC})(?:ی)?{ZWNJ}?(?:شون|اش|ش)(?![{L}])")
_THERE = re.compile(rf"(?<![{L}])(?:تو |توی |در )?(?:اونجا|آنجا|همونجا|همانجا|اون شهر|آن شهر|این شهر|اونجاها)(?![{L}])")
_THAT = re.compile(rf"(?<![{L}])(?:اون کشور|آن کشور|این کشور|همون کشور)(?![{L}])")
_ELLIPSIS = re.compile(rf"^(?:و |پس |حالا )?(?P<x>[{L}{ZWNJ}]+(?: [{L}{ZWNJ}]+){{0,2}}?) (?:چی|چطوره?|چه طوره?|چیه پس)$")
_AND_X = re.compile(rf"^(?:و|یا|پس) (?P<x>[{L}{ZWNJ}]+(?: [{L}{ZWNJ}]+)?)$")
_MORE = re.compile(r"^(?:بیشتر|کامل ?تر|یکم بیشتر|یه کم بیشتر) (?:بگو|توضیح بده|تعریف کن)$|^(?:بیشتر )?درباره ?(?:ش|اش) (?:بیشتر )?(?:بگو|توضیح بده)$|^(?:بیشتر|دیگه) (?:چی|چیا) (?:میدونی|بلدی)$")
_NOT_ENTITY = {"هوا", "حال", "حالت", "خودت", "تو", "من", "ما", "شما", "این", "اون", "آن", "کار", "بعد", "بعدش", "دیگه", "الان",
               "یعنی", "مثلا", "خب", "نظرت", "اسمت", "اینجا", "اینا", "اونا", "نه", "آره", "چرا", "چی", "یکی", "مدلی", "هوای",
               "کدوم", "کدومش", "کدومشون", "اون یکی", "این یکی", "چه خبر"}
_WHEN = {"فردا", "امروز", "الان"}
# «یکی دیگه»، «بازم بگو»، «اینو دیدم، یه چیز دیگه» -> the same request once more
_AGAIN = re.compile(r"^(?:(?:نه|خب|اوکی|باشه|مرسی|ممنون|حالا)[،, ]+)?(?:(?:این|اون|همین)?(?:و|و قبلا|ش|شو)? ?(?:قبلا )?(?:دیدم|خوندم|شنیدم|بازی کردم|دیدمش|خوندمش|شنیدمش|بلدم|تکراریه|خوب نبود|دوست نداشتم)[،,. ]+)?"
                    r"(?:(?:یه|یک)? ?(?:دونه|چیز|مورد|تا) (?:دیگه|جدید(?:تر)?|بهتر|متفاوت)|یکی دیگه|دوباره|بازم|باز هم|یه بار دیگه|جدید)"
                    r"(?: هم)?(?: (?:بگو|بده|پیشنهاد بده|پیشنهاد کن|معرفی کن|تعریف کن|لطفا|داری|بلدی|میخوام|سراغ داری))*$")
_HAD_IT = re.compile(r"^(?:اینو |اونو |این رو |اون رو |همشو |قبلا )*(?:دیدم|خوندم|شنیدم|بازی کردم|خوردم|گوش دادم|بلدم)(?:ش|شون)?(?: قبلا)?$|^(?:این |اون )?تکراری(?:ه| بود)$")
_ONE_THAT = re.compile(r"^(?:خب |حالا |نه )?(?:یه|یک) (?:چیز|دونه|مورد|کم) (?!دیگه|جدید|بگو|میخوام|هست|شده|بهت|ازت)(?P<x>\S+(?: \S+)?)$")
# «این بهتر بود» is an opinion about what was just said, not a question about an unknown «این»
_COMMENT = re.compile(r"^(?:این|اون)(?: یکی| دیگه)?(?: خیلی| واقعا| چقدر)? \S+ ?(?:بود|نبود|ه)$")
# an operation without a left side continues the last result: «ضربدر ۲ کن», «حالا نصفش کن»
_OPERATE = re.compile(r"^(?:حالا |بعد |خب |بعدش )?(?:(?:اینو|اونو|همینو|جوابو|حاصلو|این رو) )?(?P<op>ضربدر|ضرب در|تقسیم بر|به علاوه|بعلاوه|منهای|به توان|به اضافه ?ی?|[+\-*/×÷]) ?(?P<n>\d+(?:[.,]\d+)?)"
                      r"(?: (?:کن|بکن|کنی|چی|چند|چنده|چند میشه|میشه چند))*$")
_ADJUST = re.compile(r"^(?:حالا |بعد |خب |بعدش )?(?:(?P<a>\d+(?:[.,]\d+)?)(?: تا| تومن| عدد)? )?(?:ازش|از اون|بهش|به اون)(?: (?P<b>\d+(?:[.,]\d+)?)(?: تا| تومن| عدد)?)? ?(?P<op>کم|اضافه|زیاد|جمع)(?: ?کن| ?کنم| ?کنیم| ?بشه)?(?: چند(?:ه| میشه)?)?$")
_REFINE = re.compile(r"^(?:ولی |فقط |البته |اما )?(?P<x>\S+(?: \S+){0,2}) ?(?:نباشه|باشه)(?: لطفا| خوبه| بهتره)?$")
_DAY = re.compile(r"^(?:و |پس |حالا )?(?P<d>فردا|امروز|الان)(?: (?!چه خبر)\S+){1,2}$")
_SCALE = re.compile(r"^(?:حالا |بعد |خب )?(?P<op>نصف|دو برابر|سه برابر|جذر)(?:ش|شو|ش رو)? ?(?:رو )?(?:کن|بکن|بگیر|چنده|چند میشه|چی)*$")
_LEAD_PREP = re.compile(r"^(?:و |پس |حالا )?(?:برای|واسه|تو|توی|در) (?=\S+ (?:چی|چطوره?)$)")
_DEPENDENT = re.compile(rf"(?<![{L}])(?:این(?! (?:هفته|ماه|سال|روزا|روزها|شنبه|یکشنبه|دوشنبه|سه ?شنبه|چهارشنبه|پنج ?شنبه|جمعه|لحظه|ساعت|فصل|آخر هفته)(?![{L}]))|اینو|اون|اونو|اینا|اونا|اون یکی|کدومش|کدومشون|همین|همون)(?![{L}])")
_WHAT_IS_IT = re.compile(r"^(?:این|اون|اینا|همین)(?: دیگه)? (?P<end>چیه|چیست|یعنی چی|کیه|کجاست|چی هست)$")
_BARE = re.compile(r"^(?:چرا|کجاست|کجاس|چیه|چی|کیه|کی|چطور|چطوری|چجوری|چنده|چقدره|یعنی چی|کدوم|کدومه|کدومش بهتره|چیکار کنم)$")


# ---- «چرا اینطوری شد؟», «منظورت چیه؟», «خب بعدش چی؟»: sentences that carry a function and no topic of their own.
# What decides is that nothing but light words is left, not the exact phrase.
_LIGHT = {plain(w).replace(" ", "") for w in STOP} | set(
    "این اون اینو اونو اینا اونا همین همون اینطوری اینجوری اینجور اینطور اینگونه اونجوری اونطوری انقدر اینقدر اونقدر انقد شد شده میشه نمیشه نشد بشه نشه شم بشم بود بوده نبود هست نیست باشه نباشه "
    "کنم کنیم بکنم بکنیم کرد کردی کردم کنه کنن میکنه میکنم نمیکنه حل حلش درست درستش چیکارش کار کاری خب حالا پس بعد بعدش بعدا دیگه الان یعنی همش همیشه همه باز بازم من تو ما مگه آخه اخه باید نباید بهش بهم بهت به ازش "
    "بگم بگو بده بدم مشکل مشکلش مشکلو قضیه ماجرا موضوع رو را و هم که اگه اگر نظرت بنظرت راستی ولی اما آره اره نه خوب بهتر بهتره زودتر واقعا دقیقا اصلا چی چه چرا چطور چطوری چجوری چیکار چکار کجا "
    "کجاش کجای منظورت منظور حرفت حرف گفتی میگی گفتن میگن دلیلش دلیل واسه برای علتش علت چیه چیست چیکارکنم اول آخرش آخر رفیق داداش بابا فالیتم حق داره دارم دارن کیه کی مقصر مقصرم تقصیر تقصیره پیش میاد میاد جواب نداد اتفاقا میشه لطفا توضیح بدی بدین بگی بگین کمکم".split())
_ACTS = [(k, re.compile(p)) for k, p in (
    ("over", r"^(?:(?:این|اون|اینا|آخرش|بالاخره|آخر) )?چی ?شد(?: پس| آخرش| بالاخره| دیگه| حالا)*$|^(?:پس |آخرش )+چی شد$"),
    ("mean", r"منظور(?:ت|تون)?(?: از این| از اون)?(?: حرف(?:ت)?)? ?(?:چی|چیه|چی بود|چیست|رو بگو)|^(?:این |اون |همین )?یعنی چی|چی (?:میگی|گفتی|داری میگی)|حرفت (?:یعنی چی|چی بود)|^یعنی (?:چی|چه)$"),
    ("say", r"(?:چی|چه)(?: \S+)? بگم"),
    ("if", r"^اگه? .*(?:چی|چیکار کنم|چکار کنم)$|^اگر .*(?:چی|چیکار کنم)$"),
    ("right", r"حق (?:داره|دارم|داشت|داشتم|با کیه)|مقصر|تقصیر"),
    ("next", r"بعد(?:ش|شم|ا)?(?: دیگه)? (?:چی|چیکار|چکار|باید چی)|^(?:خب |و )?بعد(?:ش)?$|قدم بعدی|مرحله ?ی? بعد"),
    ("fix", r"چطور|چجوری|چه ?جوری|چیکار|چکار|چی ?کار|چه کار|راه ?حل|باید چی"),
    ("why", r"چرا|واسه چی|برای چی|دلیل(?:ش)? چی|علت(?:ش)? چی|چی باعث"))]
_IF_BODY = re.compile(r"^(?:اگه|اگر) ")


def bare_act(text: str) -> str:
    """over | mean | say | if | right | next | fix | why for a sentence without a topic of its own, "" otherwise."""
    q = plain(text).strip(" ؟!.،,؛")
    q = re.sub(r"^(?:(?:خب|راستی|حالا|پس|ولی|آخه|اخه|و) )+(?=\S)", "", q)
    if len(q.split()) > 11 or _AGAIN.match(q):
        return ""
    act = next((k for k, rx in _ACTS if rx.search(q)), "")
    if act == "fix" and not re.search(r"کن|حل|درست|باید|راه|بشه|بدم|بگم", q):
        return ""                                         # «چطوری؟» asks how somebody is
    if not act or act == "mean":                          # «منظورت از الگوریتم چیه» is still about what was said
        return act if len(q.split()) <= 6 else ""
    words = q.split()
    if act == "over":
        return act
    return act if all(w in _LIGHT for w in words) or act == "if" and _IF_BODY.match(q) and len(words) <= 6 else ""


@dataclass
class Focus:
    """What the conversation is currently about (one per chat + member)."""
    subject: str = ""
    relation: str = ""
    value: str = ""
    city: str = ""
    kind: str = ""          # knowledge | weather | ...
    source: str = ""        # domain of the page the answer came from
    again: str = ""         # a self-contained request that means «another one of these»
    when: str = ""          # the day a forecast was about
    mood: str = ""          # how the person said they feel, so that «نمی‌دونم» after bad news is not met with «جالبه»

    def as_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, d: Optional[dict]):
        return cls(**{k: str(v) for k, v in (d or {}).items() if k in cls.__dataclass_fields__})

    @property
    def place(self) -> str:
        return self.city or (self.value if self.relation == "capital" else "") or self.subject


@dataclass
class Resolution:
    text: str
    changed: bool = False
    unresolved: bool = False        # a pure reference without anything to refer to


def _swap(text: str, rx: re.Pattern, repl: str) -> str:
    return re.sub(r"\s+", " ", rx.sub(repl, text)).strip()


# questions about the thing itself that name nothing: «چند نفر جمعیت داره», «چجوری کار میکنه», «پایتخت آن کجاست»
_HAS_ATTR = re.compile(rf"^(?:چند نفر|چند تا|چقدر|چه قدر|چند|حدود چند نفر) (?P<t>جمعیت|مساحت|وسعت) (?:داره|دارد)$|^(?P<t2>جمعیت|مساحت|وسعت) (?:چند|چنده|چقدر|چقدره|چند نفره)$")
_ATTR_OF_IT = re.compile(rf"(?<![{L}])(?P<t>{ATTR}) (?:آن|اون|این) ?(?:کشور)?(?= |$)")
_HOW_IT = re.compile(r"^(?:چجوری|چطوری?|چگونه|چه ?جوری|چرا|کی|کجا|چی|چند سال|از چی|از کجا|با چی|توسط کی|به چه دردی|چه کاربردی|چه فایده ای|چه نقشی) (?:(?:دقیقا|اصلا|معمولا|بیشتر|مهم|به وجود) )*"
                     r"(?:کار می ?کن[هد]|عمل می ?کن[هد]|انجام می ?ش[هو]د?|اتفاق می ?افت[هد]|رخ می ?د(?:ه|هد)|درست می ?ش[هو]د?|درست شد|ساخته (?:شده?|می ?شه)|تولید می ?شه|کشف شد|اختراع شد|به وجود (?:اومد|آمد|میاد)|(?:اومد|میاد|آمد)|استفاده می ?ش[هو]د?|مهمه|می ?خوره|داره|دارد|پیدا می ?شه|تشکیل می ?شه|تموم شد|شروع شد|به دنیا اومد|مرد|عمر می ?کن[هد]|زندگی می ?کن[هد])$")
# «ارزش خرید داره», «چجوری بپزمش»: what it is about was said before, or nowhere
_OF_IT = re.compile(r"^(?:ارزش \S+ (?:کردن )?|ضرر |فایده |خطر |عوارض |کاربرد )(?:داره|دارد)$")
_DO_IT = re.compile(r"^(?P<q>(?:از |با |به )?(?:کجا|چی|چطوری?|چجوری|چگونه|چند|کی) (?:\S+ )?(?:می ?|ب)[آ-ی]{2,}(?:م|یم|ی))(?:ش|شون)$")
_ASKING = "چطور|چطوری|چجوری|چگونه|چرا|کی|چی|کجا|چند|چقدر|چه|کدوم|کدام|آیا|در چه|از چه|از چی|با چی|به چه"
_INTRODUCE = re.compile(rf"^(?:(?:لطفا|برام|واسم) )*(?P<x>[{L}{ZWNJ}]{{2,}}(?: [{L}{ZWNJ}]+){{0,3}}?) (?:رو|را) (?:(?:برام|بهم|واسم|یکم|یه کم|کوتاه|کامل|خلاصه|لطفا) )*(?:معرفی کن(?:ید|ین|ی)?|توضیح بده|توضیح بدید|شرح بده)$")
_SAY = re.compile(r"^(?:(?:لطفا|بهم|به من) )*(?:بگو|بگید|بگین|بگویید|بگی) (?=\S+ \S)")


def asks_about_it(text: str, focus: Focus) -> str:
    """The same question with the thing the talk is about named in it, or "" when it needs nothing."""
    if focus.kind not in ("knowledge", "weather") or not (focus.subject or focus.city):
        return ""
    q = _SAY.sub("", re.sub(r"^(?:(?:خب|راستی|حالا|و|هم|بعدش) )+(?=\S+ )", "", plain(text).strip(" ؟!.،,؛")))
    x, mark = re.split(rf"(?:^|\s)(?:{_ASKING})(?=\s|$)", plain(focus.subject))[0].strip() if focus.subject else focus.city, "؟" if "؟" in text else ""
    if not x:                                   # «چطور آسمون آبی می‌شه» has no name to carry on
        return ""
    m = _HAS_ATTR.match(q)
    if m:
        return f"{m.group('t') or m.group('t2')} {x} چقدره{mark}"
    if _ATTR_OF_IT.search(q):
        return _ATTR_OF_IT.sub(lambda m: f"{m.group('t')} {x}", q, count=1) + mark
    m = _DO_IT.match(q)
    if m and focus.kind == "knowledge":
        return f"{x} رو {m.group('q')}{mark}"
    return f"{x} {q}{mark}" if _HOW_IT.match(q) or _OF_IT.match(q) else ""


def introduces(text: str) -> str:
    """«ژاپن رو معرفی کن» asks what «ژاپن چیه» asks; «خودت رو معرفی کن» and «یه فیلم معرفی کن» do not."""
    q = plain(text).strip(" ؟!.،,؛")
    m = _INTRODUCE.match(q)
    x = m.group("x") if m else ""
    return "" if not x or set(x.split()) & _NOT_ENTITY or _DEPENDENT.search(x) or re.search(rf"^(?:یه|یک|چند|کد|کار|جواب|سوال|مشکل)(?![{L}])|(?:خود|دوست|گروه|ربات)|[{L}]{{2,}}(?:مون|تون|هام|هات|ات)$", x) or evidence(q).best == "recommend" else f"{x} چیست"


def resolve(text: str, focus: Focus) -> Resolution:
    about = asks_about_it(text, focus)
    if about:
        return Resolution(about, True)
    named = introduces(text)
    if named:
        return Resolution(named, True)
    q = re.sub(r"[^\w\s؟!)»%]+$", "", plain(text)).strip(" ؟!.،,؛")            # a closing emoji changes nothing
    q = re.sub(r"^(?:راستی|خب|حالا|بعدش|یا) (?=\S+ )", "", q)
    if _SUFFIX.search(q):
        q = _SAY.sub("", q)                         # «بگو پایتختش چیه»
    mark = "؟" if "؟" in text else ""
    if _AGAIN.match(q):
        return Resolution(focus.again, True) if focus.again else Resolution(text, unresolved=True)
    if focus.kind == "recommend" and focus.again:
        if _HAD_IT.match(q):
            return Resolution(focus.again, True)
        m = _ONE_THAT.match(q)
        if m:
            return Resolution(focus.again.replace(" معرفی کن", f" {m.group('x')} معرفی کن"), True)
        if _REFINE.match(q) and "؟" not in text:       # «ترسناک نباشه»: a wish about the last suggestion
            return Resolution(f"{focus.again.replace(' معرفی کن', '')} که {q} معرفی کن", True)
    if _COMMENT.match(q) and "؟" not in text:
        return Resolution(text)
    if focus.kind == "calc" and focus.value:
        m = _OPERATE.match(q)
        if m:
            return Resolution(f"{focus.value} {m.group('op')} {m.group('n')} چند میشه؟", True)
        m = _ADJUST.match(q)
        if m and (m.group("a") or m.group("b")):
            return Resolution(f"{focus.value} {'منهای' if m.group('op') == 'کم' else 'به علاوه'} {m.group('a') or m.group('b')} چند میشه؟", True)
        m = _SCALE.match(q)
        if m:
            return Resolution(f"{m.group('op')} {focus.value} چند میشه؟", True)
    if _LEAD_PREP.match(q):                       # «واسه فردا چی؟» is «فردا چی؟»
        q = _LEAD_PREP.sub("", q)

    m = _DAY.match(q)
    if m and focus.kind == "weather" and focus.city and evidence(q).of("datetime") < 0.5:  # «فردا بهتره؟» right after a forecast
        return Resolution(f"هوای {focus.city} {m.group('d')} چطوره{mark}", True)
    m = _SUFFIX.search(q)
    # «مشهد هواش چطوره»: the owner is named in the same sentence
    lead = [w for w in tokens(q[:m.start()]) if w not in _NOT_ENTITY and w not in _WHEN] if m else []
    if m and not lead:
        weather = m.group("t") in ("هوا", "هوای", "آب و هوا", "آبوهوا", "دما")
        owner = focus.place if weather else focus.subject or focus.city
        if owner:
            topic = "هوای" if weather else {"پول": "واحد پول", "زبان": "زبان رسمی", "زبون": "زبان رسمی"}.get(m.group("t"), m.group("t"))
            return Resolution(q[:m.start()] + f"{topic} {owner}" + q[m.end():] + mark, True)
        return Resolution(text, unresolved=True)
    if _THERE.search(q):
        if focus.place:
            place = focus.place
            q2 = _swap(q, _THERE, place)
            q2 = re.sub(rf"^(.*?){re.escape(place)} (?:هوا|هواش) (.*)$", rf"\1هوای {place} \2", q2)
            return Resolution(q2 + mark, True)
        return Resolution(text, unresolved=True)
    if _THAT.search(q):
        if focus.subject:
            return Resolution(_swap(q, _THAT, focus.subject) + mark, True)
        return Resolution(text, unresolved=True)
    if _MORE.match(q):
        topic = focus.subject or focus.city
        return Resolution(f"درباره {topic} توضیح بده", True) if topic else Resolution(text, unresolved=True)

    m = _ELLIPSIS.match(q) or (_AND_X.match(q) if mark or q.startswith("و ") else None)
    if m:
        x = m.group("x").strip()
        if x in _WHEN and focus.kind == "weather" and focus.city:
            return Resolution(f"هوای {focus.city} {x} چطوره{mark}", True)
        asks_state = bool(re.search(r"چه? ?طوره$", q))
        if not (set(x.split()) & (_NOT_ENTITY | _WHEN)) and not _DEPENDENT.search(x) and not (asks_state and focus.kind != "weather"):
            if focus.kind == "weather" and focus.city:
                return Resolution(f"هوای {x} چطوره{mark}", True)
            if focus.relation in RELATION_FA:
                return Resolution(f"{RELATION_FA[focus.relation]} {x} چیه{mark}", True)
    m = _WHAT_IS_IT.match(q)
    if m and focus.subject:
        return Resolution(f"{focus.subject} {'چیه' if m.group('end') == 'یعنی چی' else m.group('end')}{mark}", True)
    if _BARE.match(q) or _OF_IT.match(q) or _DO_IT.match(q) or (_DEPENDENT.search(q) and len(q.split()) <= 5):
        return Resolution(text, unresolved=True)
    return Resolution(text)


def asks_again(text: str) -> bool:
    return bool(_AGAIN.match(plain(text).strip(" ؟!.،,؛")))


def is_dependent(text: str) -> bool:
    """Does this segment only make sense together with an earlier one?"""
    if introduces(text):
        return False
    return bool(bare_act(text)) or (resolve(text, Focus()).unresolved or resolve(text, Focus("x", "capital", "y", "z", "knowledge", again="x")).changed
            or resolve(text, Focus(kind="calc", value="1")).changed or resolve(text, Focus(kind="weather", city="x")).changed)
