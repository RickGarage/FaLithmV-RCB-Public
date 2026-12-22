# -*- coding: utf-8 -*-
"""تحلیل پرسش فارسی + الگوهای استخراج پاسخ کوتاه از جمله‌ها."""
import hashlib
import re
from dataclasses import dataclass, field
from typing import Optional, List

from .fa_text import L, ZWNJ, STOP, normalize, stem, terms, keywords, tokens, tokset

W = rf"[{L}{ZWNJ}]+"
A3 = rf"(?P<A>{W}(?:\s+{W}){{0,2}})"
A2 = rf"(?P<A>{W}(?:\s+{W})?)"
A1 = rf"(?<![{L}{ZWNJ}])(?P<A>{W})"
_STOP_FLAT = {s.replace(ZWNJ, "") for s in STOP}

ANS_STOP = {"است", "بود", "می‌باشد", "میباشد", "و", "را", "از", "در", "به", "که", "با", "نیز",
            "می", "شد", "شده", "هم", "دارد", "همچنین", "آن", "این", "است،", "برای", "تا",
            "کرد", "کرده", "کنند", "می‌شود", "میشود", "داد", "رفت", "آمد", "گرفت", "گردید",
            "هست", "نیست", "باشند", "می‌دهد", "شوند", "کند", "می‌کند", "شده‌است", "شده است",
            "بوده", "بودند", "هستند", "باشد", "می‌باشند", "کرده‌اند", "می‌رسد",
            "طی", "ضمن", "راجع", "برعکس", "بلکه", "یعنی", "حتی", "پس", "بنابراین",
            "مانند", "همچون", "نظیر", "جای", "درون", "بین", "مانندِ", "دارای"}
ANS_LEAD = {"شهر", "کشور", "استان", "رسماً", "رسما", "همان", "یک"}
# کلمه‌هایی که هرگز نباید «جواب» یک پرسش باشند (اسم‌های عام/نقش/فعل/سرعنوان)
ANS_BAD = {"آن", "این", "همه", "کشور", "شهر", "نام", "مرکز", "ایشان", "او", "آنها", "یک", "ها",
           "عنوان", "اسما", "فهرست", "لیست", "تغییر", "انتخاب", "اعلام", "استقرار", "ادامه",
           "تاریخچه", "تاریخ", "دلایل", "روند", "موضوع", "مقاله", "صفحه", "بخش", "بوده", "اکنون",
           "تاکنون", "کنونی", "فعلی", "قبلی", "بعدی", "مورد", "محل", "نقش", "جایگاه", "موقعیت",
           "منظور", "شکل", "نحوه", "چرا", "چگونه", "شامل", "باز", "ساخت", "شناخته", "شده",
           "اشتباه", "درست", "بخشی", "عبارت", "میانگین", "مجموع", "تفاوت", "حاصل",
           "انتقال", "رسمی", "غیررسمی", "بین‌المللی", "بین المللی", "تاریخی", "دارای", "درباره", "برگرفته", "نامیده", "شاملِ", "واقع", "مرتبط", "وابسته",
           "معاون", "مشاور", "مقام", "اول", "دوم", "سوم", "نخست", "پیشین", "منصب",
           "ای", "برگزیده", "برگزید", "منتخب", "محسوب", "شمرده", "محسوبِ"}
ANS_MAX_WORDS = 5
ANS_LEAD_ROLE = re.compile(r"^(?:به|با|تحت|در)\s+(?:عنوان|عنوانی|نام|سمت)\s+")
# ارقام با جداکننده‌ی عربی/فارسی: ۱٬۶۴۸٬۱۹۵ یا 1.648.195
D = r"[\d,٬.٫]"


