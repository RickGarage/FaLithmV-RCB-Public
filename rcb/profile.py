# -*- coding: utf-8 -*-
"""Extracts durable facts a person states about THEMSELVES. Nothing is inferred about anyone else.

A fact is (kind, value, confidence). Kinds that need to say *whose* or *which* carry it after a colon:
«اسم سگم رکس هست» -> ("pet:سگ", "رکس"), «رنگ مورد علاقه‌م آبیه» -> ("favorite:رنگ", "آبی").
"""
import re
from functools import lru_cache

from falithmv.fa_text import L, ZWNJ, normalize, plain

from . import things
from .selftalk import lasting
from .words import FAMILY, FRIENDS, JOBS, NAMES, PETS, TITLES

_MONTH = "فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|دی|بهمن|اسفند"
_V = rf"[{L}\w .\-+#]"
_ED = r"(?:ام|م| هستم)"
_RULES = [
    ("name", rf"^(?:من )?(?:اسمم|اسم من|نامم)(?: هم)? (?P<v>[{L}]{{2,15}}(?: [{L}]{{2,15}})?)$", 0.9),
    ("name", rf"^(?:منو|من رو) (?P<v>[{L}]{{2,15}}) صدا (?:کن|بزن)$|^(?P<v2>[{L}]{{2,15}}) صدام (?:کن|بزن)$|^(?:من )?صدام کن (?P<v3>[{L}]{{2,15}})$|"
             rf"^(?:از این به بعد|از حالا|دیگه) (?:بهم|به من) بگو (?P<v4>[{L}]{{2,15}})$|^(?:بهم|به من) بگو (?P<v5>{'|'.join(sorted(NAMES))}|{TITLES})$", 0.95),
    ("job", rf"^(?:من )?(?:یه |یک )?(?P<v>(?:{JOBS})ی?(?: [{L}]{{2,12}})?) ?{_ED}$|^شغل(?:م| من) (?P<v2>[{L} ]{{3,25}})$", 0.9),
    ("job", rf"^(?:من )?(?:کارم|شغلم) (?:دیگه |الان )?(?P<v>[{L}]{{3,15}}ی)(?:ه|ست| هست)$", 0.9),
    ("thing:لقب", rf"^(?:همه |بچهها |رفیقام |دوستام )?(?:بهم|به من) میگ(?:ن|ه) (?P<v>[{L}]{{2,15}})$|^(?:لقبم|لقب من) (?P<v2>[{L}]{{2,15}}?)(?:ه|ست| هست)?$", 0.85),
    ("workplace", rf"^(?:من )?(?:الان )?(?:تو|توی|در) (?:یه |یک )?(?P<v>(?!این |اون |پروژه|خونه$)[{L}]{{2,15}}(?: [{L}]{{2,12}}){{0,2}}?) (?:کار میکنم|شاغلم|استخدامم|مشغول به کارم)$", 0.85),
    ("city", rf"^(?:من |ما )?(?:تو|توی|در) (?P<v>[{L}]{{2,15}}(?: [{L}]{{2,10}})?) (?:زندگی میکن(?:م|یم)|میشین(?:م|یم)|ساکنم)$|"
             rf"^(?:من |ما )?(?:الان |دیگه )?(?:رفت|اومد|برگشت)(?:م|یم) (?:تو |به )?(?P<v4>[{L}]{{2,15}})(?: زندگی (?:کنم|میکنم|کنیم|میکنیم))?$|^(?:خونه|خونمون|خونهمون|خونه ی ?ما|خونهی ما)(?:م|مون)? (?:تو|توی|در|سمت|طرف)(?:ه|ای)? (?P<v5>[{L}]{{2,15}}?)(?:ه|ست| هست)$|"
             rf"^(?:من )?(?:الان )?(?P<v6>[{L}]{{2,15}}) (?:زندگی میکن|میشین)(?:م|یم)$|"
             rf"^(?:من )?(?:اهل|بچه) (?P<v2>[{L}]{{2,15}}?){_ED}$|^(?:من )?(?:از) (?P<v3>[{L}]{{2,15}}) (?:هستم|ام)$", 0.9),
    ("dislike", rf"^(?:من )?از (?P<v>{_V}{{2,40}}?) (?:خیلی )?(?:بدم میاد|متنفرم|خوشم نمیاد)$|^(?:من )?(?P<v2>{_V}{{2,40}}?) (?:رو )?(?:اصلا )?دوست ندارم$", 0.85),
    ("like", rf"^(?:من )?(?:عاشق) (?P<v>{_V}{{2,40}}?){_ED}$|^(?:من )?از (?P<v2>{_V}{{2,40}}?) (?:خیلی )?خوشم میاد$|"
             rf"^(?:من )?(?P<v3>{_V}{{2,40}}?) (?:رو )?(?:خیلی )?دوست دارم$|^(?:من )?به (?P<v4>{_V}{{2,40}}?) (?:خیلی )?علاقه دارم$", 0.85),
    ("birthday", rf"^(?:تولدم|تولد من|روز تولدم) (?P<v>\d{{1,2}} ?(?:ام )?(?:{_MONTH})?(?: ماه)?)(?:ه|ه ?ست| هست| بود)?$|^(?:من )?(?:متولد )?(?P<v2>\d{{1,2}} (?:{_MONTH})) (?:ام|هستم|به دنیا اومدم)$|"
                 rf"^(?:من )?متولد (?P<v3>\d{{1,2}} (?:{_MONTH}))م$", 0.9),
    ("age", r"^(?:من )?(?P<v>[1-9]\d) ?سال(?:مه|م هست|مه الان|ه ?ام|هم|ه هستم|ه م)$|^سن(?:م| من) (?P<v2>[1-9]\d)(?: ?سال)?(?:ه|ه ?ست| هست)?$", 0.9),
    ("game", rf"^(?:من )?(?:هم )?(?:معمولا |بیشتر |همیشه |خیلی |زیاد )*(?P<v>{_V}{{2,30}}?) (?:زیاد |خیلی )?بازی میکنم$", 0.8),
    ("skill", rf"^(?:من )?(?P<v>{_V}{{2,30}}?) (?:خیلی خوب |خوب |کامل )?بلدم$|^(?:من )?(?:تو|توی|در) (?P<v2>{_V}{{2,30}}?) (?:خیلی )?(?:ماهرم|مهارت دارم|حرفه ای ?ام|واردم)$", 0.75),
    ("hobby", rf"^(?:سرگرمی|تفریح)(?:م| من| اصلیم) (?P<v>{_V}{{2,40}}?)(?:ه|ست| هست)?$|^(?:من )?(?:تو |توی )?(?:وقت|اوقات) (?:آزاد|بیکاری|فراغت)م (?P<v2>{_V}{{3,50}}?)$", 0.85),
    ("goal", rf"^(?:هدفم|هدف من|آرزوم|آرزوی من)(?: اینه)?(?: که)? (?P<v>{_V}{{3,60}}?)(?: هست)?$|"
             rf"^(?:من )?(?:میخوام|میخواستم|قصد دارم|تصمیم دارم|تصمیم گرفتم|قراره)(?: که)? (?P<v2>{_V}{{2,50}}? ?(?:بشم|یاد بگیرم|بخرم|بسازم|قبول بشم|قبول شم|مهاجرت کنم|راه بندازم|شروع کنم|برم دانشگاه|سفر کنم|ادامه بدم))$", 0.8),
    ("habit", rf"^(?:من )?(?P<v>(?:هر (?:روز|شب|هفته|صبح|ماه|جمعه)|(?:شنبه|یکشنبه|دوشنبه|سهشنبه|چهارشنبه|پنجشنبه|جمعه|آخر هفته|شب|صبح) ?ها)(?: [{L}\w]+){{0,6}}م(?: (?!شده|بود)[{L}]+)?)$", 0.8),
    ("friend", rf"^(?P<v>[{L}]{{2,15}}) (?:بهترین |صمیمیترین |یکی از )?(?:دوستمه|رفیقمه|دوست منه|رفیق منه|دوستامه|رفیقامه)$|^(?:من )?با (?P<v2>[{L}]{{2,15}}) (?:خیلی )?(?:دوستم|رفیقم|دوست هستم)$", 0.85),
    ("collaborator", rf"^(?P<v>[{L}]{{2,15}}) (?:همکارمه|هم ?تیمیمه|همکار منه|شریکمه)$|^(?:من )?با (?P<v2>[{L}]{{2,15}}) (?:همکارم|همکاری میکنم|کار میکنم)$", 0.85),
    ("helper", rf"^(?P<v>[{L}]{{2,15}}) (?:همیشه |خیلی |معمولا |بیشتر )+(?:کمکم|بهم کمک|به من کمک) میکنه$", 0.8),
    ("trait", rf"^(?:من )?(?:کلا )?(?:آدم|یه آدم) (?P<v>(?:خیلی )?[{L}]{{3,14}}(?: و [{L}]{{3,14}})?ی) ?(?:ام|هستم|م)$|^(?:من )?(?:کلا )?(?:آدم|یه آدم) (?P<v2>[{L}]{{3,14}}ی)م$", 0.8),
    ("note", r"^(?:لطفا )?(?:یادت باشه|یادت بمونه|یادت نره|به خاطر بسپار|یادداشت کن)(?: که)? (?P<v>.{3,160})$|^(?P<v2>.{3,160}?)،? (?:رو |اینو )?(?:یادت باشه|یادت بمونه|یادت نره)$", 0.95),
    ("style", r"^(?:لطفا )?(?:از این به بعد )?(?P<v>کوتاه(?: ?تر)?|خلاصه(?: ?تر)?) (?:جواب بده|بگو|حرف بزن|بنویس)$", 0.95),
    ("humor", r"^(?:لطفا )?(?:از این به بعد )?(?:با من |باهام )?(?:(?P<v>جدی) (?:حرف بزن|جواب بده|باش)|(?P<v2>شوخی نکن))(?: لطفا| باهام| با من)?$|^(?:باهام|با من) (?P<v3>شوخی کن)$", 0.95),
    ("style", r"^(?:لطفا )?(?:از این به بعد )?(?P<v>مفصل(?: ?تر)?|با جزئیات|کامل ?تر) (?:جواب بده|بگو|حرف بزن|بنویس)$", 0.95),
]
_RULES = [(k, re.compile(p), c) for k, p, c in _RULES]
_NOT_VALUE = re.compile(r"^(?:البته(?: که)?|آره|بله|نه|راستش|حتما|معلومه(?: که)?|خب|منم|این|اون|اینو|تو|من|شما|خودت|همه|هیچی|چی|کی|کجا|چرا|هم|رو|یه|یک|واقعا|خیلی|اینجا|اونجا|همین|بودن|جدید)$")
_ASKS = re.compile(rf"(?<![{L}])(?:چی|چیه|چه|چند|کی|کیه|کجا|کجاست|چیست|چرا|کدوم|یادته|میدونی|چطور|بود)(?![{L}])")


