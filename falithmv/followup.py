# -*- coding: utf-8 -*-
"""Follow-up understanding: rewrites a dependent question into a self-contained one.

«جمعیتش چقدره؟» -> «جمعیت ژاپن چقدره؟»      «فرانسه چی؟» -> «پایتخت فرانسه»      «فردا چی؟» -> «هوای برلین فردا»
"""
import re
from dataclasses import asdict, dataclass
from typing import Optional

from .fa_text import L, ZWNJ, plain, tokens
from .segmenter import ATTR

RELATION_FA = {"capital": "پایتخت", "currency": "واحد پول", "language": "زبان رسمی", "population": "جمعیت",
               "area": "مساحت", "president": "رئیس جمهور"}
_TOPIC = rf"{ATTR}|هوا|آب و هوا|آبوهوا|هوای|دما|تاریخچه|قیمت|تاریخ"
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
_DEPENDENT = re.compile(rf"(?<![{L}])(?:این|اینو|اون|اونو|اینا|اونا|اون یکی|کدومش|کدومشون|همین|همون)(?![{L}])")
_WHAT_IS_IT = re.compile(r"^(?:این|اون|اینا|همین)(?: دیگه)? (?P<end>چیه|چیست|یعنی چی|کیه|کجاست|چی هست)$")
_BARE = re.compile(r"^(?:چرا|کجاست|کجاس|چیه|چی|کیه|کی|چطور|چطوری|چجوری|چنده|چقدره|یعنی چی|واقعا|کدوم|کدومه|کدومش بهتره|چیکار کنم)$")


@dataclass
class Focus:
    """What the conversation is currently about (one per chat + member)."""
    subject: str = ""
    relation: str = ""
    value: str = ""
    city: str = ""
    kind: str = ""          # knowledge | weather | ...
    source: str = ""        # domain of the page the answer came from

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


def resolve(text: str, focus: Focus) -> Resolution:
    q = plain(text).strip(" ؟!.،,؛")
    q = re.sub(r"^(?:راستی|خب|حالا|بعدش|یا) (?=\S+ )", "", q)
    mark = "؟" if "؟" in text else ""

    m = _SUFFIX.search(q)
    # «مشهد هواش چطوره»: the owner is named in the same sentence
    lead = [w for w in tokens(q[:m.start()]) if w not in _NOT_ENTITY and w not in _WHEN] if m else []
    if m and not lead:
        weather = m.group("t") in ("هوا", "هوای", "آب و هوا", "آبوهوا", "دما")
        owner = focus.place if weather else focus.subject or focus.city
        if owner:
            topic = "هوای" if weather else m.group("t")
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
        asks_state = bool(re.search(r"چه? ?طوره?$", q))
        if not (set(x.split()) & (_NOT_ENTITY | _WHEN)) and not _DEPENDENT.search(x) and not (asks_state and focus.kind != "weather"):
            if focus.kind == "weather" and focus.city:
                return Resolution(f"هوای {x} چطوره{mark}", True)
            if focus.relation in RELATION_FA:
                return Resolution(f"{RELATION_FA[focus.relation]} {x} چیه{mark}", True)
    m = _WHAT_IS_IT.match(q)
    if m and focus.subject:
        return Resolution(f"{focus.subject} {'چیه' if m.group('end') == 'یعنی چی' else m.group('end')}{mark}", True)
    if _BARE.match(q) or (_DEPENDENT.search(q) and len(q.split()) <= 5):
        return Resolution(text, unresolved=True)
    return Resolution(text)


def is_dependent(text: str) -> bool:
    """Does this segment only make sense together with an earlier one?"""
    return resolve(text, Focus()).unresolved or resolve(text, Focus("x", "capital", "y", "z", "knowledge")).changed