def good_answer(a: str) -> bool:
    """آیا a می‌تواند پاسخ یک پرسش باشد؟ (برای بیرون ریختن سرعنوان/فعل/کلمه‌ی عام)"""
    a = (a or "").strip(" ،,.؛")
    if not a or len(a) > 90:
        return False
    words = a.split()
    if len(words) > ANS_MAX_WORDS:
        return False
    if ANS_LEAD_ROLE.match(a):
        return False
    if a in ANS_BAD:
        return False
    for w in words:
        w = w.strip("،,.؛")
        if not w:
            continue
        if w in ANS_BAD or w in ANS_STOP or w in STOP or w.replace(ZWNJ, "") in _STOP_FLAT:
            return False
        # فعل‌های ساده‌ی گذشته/حال که معمولاً آخرِ جمله‌اند
        if w in {"کرد", "کرده", "شد", "شده", "رود", "دهد", "گیرد", "شود", "کنند", "دارند"}:
            return False
    # صفتِ عالی («مرتفع‌ترین»، «بزرگ‌ترین») هیچ‌وقت جواب نیست
    if any(re.search(r"ترین$", w.strip("،,.؛")) for w in words):
        return False
    # عدد ترتیبی («دومین مقام»، «هفتمین رئیس‌جمهور») جوابِ هیچ پرسشی نیست
    if re.match(r"^(?:\d+[۰-۹]*مین|[ا-ی]{2,}مین|اول|دوم|سوم|نخست)$", words[0].strip("،,.؛")):
        return False
    # جواب باید دست‌کم یک «اسم» داشته باشد، نه فقط عدد/نشانه
    return any(re.search(rf"[{L}]", w) or re.search(r"\d", w) for w in words)


def trim_answer(a: str) -> str:
    words = a.split()
    while words and words[0] in ANS_LEAD:
        words.pop(0)
    out = []
    for w in words:
        if w in ANS_STOP:
            break
        out.append(w)
    ans = " ".join(out).strip(" ،,.")
    return "" if ans in ANS_BAD else ans


def subject_regex(subject: str) -> str:
    return r"\s+".join(re.escape(w) for w in subject.split())


# گزاره‌ای که بین «موضوع» و «جواب» افتاده باشد یعنی این دو به هم ربطی ندارند
_BETWEEN_BAD = re.compile(r"\bاست(?:\s|[،.؟!؛]|$)|می‌باشد|میباشد|\bبود\b|\bبوده\b|"
                          r"\bهست(?:\s|[،.؟!؛]|$)|می‌شود|میشود|\bشود\b|\bشد\b|\bشده\b|"
                          r"\bشناخته\b|\bدارد\b|\bمی‌دهد\b|[.؟!؛]")
# «به‌عنوان نهمین رئیس‌جمهور ...» — شماره‌ی ترتیبی پیش از مقام
ORD = r"[ا-ی]{2,}مین"
# حرفِ اضافهِ بلافاصله قبل از جواب یعنی جواب نیست: «در جهان است»
_PREP = re.compile(r"\s(?:در|از|به|با|برای|مثل|تا|که|پس\s+از|بر|توسط|طی|بین|ضمن|پشت|روی|زیر|کنار)\s+$")
_SUPER = re.compile(r"(?:ترین|[ا-ی]{2,}مین)\s*$")
# در مسیرِ عنوانِ صفحه، جواب باید بعد از خودِ موضوع یا یک سرِ شناخته‌شده بیاید
_PREV_OK = {"پایتخت", "واحد", "پول", "زبان", "رسمی", "آن", "این", "شهر", "کشور",
            "جمعیت", "مساحت", "گستره", "وسعت", "و", "،"}


def _prev_ok(sentence: str, m, subj_stems) -> bool:
    """کلمه‌ی بلافاصله قبلِ جواب در مسیرِ عنوان: خودِ موضوع یا یک سرِ مجاز باشد."""
    pre = sentence[:m.start("A")].rstrip(" ،,")
    if not pre:
        return True
    w = pre.split()[-1]
    return w in _PREV_OK or stem(w) in subj_stems


def _gap_ok(sentence: str, m, sr: str) -> bool:
    """آیا بین موضوع و جوابِ استخراج‌شده گزاره/جداکننده‌ای نیفتاده؟"""
    spos = re.search(sr, sentence)
    if not spos:
        return True                                    # جواب از روی عنوان صفحه آمده
    a0, a1 = m.start("A"), m.end("A")
    if a1 <= spos.start():
        gap = sentence[a1:spos.start()]
    elif spos.end() <= a0:
        gap = sentence[spos.end():a0]
    else:
        return True
    return not _BETWEEN_BAD.search(gap)