_NO_JOB = re.compile(r"(?<![آ-ی])(?:سخت|خوب|بد|آسون|زیاد|کم$|عوض|مهم|راحت|خسته ?کننده|جالب|تموم|عالی|مزخرف|شروع)")
_NOT_NAME = re.compile(r"نیست|مهم|یادم|چی|خوب|بلد|عوض|قشنگ|سخت|طولانی|^بده?$|عجیب|جالب|باحال|مسخره|لو رفت")
_NOT_CITY = re.compile(r"^(?:خواهر|برادر|داداش|آبجی|عمو|عمه|خاله|دایی|دختر|پسر|همسایه|دوست|رفیق|مردم|خوب|بد|باهوش|تنبل|زرنگ|خونه|اتاق|اینجا|گروه|درس|مثبت|پررو|آروم|ساکت|کوچیک|بزرگ|پایین|بالا|اول|آخر|وسط)")


def _original(text: str, value: str) -> str:
    """The value as the person wrote it (``plain`` drops the half-spaces needed for display)."""
    rx = f"{ZWNJ}?"
    m = re.search(rx.join(re.escape(c) for c in value), normalize(text).lower())
    return re.sub(f"{ZWNJ}ا$", "", m.group()) if m else value     # «معلم ریاضی‌ام»: the alef belongs to «ام»


def _bare(v: str) -> str:
    """Removes the attached copula of a spoken name: «علیه» -> «علی», «رضاست» -> «رضا», «ساره» stays."""
    if v in NAMES:
        return v
    if v.endswith("ست") and v[:-2] + "ا" in NAMES:             # «سارست» = «سارا» + «ست»
        return v[:-2] + "ا"
    for suf in ("ست", "س", "ه", "م"):
        if v.endswith(suf) and (v[:-len(suf)] in NAMES or (suf in ("ه", "ست") and len(v) - len(suf) >= 3)):
            return v[:-len(suf)]
    return v


_LEAD = re.compile(r"^(?:(?:سلام|درود|بچه ?ها|رفقا|دوستان|راستی|خب|ببین|آقا|و|هم|منم|همه)[\s،,!]+)+(?=\S)")


# ------------------------------------------------------------------ things that have a name, an age or a favourite
_POSS = r"(?:هام|م| من)"
_AGED = re.compile(rf"^(?P<k>{PETS}){_POSS} (?:هم )?(?:الان )?(?P<v>(?:\d{{1,2}}|یک|یه|دو|سه|چهار|پنج|شش|هفت|هشت|نه|ده) (?:سال|ماه))(?:شه|ه|شه الان| داره)$")
_HAS = re.compile(rf"^(?:من |ما )?(?:یه |یک )?(?P<v>{PETS}) (?:دارم|خریدم|گرفتم|داریم)$")
_FAVORITE = re.compile(rf"^(?P<k>[{L}]{{2,12}}) (?:(?:مورد علاقه|محبوب)(?:ی من| ?ی ?م| ?ام|م| من)|مورد علاقم) (?:هم )?(?P<v>{_V}{{2,30}}?)(?: هست)?$")
_PREFER = re.compile(rf"^(?:من )?(?P<v>{_V}{{2,30}}?) (?:رو )?به (?P<o>{_V}{{2,30}}?) ترجیح میدم$")
VULGAR = re.compile(rf"(?<![{L}])(?:کیر|کون|کس|تخم|ممه|دول|شومبول)(?![{L}])")