@dataclass
class QAPattern:
    name: str
    question: str                    # regex با گروه S
    subject_answers: List[str]       # regexهایی که خود موضوع در جمله هست
    title_answers: List[str]         # regexهایی که فقط وقتی عنوان صفحه موضوع است
    template: str                    # {S} و {A}
    _q: Optional[re.Pattern] = field(default=None, repr=False)

    def match_question(self, core_text: str):
        if self._q is None:
            self._q = re.compile(self.question)
        m = self._q.match(core_text)
        if not m:
            return None
        s = re.sub(r"^(کشور|شهر|استان)\s+", "", m.group("S").strip())
        return s or None

    def extract(self, subject: str, sentence: str, title: str = "", qkw=None):
        found = []
        # متن وب خام است: «کیلومتر مربّع»، ي/ك عربی و ارقام عربی باید یکدست شوند
        sentence = normalize(sentence)
        title = normalize(title)
        sr = subject_regex(normalize(subject))
        qset = {stem(k) for k in (qkw or [])}

        subj_stems = {stem(t) for t in tokens(subject)} if subject else set()

        def ok(m, check_gap=True):
            raw = [w.strip("،,.؛") for w in m.group("A").split()]
            if any(w in ANS_BAD for w in raw):
                return None            # کلمه‌ی بی‌ربط داخلِ دامنه نباید نصفِ آن جواب شود
            a = trim_answer(m.group("A"))
            if not a or not good_answer(a) or (check_gap and not _gap_ok(sentence, m, sr)):
                return None
            # عدد که پشتش «حدود/نزدیک» می‌آید اشکالی ندارد؛ اسم باید به موضوع بچسبد
            if not check_gap and not a[:1].isdigit() and not _prev_ok(sentence, m, subj_stems):
                return None            # «پایتخت ارامنه ایران است» جوابِ «پایتخت تهران» نیست
            # رقمی که دنباله‌ی یک عدد بزرگ‌تر است جواب نیست («۱٬۸۷۳٬۹۵۹» ← «۹۵۹»)
            j = m.start("A") - 1
            if j >= 0:
                pj = sentence[j]
                if pj.isdigit() or pj in "٬٫" or (pj in ",." and a[:1].isdigit()):
                    return None
            if _PREP.search(sentence[:m.start("A")]):
                return None            # «... در جهان است» جوابِ پایتختِ تهران نیست
            # «مرتفع‌ترین پایتخت جهان لاپاز است» — صفتِ عالی یعنی جوابِ پرسشِ ما نیست
            if _SUPER.search(sentence[max(0, m.start() - 20):m.start()]):
                return None
            # جوابی که با خودِ پرسش شروع می‌شود فقط تکرارِ موضوع است، نه پاسخ
            if qset and stem(a.split()[0]) in qset:
                return None
            return a

        for pat in self.subject_answers:
            m = re.search(pat.replace("{S}", sr), sentence)
            if m:
                a = ok(m)
                if a:
                    found.append(a)
        if not found and self.title_answers:
            if subj_stems and subj_stems <= tokset(title):
                for pat in self.title_answers:
                    m = re.search(pat, sentence)
                    if m:
                        a = ok(m, check_gap=False)   # رابطه از روی عنوانِ صفحه است
                        if a:
                            found.append(a)
        out = []
        for a in found:
            if self.name == "population" and "نفر" not in a:
                a += " نفر"
            if a not in out:                    # دو الگو یک جواب نگیرند
                out.append(a)
        return out

    def render(self, subject: str, answer: str) -> str:
        return self.template.format(S=subject, A=answer)


NUM = rf"(?P<A>\d{D}*\s*(?:میلیارد|میلیون|هزار)(?:\s+نفر)?|\d{{1,3}}(?:[,٬]\d{{3}})+(?:\s+نفر)?)"
AREA = rf"(?P<A>\d{D}*\s*(?:کیلومتر\s*مربع|کیلومترمربع|متر\s*مربع|هکتار|کیلومتر|متر))"
# شکلِ تعریفی: «X پایتخت Y است» — فقط با این، جواب به جایِ پرسش عوض نمی‌شود
COP = r"(?:\s+و)?\s+(?:است|می‌باشد|بود|بوده|هست)\b"
# «رئیس‌جمهور» با نیم‌فاصله یا فاصله
CJ = r"رئیس\s*‌?\s*جمهور"
# مترادف‌های پرسش‌ها: «مساحت/گستره/وسعت ایران»، «رئیس‌جمهور»
AREA_Q = r"^(?:مساحت|گسترهٔ?|وسعت)\s+(?P<S>.+)$"
SIZE = r"(?:مساحت|گسترهٔ|گستره|وسعت)"