def _adjective(v):
    return v[:-1] if len(v) > 3 and v.endswith("ه") and v not in things.ENDS_H else v


def _things(p, text):
    if _ASKS.search(re.sub(r" بود$", "", p)):
        return []
    found = things.stated(p)
    if found:
        return [(found[0], _original(text, found[1]), 0.9)]
    m = _AGED.match(p)
    if m:
        return [("pet_age:" + m.group("k"), m.group("v"), 0.9)]
    m = _HAS.match(p)
    if m:
        return [("has_pet", m.group("v"), 0.85)]
    m = _FAVORITE.match(p)
    if m:
        return [("favorite:" + re.sub("هی$", "ه", m.group("k")), _original(text, _adjective(m.group("v"))), 0.9)]
    m = _PREFER.match(p)
    return [("like", _original(text, m.group("v")), 0.8)] if m else []


_WRONG = re.compile(r"^(?:(?:نه|نخیر|ببخشید|اشتباه گفتم|اشتباه شد|منظورم|یعنی|درستش اینه|درستش|بابا|راستش|در واقع|الان دیگه|الان|دیگه)(?![آ-ی])[،,.!\s]*)+")
_NOT_BUT = re.compile(rf"^(?P<a>.{{2,30}}?) (?P<old>[{L}a-z]{{2,15}}) نیست[،,.\s]+(?:بلکه )?(?P<new>[{L}a-z]{{2,15}}(?: [{L}a-z]{{2,12}})?)$")


_HINT = re.compile(rf"(?<![{L}])اسم|سالمه|سالشه|زندگی میکن|(?<![{L}])(?:من|{PETS}|{FAMILY})(?![{L}])|[{L}]{{2,}}(?:م|مون)(?![{L}])")
_ALSO = re.compile(rf"(?<![{L}])((?:شغل|اسم|تولد|سن|رشته|خونه|{PETS}|{FAMILY}|{FRIENDS})م)م(?![{L}])")
_BOTH = re.compile(rf"^هم (?P<a>.{{2,20}}?) (?P<v>ن?می ?[{L}]+م|دوست دارم|بلدم) (?:و )?هم (?P<b>.{{2,20}})$")
_BOTH_FIRST = re.compile(r"^هم (?P<a>.{2,20}?) (?:و )?هم (?P<b>.{2,20}?) (?P<v>(?:رو )?(?:ن?می ?\S+م|دوست دارم|بلدم))$")
_CITY_END = re.compile(rf"^(?P<a>.{{4,}}?) (?:از|اهل|بچه ی?|ساکن) (?P<c>[{L}]{{2,12}})$")


def _run_on(part):
    """Facts written without any punctuation: «اسم بابام رضاست اسم مامانم زهراست», «من پویام ۲۲ سالمه از شیراز»."""
    p = plain(part)
    m = _BOTH.match(p) or _BOTH_FIRST.match(p)
    if m:
        return [f"{m.group(x)} {m.group('v')}" for x in "ab"]
    words = part.split()
    if len(words) > 3 and p.startswith("من ") and extract(part)[:1] and extract(part)[0][0] == "name":      # «من پویام ۲۲ سالمه»: the name ends early
        i = next(i for i in range(2, len(words) + 1) if extract(" ".join(words[:i])) == extract(part))
        if i < len(words):
            return [" ".join(words[:i])] + _run_on(" ".join(words[i + (words[i] == "و"):]))
    if extract(part) or not _HINT.search(p) or things.meant(part, part) or "؟" in part:
        return [part]
    if len(words) > 24:
        return [part]
    for i in range(len(words) - 1, 1, -1):                # the longest beginning that is a fact of its own
        left = " ".join(words[:i])
        found = extract(left)
        if found and (":" in found[0][0] or found[0][0] in ("name", "age", "city", "job", "status", "has")):
            rest = words[i:]
            if rest[0] in ("که", "یا", "نه", "نیست", "نبود", "بوده") or re.match(r"ن?(?:کرد|شد|می ?کن|می ?ش|زد|داد|گرفت|خورد)", plain(rest[0])):
                continue
            return [left] + _run_on(" ".join(rest[1:] if rest[0] == "و" and len(rest) > 1 else rest))
    for i in range(1, len(words) - 1):                     # something else first: «یادم رفت بگم اسم سگم رکسه»
        right = " ".join(words[i:])
        found = extract(right) if plain(words[i]) in ("اسم", "من", "اسمم") or things.known_noun(plain(words[i])[:-1]) else None
        if found and ":" in found[0][0] and not re.search(r"(?:که|و|از|با|به|یا)$", words[i - 1]):
            return [right]
    return [part]


def _clauses(text):
    """Clauses of a message; «و» separates two of them only when both sides state something."""
    for part in re.split(r"[\n.!؛،,]+|\s+(?:ولی|اما)\s+", text):
        part = _ALSO.sub(r"\1 هم", plain(part)) if _ALSO.search(plain(part)) else part
        joints = [m for m in re.finditer(r"\s+و\s+", part)]
        start = 0
        for m in joints:
            if extract(part[start:m.start()]) and extract(part[m.end():]):
                yield from _run_on(part[start:m.start()])
                start = m.end()
        yield from _run_on(part[start:].strip())