PATTERNS = [
    QAPattern(
        "capital", r"^پایتخت\s+(?P<S>.+)$",
        [rf"پایتخت\s+(?:رسمی\s+|کنونی\s+|فعلی\s+)?(?:کشور\s+)?{{S}}\s*[،,]?\s*(?:شهر\s+)?{A3}",
         rf"{A1}\s*[،,]?\s*پایتخت(?:\s+و\s+[^.؟]{{0,25}}?)?[^.؟]{{0,40}}?{{S}}{COP}",
         # سرِ جمله: «پاریس (به فرانسوی: Paris) پایتخت و بزرگترین شهر فرانسه است»
         rf"^{A1}[^.؟]{{0,60}}?پایتخت(?:\s+و\s+[^.؟]{{0,30}}?)?[^.؟]{{0,40}}?{{S}}{COP}",
         # حداقل یک نویسه فاصله: «تهران پایتخت ایران است» جوابِ «پایتخت تهران» نیست
         rf"{{S}}[^.؟]{{1,60}}?پایتخت\s+(?:آن\s+|شهر\s+|کشور\s+)?{A1}\s+(?:است|می‌باشد)"],
        [rf"پایتخت[^.؟]{{0,30}}?{A1}\s+(?:است|می‌باشد)"],
        "پایتخت {S} {A} است."),
    QAPattern(
        "currency", r"^واحد\s+پول\s+(?P<S>.+)$",
        [rf"واحد\s+پول\s+(?:رسمی\s+)?(?:کشور\s+)?{{S}}\s*[،,]?\s*{A3}",
         rf"{A1}\s+واحد\s+پول[^.؟]{{0,40}}?{{S}}{COP}"],
        [rf"واحد\s+پول[^.؟]{{0,25}}?{A1}\s+(?:است|می‌باشد)"],
        "واحد پول {S} {A} است."),
    QAPattern(
        "language", r"^زبان\s+(?:رسمی\s+)?(?P<S>.+)$",
        [rf"زبان\s+رسمی\s+(?:کشور\s+)?{{S}}\s*[،,]?\s*{A3}",
         rf"{A1}\s+زبان\s+رسمی[^.؟]{{0,40}}?{{S}}{COP}"],
        [rf"زبان\s+رسمی[^.؟]{{0,25}}?{A1}\s+(?:است|می‌باشد)"],
        "زبان رسمی {S} {A} است."),
    QAPattern(
        "population", r"^جمعیت\s+(?P<S>.+)$",
        [rf"جمعیت[^.؟]{{0,50}}?{{S}}[^.؟]{{0,70}}?{NUM}",
         rf"{{S}}[^.؟]{{0,70}}?جمعیت[^.؟]{{0,50}}?{NUM}"],
        [rf"جمعیت[^.؟]{{0,30}}?{NUM}"],
        "جمعیت {S} حدود {A} است."),
    QAPattern(
        "area", AREA_Q,
        [rf"{SIZE}[^.؟]{{0,50}}?{{S}}[^.؟]{{0,70}}?{AREA}",
         rf"{{S}}[^.؟]{{0,70}}?{SIZE}[^.؟]{{0,50}}?{AREA}"],
        [rf"{SIZE}[^.؟]{{0,25}}?{AREA}"],
        "مساحت {S} حدود {A} است."),
    QAPattern(
        "president", rf"^{CJ}\s+(?P<S>.+)$",
        [rf"{CJ}\s+(?:کشور\s+)?{{S}}\s*[،,]?\s*{A3}",
         rf"{A1}\s*[،,]?\s*{CJ}[^.؟]{{0,40}}?{{S}}{COP}",
         # «مسعود پزشکیان به‌عنوان نهمین رئیس‌جمهور ایران ... فعالیت می‌کند»
         rf"{A2}\s*[،,]?\s*(?:به\s*‌?\s*عنوان\s+)?{ORD}\s+{CJ}[^.؟]{{0,40}}?{{S}}"],
        [],
        "رئیس جمهور {S} {A} است."),
]