_TRAVEL = re.compile(r"^(?:من |ما )?(?:الان |دیگه )?(?:رفت|اومد|برگشت)")
_MOVED = re.compile(r"اسباب ?کشی|نقل ?مکان|جا ?به ?جا شد|(?:خونه|شهر)(?:م|مون|ه?مو|مونو|مون رو|م رو)? (?:رو )?عوض|مهاجرت کرد|زندگی کن|ساکن شد")
_LAUGHS = re.compile(r"[😂🤣😅😆😜🤪]|(?:خخ|هه){2,}")


def extract_all(text: str, message: str = "") -> list:
    """Facts of a whole message, clause by clause: «سلام بچه‌ها من علی‌ام، برنامه‌نویسم»."""
    return list(_extract_all(text, message))


@lru_cache(maxsize=64)                                    # every part of a message is looked at together with the whole of it
def _extract_all(text, message):
    if things.dropped(plain(text)) is not None:           # «دیگه لازم نیست اسم سگم یادت بمونه» tells no fact
        return []
    if "؟" not in plain(text):                            # «اسم سگم رکس نیست، مکسه» and «نه، اشتباه گفتم. اسم سگم مکس بود»
        m = _NOT_BUT.match(plain(text).strip(" .،,!"))
        if m:
            text = f"{m.group('a')} {m.group('new')}"
        else:
            rest = _WRONG.sub("", text)
            text = rest if rest and rest != text and extract(rest) else text
    moved = _MOVED.search(plain(text)) and re.search(rf"(?<![{L}])(?:رفت|اومد)(?:م|یم) (?:تو |به )?(?P<v>[{L}]{{3,15}})[ .!]*$", plain(text))
    if moved and not things.meant(text, message or text) and not _NOT_CITY.match(moved.group("v")):
        return [("city", _original(text, moved.group("v")), 0.9)]           # «خونه‌مو عوض کردم رفتم زنجان»
    whole = extract(text)
    if whole and (whole[0][0] == "city" and _TRAVEL.match(plain(text)) and not _MOVED.search(plain(message or text)) or whole[0][0] == "name" and whole[0][1] not in NAMES and _LAUGHS.search(message or text)):
        whole = []
    if whole and whole[0][0] == "note" and not re.search(r"[.!؛\n]", text):
        return whole
    out = []
    m = re.match(r"^(?:راستی )?(?:میدونی|میدونستی|میدونین)(?: که)? ([^؟]+)؟", plain(text))
    if m and extract(m.group(1)):                          # «می‌دونستی اسم سگم رکسه؟» tells it
        text = m.group(1)
    for clause in _clauses(text):
        found = extract(_WRONG.sub("", clause.strip())) or extract(clause)
        if not found and out:                              # «اسم سگم رکسه، گربم پیشی», «دو تا داداش دارم، علی و حسین», «۲۲ سالمه از شیراز»
            p, last = plain(clause).strip(), out[-1]
            more = things.told_next(p) if last[0].partition(":")[0] in ("pet", "relative", "thing", "friend") else None
            names = [w for w in re.split(r"\s+و\s+|\s+", p) if w]
            place = re.match(rf"^(?:از|اهل|بچه ی?|ساکن) ([{L}]{{2,12}})$", p)
            if more:
                found = [(more[0], _original(text, more[1]), 0.85)]
            elif last[0] == "has" and names and len(names) <= 4 and all(w in NAMES for w in names):
                kin = last[1].split()[-1]
                found = [(things.kind_of(kin), " و ".join(names), 0.9)]
            elif place and any(k in ("name", "age", "job") for k, _, _ in out):
                found = [("city", place.group(1), 0.85)]
        if found and found[0][0] == "city" and _TRAVEL.match(plain(clause)) and not _MOVED.search(plain(message or text)):
            continue                                      # «رفتم اصفهان» is a trip unless the message speaks of moving
        if found and found[0][0] == "name" and found[0][1] not in NAMES and _LAUGHS.search(message or text):
            continue                                      # «اسمم سوپرمنه 😂»
        if found and found[0][0] != "note" and found[0][0] != "thing:لقب" and things.meant(clause, message or text):
            continue
        out += [f for f in found if f not in out and not (f[0] in ONLY_ONE and f[0] in {k for k, _, _ in out})]
    if not out and whole and not things.meant(text, message or text):
        out = whole                                       # «عاشق قهوه و شکلاتم»: one clause about two things
    return out