_END_Q = re.compile(
    r"\s*(?:چیست|کیست|کجاست|کجا\s+بود|چقدر\s+بود|چند\s+بود|چه\s+هست|کجا است|چه\s+کسی\s+است|چه\s+چیزی\s+است|چه\s+شهری\s+است|"
    r"کدام\s+شهر\s+است|کدام\s+است|چه\s+بود|چه\s+است|کی\s+بود|کی\s+است|چند\s+نفر\s+است|"
    r"چند\s+نفر|چقدر\s+است|چند\s+است|چند\s+(?:کیلومتر|متر|هکتار)(?:\s*مربع)?(?:\s+است)?|"
    r"چقدر|چند|چه\s+نام\s+دارد|کدام\s+شهر|چه\s+(?:جور|نوع|جور\s+چیزی)\s*\S*(?:\s+است)?|یعنی\s+چه)\s*[؟!.]*\s*$")
_LEAD = re.compile(r"^(?:لطفا|ببخشید|راستی|خب|خوب|می‌شود|می‌توانی|می‌توانید|بگو|بگویید|بگذار|بگی|بگید|می‌دانی|می‌دانید|"
                   r"(?:می‌خواهم\s+)?بدانم|بپرسم|به من|یک سوال|یه سوال)[\s،]+")
# واژه‌هایی که فقط لحن‌اند و نباید در جستجو یا «موضوع» بمانند
_HEDGE = re.compile(rf"(?<![{L}{ZWNJ}])(?:اصلا|اصن|دقیقا|دقیقاً|حدودا|حدوداً|تقریبا|تقریباً|خلاصه|به زب[او]ن ساده|به طور خلاصه|مختصر|اسمش|راستی|داداش|رفیق)(?![{L}{ZWNJ}])\s*")
_TAIL = re.compile(r"\s+(?:لطفا|ممنون|مرسی|سپاس|تشکر)$")
_QWORDS = {"کجا", "کی", "چرا", "چگونه", "آیا", "چند", "چطور", "چقدر", "کدام", "کیست", "چیست", "چه", "کجاست"}


# --------------------------------------------------------- صورت‌های دیگرِ یک پرسش -> شکلِ استاندارد
_CTRY = rf"(?P<S>[{L}{ZWNJ}]+(?: (?!(?:با|به|از|چه|چقدر|چند|کدام|را)\s)[{L}{ZWNJ}]+)?)"
_IN = r"(?:(?:در|تو|توی|داخل)\s+)?(?:کشور\s+)?"
_PARAPHRASE = [(re.compile(p, re.I), r) for p, r in [
    (rf"^{_IN}{_CTRY}\s+پایتخت(?:ش|ش را)?\s+(?:کجاست|چیست|کدام|چه|کدوم).*$", "پایتخت {S}"),
    (rf"^(?:نام|اسم)\s+(?P<R>پایتخت|واحد پول|رئیس\s?جمهور)\s+{_CTRY}(?:\s+(?:را|چیست|چه).*)?$", "{R} {S}"),
    (rf"^capital(?:\s+of)?\s+{_CTRY}(?:\s+(?:چیست|کجاست).*)?$", "پایتخت {S}"),
    (rf"^(?:پول(?:\s+(?:رایج|رسمی|ملی))?|ارز(?:\s+رایج)?|واحد پولی)\s+(?:کشور\s+)?{_CTRY}\s+(?:چیست|چه).*$", "واحد پول {S}"),
    (rf"^{_IN}{_CTRY}\s+(?:با\s+|از\s+)?(?:چه|کدام)\s+(?:واحد\s+)?(?:پول|ارز)ی?.*$", "واحد پول {S}"),
    (rf"^{_IN}{_CTRY}\s+(?:چه\s+پولی|واحد پولش|پولش).*$", "واحد پول {S}"),
    (rf"^(?:مردم\s+)?{_IN}{_CTRY}\s+(?:به\s+)?(?:چه|کدام)\s+زبانی?.*$", "زبان رسمی {S}"),
    (rf"^(?:مردم|زبان مردم)\s+{_CTRY}\s+(?:به\s+)?(?:چه|چیست).*$", "زبان رسمی {S}"),
    (rf"^{_IN}{_CTRY}\s+(?:چند\s+(?:نفر|میلیون)|چقدر)\s+(?:نفر\s+)?(?:جمعیت|آدم|سکنه).*$", "جمعیت {S}"),
    (rf"^(?:چند\s+(?:نفر|میلیون(?:\s+نفر)?)|چقدر آدم)\s+(?:در|تو)\s+{_CTRY}\s+زندگی.*$", "جمعیت {S}"),
    (rf"^{_IN}{_CTRY}\s+(?:چقدر|چند\s+کیلومتر\s*(?:مربع)?)\s+(?:وسعت|مساحت|بزرگ).*$", "مساحت {S}"),
]]