def doubted(text: str, message: str = "") -> bool:
    """Would this be a fact if the person were sure? «فکر کنم اسمش رکس بود»"""
    return "؟" not in text and any(things.meant(c, message or text) == "unsure" and extract(things.without_doubt(c)) for c in re.split(r"[\n.!؛،,]+", text) if c.strip())


ONLY_ONE = {"name", "city", "job", "age", "birthday", "style", "humor", "workplace"}


def extract(text: str):
    """[(kind, value, confidence)] stated in one clause."""
    p = _LEAD.sub("", plain(text).strip(" .،,!"))
    if "؟" in p:
        return []
    p = re.sub(r"^(?:من )?(?:الان|فعلا|دیگه|الانم) (?=\S+ \S)", "", p)       # «الان تو قزوین زندگی می‌کنم»
    found = _things(p, text)
    if found:
        return found
    m = re.match(rf"^من ([{L}]{{2,14}})(?: هستم)?(?: |$)", p)
    if m:
        w = m.group(1)                                              # «سینام» is «سینا» + «م», not «سین» + «ام»
        name = next((n for n in (w, w[:-1], w[:-2]) if n in NAMES and w[len(n):] in ("", "م", "ام")), None)
        if name and (w != name or p == f"من {name}" or p.startswith(f"من {name} هستم")):
            return [("name", name, 0.9)]
    for kind, rx, conf in _RULES:
        m = rx.match(p)
        if not m:
            continue
        v = next(g for g in m.groupdict().values() if g).strip()
        if kind in ("like", "dislike", "game", "skill"):
            v = re.sub(r" هم$", "", v)
        if kind != "note" and (_NOT_VALUE.match(v) or _ASKS.search(v)):
            continue
        if (kind == "name" and _NOT_NAME.search(v)) or (kind == "city" and _NOT_CITY.match(v)) or (kind == "job" and (_NO_JOB.search(v) or re.search(r"(?:^|\s)\S{1,2}$", v))):          # «دمت گرم» is not «دمت گر» + «م»
            continue
        if kind in ("like", "dislike") and p.endswith(v + "ام") and re.search(rf"[{L}]ام$", normalize(text).strip(" .،,!")):
            v += "ا"                                                # «عاشق پیتزام»: written together, the alef belongs to the word
        if kind == "note":                                          # «یادت باشه اسم سگم رکسه» is the fact itself, so that it can be corrected
            inner = extract(re.sub(r"^که ", "", v))
            if inner and inner[0][0] != "note":
                return inner
        if kind == "name":
            v = _bare(re.sub(r" (?:هستش|هست)$", "", v))
        if kind == "game" and re.search(r"(?:^| )(?:با|باهاش|رو|هم|دارم|یه|دیگه)(?: |$)", v):
            continue
        if kind == "hobby" and m.groupdict().get("v"):
            v = _adjective(v)
        if kind == "humor":
            v = "شوخ" if v == "شوخی کن" else "جدی"
        if kind == "job" and v.endswith("هست"):
            v = v[:-2]
        if kind == "style":
            v = "کوتاه" if v.startswith(("کوتاه", "خلاصه")) else "مفصل"
        return [(kind, v if kind in ("style", "humor") else _original(text, v), conf)]
    return [] if _ASKS.search(p) else [(k, _original(text, v), c) for k, v, c in lasting(p)]