def canonical(t: str) -> str:
    """«ایتالیا چند نفر جمعیت دارد» -> «جمعیت ایتالیا»؛ اگر الگویی نخورد همان متن."""
    for rx, repl in _PARAPHRASE:
        m = rx.match(t)
        if m and m.group("S").split()[0] not in STOP:
            return repl.format(**m.groupdict())
    return t


@dataclass
class Question:
    raw: str
    formal: str
    core: str
    kind: str = "other"
    subject: str = ""
    keywords: list = field(default_factory=list)
    terms: list = field(default_factory=list)
    pattern: Optional[QAPattern] = None
    is_question: bool = False

    def search_text(self) -> str:
        return " ".join(self.terms)


def analyze_question(formal: str) -> Question:
    t = formal.strip()
    has_q = "؟" in t
    t = t.strip(" ؟!.،,؛")
    for _ in range(4):
        t = _LEAD.sub("", t)
    t = _TAIL.sub("", t)
    bare = _HEDGE.sub("", t).strip()
    if len(bare.split()) >= 2:
        t = bare
    asked, t = t, canonical(t)
    has_q = has_q or asked != t
    m = _END_Q.search(t)
    core = t[:m.start()].strip() if m else t
    end = m.group(0).strip(" ؟!.") if m else ""

    kind = "other"
    if re.search(r"چرا|به چه دلیل", t):
        kind = "why"
    elif re.search(r"چگونه|چطور", t):
        kind = "how"
    elif t.startswith("آیا"):
        kind = "yesno"
    elif end.startswith(("چند", "چقدر")):
        kind = "howmany"
    elif "کیست" in end or "چه کسی" in end:
        kind = "who"
    elif end.startswith(("کی ", "کی")) or "چه زمانی" in t:
        kind = "when"
    elif "کجا" in end or "کجا" in t.split():
        kind = "where"
    elif end:
        kind = "what"

    pattern, subject = None, ""
    for p in PATTERNS:
        s = p.match_question(core)
        if s:
            pattern, subject = p, s
            break
    if not subject:
        subject = re.sub(r"^(?:درباره(?:\s+ی)?|در مورد)\s+", "", core)
        subject = re.sub(r"\s+(?:را\s+)?(?:توضیح بده|توضیح بدهید|بگو|بگویید)$", "", subject).strip()

    toks = tokens(t)
    is_q = has_q or bool(m) or pattern is not None or any(w in _QWORDS for w in toks)
    return Question(raw=formal, formal=t, core=core, kind=kind, subject=subject,
                    keywords=keywords(core or t), terms=terms(core or t),
                    pattern=pattern, is_question=is_q)


_VOLATILE = re.compile(r"قیمت|نرخ|آخرین|جدیدترین|تازه‌ترین|امروز|امشب|دیروز|دیشب|اکنون|الان|نتیجه|خبر|رئیس\s*‌?\s*جمهور")


def is_volatile(q: "Question") -> bool:
    """آیا جوابِ این پرسش زود کهنه می‌شود؟"""
    return bool(_VOLATILE.search(q.formal))


def question_key(q: "Question") -> str:
    """کلید کش: مستقل از ترتیب و لحن (رسمی/محاوره) کلمه‌ها."""
    base = " ".join(sorted(q.keywords)) + "|" + (q.pattern.name if q.pattern else "")
    return hashlib.sha1(base.encode("utf-8")).hexdigest()
