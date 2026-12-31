# -*- coding: utf-8 -*-
"""Finds again what somebody wrote earlier: «با کی قرار بود برم کوه؟», «دیروز درباره چی حرف زدیم؟», «اسم اون چیزی که گفتم چی بود؟».

``facts.py`` keeps what a person *is or has*. Most of a conversation is neither, and nobody asks for it in a fixed wording. So
nothing is interpreted here when it is said. A question about one's own past is taken apart (which words, which days, what kind
of answer), the person's own messages of this chat are ranked by how much of the question they cover, and the best one is quoted.

    asked(question)            -> Query, or None when the question is not about what the speaker said or did
    find(query, messages, now) -> the messages that answer it, best first; [] when nothing does

A quotation cannot invent anything. Too little agreement gives [], and the caller says that it was never told.
"""
import re
from functools import lru_cache
from dataclasses import dataclass, field

from falithmv.fa_text import STOP, L, plain, tokens
from falithmv.segmenter import classify

from .selftalk import _WHEN
from .words import FAMILY, NAMES

_B, _E = rf"(?<![{L}])", rf"(?![{L}])"
WHEN_RX = re.compile(_WHEN)
_TEHRAN, DAY = 12600, 86400
# the speaker says that something was said: «گفتم», «بهت خبر دادم», «حرف زدیم», «حرفامون»
_SAID = re.compile(rf"{_B}(?:(?:می ?)?گفتم|گفته ?(?:بودم|م|ام)|(?:تعریف|اشاره) (?:می ?)?کرد(?:م|ه بودم)|(?:خبر[{L}]*|توضیح) (?:بهت |به تو )?داد(?:م|ه بودم)|نوشتم|نوشته بودم){_E}")
_TALKED = re.compile(rf"{_B}(?:حرف|صحبت|بحث|گپ)[{L}]*{_E}.*{_B}(?:می ?)?(?:زدیم|زده بودیم|کردیم|کرده بودیم){_E}|{_B}(?:می ?گفتیم|گفتیم|گفته بودیم){_E}|"
                     rf"{_B}(?:حرف|صحبت|بحث|پیام) ?(?:ها|ا)?(?:م|مون|امون|هام|امو|هامو|هامون){_E}|{_B}(?:حرف|پیام)(?: ?ها)?(?:ای|ی|های)? (?:امروز|دیروز|دیشب|قبلی|قبل|آخر)[{L}]*(?:م|مو|مون){_E}")
_REMEMBER = re.compile(rf"{_B}(?:یادته|یادت (?:هست|میاد|مونده)|یادت نرفته){_E}")
_WH = {"who": r"کی|کیو|کیا|کیه", "where": r"کجا|کجاست|کجاس|کجام", "number": r"چند|چندتا|چنده|چندم|چندمه|چقدر|چقدره", "what": r"چی|چیه|چیا|چیو|چیزی|چه|چش|چشه|کدوم|کدومه|چیکار|چیکاره|چیکارا"}
_WH = {k: re.compile(rf"{_B}(?:{v}){_E}") for k, v in _WH.items()}
_OPEN_WAY = re.compile(rf"{_B}(?:چرا|چطور|چطوری|چجوری|چگونه|مگه|اگه|نظرت|به نظرت){_E}")
# «رفته بودم», «خریدم», «دعوام شد», «قطارم ... بود»: something of the speaker's, over or already told
_MINE = re.compile(rf"{_B}(?:من|منو|برام|واسم|بهم|ازم|خودم|ما|خونمون){_E}|[{L}]{{2,}}(?:م|مو|مون|مونو){_E}")
_OVER = re.compile(rf"{_B}(?:بود|بودم|بودن|بودیم|نبود|شد|شده|شدم|داشتم|داشتیم)(?:{_E})|[{L}]+(?:ست|فت|خت|شت|ید|اد|رد|ند|ود)(?:م|ه|یم|ن|ه بودم|ه بودن)?{_E}")
_IS_NOW = re.compile(rf"{_B}(?:الان|هنوز|حالا){_E}.*(?:کجاست|چیه|کیه|چنده|چیکارم|کجام)|{_B}[{L}]+م(?:ون)? (?:کجاست|کیه|چیه|چنده|چیکارهست|کدومه|(?:چه (?:روز|ساعت|شب|ماه|تاریخ)|چند ?شنبه)[{L}]*(?: است| هست)?)$")
_HIS = re.compile(rf"^(?:راستی )?[{L}]{{3,}}ش (?:چی|کی|کجا|چند|کدوم) بود$|^چش (?:شده ?)?بود$")
_YOU_DID = re.compile(rf"{_B}(?:گفتی|گفته بودی|کردی|رفتی|بودی|داشتی|هستی|جوابت|تو چی){_E}")
_ELSE_SAID = re.compile(rf"{_B}(?:بهم|به من) .*(?:گفت|گفته|گفتن){_E}")
_VAGUE = re.compile(rf"{_B}(?:چیز|موضوع|قضیه|ماجرا|داستان|جریان|حرف|صحبت|بحث|فکر|مطلب|مسئله|مساله)[{L}]*{_E}")
_CALLED = re.compile(rf"{_B}(?:به اسم|به نام|اسمش|اسمشو|بهش می ?گن){_E}|«")
_FIRST = re.compile(rf"{_B}(?:اولین|اول){_E}")
_LAST = re.compile(rf"{_B}(?:آخرین|آخری|همین الان|الان|چند (?:دقیقه|لحظه|ثانیه) (?:پیش|قبل)|یه کم پیش|چند ثانیه پیش){_E}")
_BEFORE = re.compile(rf"{_B}(?:قبلی|قبلیم|قبلا|سابق|قدیم|قدیمی|اولش){_E}")
_PRESENT = re.compile(rf"{_B}(?:الان|حالا|دیگه|جدید|جدیدم|تازه){_E}")
# days back: (word, from, to)
_SPANS = [(re.compile(rf"{_B}(?:{w}){_E}"), a, b) for w, a, b in (
    ("پریروز|پریشب", 2, 2), ("دیروز|دیشب|دیروزم|دیشبم", 1, 1), ("امروز|امروزم|امروزمو|امشب|از صبح|از ظهر", 0, 0), ("چند روز (?:پیش|قبل)|این چند روز", 7, 1), ("هفته ?ی? ?(?:پیش|قبل|گذشته)", 14, 4),
    ("این هفته", 7, 0), ("چند (?:وقت|هفته) (?:پیش|قبل)|ماه (?:پیش|قبل|گذشته)|مدتی پیش", 60, 3))]
_EVENT_DAY = {"پریروز": 2, "پریشب": 2, "دیروز": 1, "دیشب": 1, "امروز": 0, "امشب": 0, "الان": 0, "فردا": -1, "فرداشب": -1, "پسفردا": -2}
# words that carry little: what is asked for, how it is asked, helping verbs
_THIN = {plain(w) for w in STOP} | set("""چی چیا چیه چیو چه کی کیه کیو کیا کجا کجاست کدوم کدومه چند چندتا چندم چنده چقدر چش چشه یادته یادت هست میاد گفتم گفته بودم بود بودم بودن بودیم میگفتم گفتیم بهت
    راستی قبلا اون این همون که رو را از به با تو توی در برای واسه من منو ما خودم اسم اسمش اسمشو چیزی چیز چیزا قرار باید میشه شد الان حالا هنوز دیگه خلاصه بگو ببینم پیش قبل خبر خبری دادم داده روی روو سر
    دیروز دیشب پریروز پریشب امروز امشب صبح اولین آخرین دقیقه لحظه روز هفته وقت مدت حرف حرفام حرفامو موضوع موضوعی قضیه ماجرا فکر فکری فکرم داستان جریان چیکار چیکاره اینجا یه یک هم فالیتم جان آخر درباره راجع مورد راجب""".split()) - set("ظهر عصر شب صبح".split())
_LIGHT = {"شده", "شدم", "زده", "زدم", "زدیم", "بوده", "کرده", "رفت", "کرد", "گرفت", "خرید", "داشت", "شد", "زد", "داد", "خواست", "اومد", "گذاشت", "دید", "خورد", "برد", "آورد", "بود", "موند", "تونست", "الان"}
# the present stem next to the past one: «میرم» and «رفتم» are the same verb
_VERBS = {f"{pre}{now}{end}": past for now, past in (("ر", "رفت"), ("خوا", "خواست"), ("خر", "خرید"), ("ساز", "ساخت"), ("کن", "کرد"), ("گیر", "گرفت"), ("د", "داد"), ("رس", "رسید"), ("خور", "خورد"), ("خون", "خوند"),
          ("بین", "دید"), ("ذار", "گذاشت"), ("بر", "برد"), ("یا", "اومد"), ("ا", "اومد"), ("ش", "شد"), ("زن", "زد"), ("مون", "موند"), ("فروش", "فروخت"), ("نویس", "نوشت"), ("پز", "پخت"), ("دار", "داشت"), ("کش", "کشید"), ("فرست", "فرستاد"))
          for pre in ("می", "نمی", "ب", "ن") for end in ("م", "ه", "یم", "ن", "د", "ی")}
_SAME = [{"خرید", "گرفت"}, {"کرایه", "اجاره"}, {"ماشین", "خودرو"}, {"خونه", "منزل"}, {"زنگ", "تماس"}, {"مشکل", "خراب"}, {"پول", "قیمت"}]
_ENDINGS = sorted("هامون هاتون هاشون هامو هام هات هاش های هایی ها امون مون تون شون مو شو اش ام ای یم ند و م ش ی ه ن ان ه بودم اا".split(), key=len, reverse=True)


@dataclass
class Query:
    words: list = field(default_factory=list)          # [(forms of a word, weight)]
    wants: str = ""                                    # who, where, number, what or "" (yes or no)
    said: bool = False                                 # the question itself says that it was told
    talk: bool = False                                 # by both: «حرف زدیم»
    vague: bool = False                                # «اون چیزی که گفتم»: no word to look for
    span: tuple = None                                 # (days back from, days back to)
    word: str = ""                                     # how that time was called
    order: str = ""                                    # first, last
    named: bool = False                                # asks for a name
    strict: bool = False                               # may just as well be about the world: everything has to agree
    now: bool = False                                  # asks how it is at present


@lru_cache(maxsize=8192)                               # single words, never whole messages
def forms(word):
    """The word without its endings, in every reading that is possible: «دعوام» -> {دعوام, دعوا}."""
    word = plain(word).replace(" ", "")
    out, todo = {word}, [word]
    for least in (3, 4):
        todo = [w[:-len(e)] for w in todo for e in _ENDINGS if w.endswith(e) and len(w) - len(e) >= least]
        out.update(todo)
    out.update(_VERBS[w] for w in list(out) if w in _VERBS)
    m = re.match(r"^ن?می(.{3,})$", word)
    if m:
        out |= {m.group(1)} | {m.group(1)[:-len(e)] for e in _ENDINGS if m.group(1).endswith(e) and len(m.group(1)) - len(e) >= 2}
    for group in _SAME:
        if out & group:
            out |= group
    return frozenset(out)


def _content(text):
    out = []
    for w in tokens(plain(text)):
        f = forms(w)
        if len(w) > 1 and not f & _THIN and not re.fullmatch(r"\d+", w):
            verb = {w, _VERBS.get(w), re.sub(r"(?:ه ?بود)?(?:م|ه|یم|ن|ند|ی)$", "", w)}
            out.append((f, .3 if verb & _LIGHT else 1.0))
    return out


def asked(question, kind="question"):
    """Query for a question about the speaker's own words or past; None for any other sentence."""
    p = re.sub(r"[؟?!.،]+", " ", plain(question)).strip()
    if not p or len(p.split()) > 16 or _OPEN_WAY.search(p):
        return None
    said = bool(_SAID.search(p) or _TALKED.search(p))
    wants = next((k for k, rx in _WH.items() if rx.search(p)), "")
    asks = bool(wants) or "؟" in question or "?" in question or bool(_REMEMBER.search(p)) or bool(re.search(rf"{_B}(?:خلاصه|بگو|تکرار){_E}", p))
    if not asks or _YOU_DID.search(p) and not said:
        return None
    strict = False
    if not said and not (wants and (_MINE.search(p) and (_OVER.search(p) or _IS_NOW.search(p)) or _HIS.search(p))) and not (_REMEMBER.search(p) and _MINE.search(p)):
        if not wants or not _OVER.search(p):
            return None
        strict = True                                   # «مهمونی خونه کی بود؟»
    if _ELSE_SAID.search(p) and not said:
        return None
    if said and wants == "" and kind == "statement" and not _REMEMBER.search(p) and "؟" not in question and not re.search(rf"{_B}(?:خلاصه|تکرار|لیست){_E}", p):
        return None                                     # «گفتم که نمیام» repeats, it does not ask
    q = Query([], wants, said, talk=bool(_TALKED.search(p)), strict=strict, now=bool(re.search(rf"{_B}(?:الان|حالا){_E}", p)))
    for rx, a, b in _SPANS:
        m = rx.search(p)
        if m:
            q.span, q.word = (a, b), m.group()
            p = p[:m.start()] + p[m.end():]
            break
    p = re.sub(rf"چه (?:روز|ساعت|شب|ماه|تاریخ)[{L}]*|چند ?شنبه[{L}]*", "", p) if wants else p          # what is asked for was not said in these words
    q.words = _content(re.sub(rf"{_B}(?:دست|پیش) (?=کی)", "", p))                 # «چمدونم دست کیه؟» is about the suitcase, not about a hand
    q.order = "first" if _FIRST.search(p) else "last" if _LAST.search(p) else ""
    q.named = bool(re.search(rf"{_B}اسم[{L}]*{_E}", p))
    q.words = [(f, w) for f, w in q.words if not any(_VAGUE.fullmatch(x) for x in f)]
    q.vague = said and not any(w >= 1 for _, w in q.words) or bool(_VAGUE.search(p)) and not any(w >= 1 for _, w in q.words)
    if strict and not q.vague and sum(w >= 1 for _, w in q.words) < 2 and not (q.span and not any(w >= 1 for _, w in q.words)):
        return None                                     # «ساعت چند شد؟», «۳ ضربدر ۴ چند شد؟»: too little to look for, so nothing is read
    return q


def _days_ago(ts, now):
    return int((now + _TEHRAN) // DAY) - int((ts + _TEHRAN) // DAY)


def _fits_time(query, text, ago):
    """2 = the thing happened then, 1 = it was said then, 0 = neither or, when they name another day themselves, not that."""
    if not query.span:
        return 1
    start, end = query.span
    event = next((ago + _EVENT_DAY[w] for w in plain(text).split() if w in _EVENT_DAY), None)
    if event is not None and (end <= event <= start or not query.said):
        return 2 * (end <= event <= start)
    return int(end <= ago <= start)


def _answers(wants, text):
    """Does the message contain the kind of thing that is asked for?"""
    p = plain(text)
    if wants == "who":                                  # «کی» is also «when»
        return bool(WHEN_RX.search(p)) or any(w in NAMES or w.rstrip("ه") in NAMES for w in p.split()) or bool(re.search(rf"{_B}(?:{FAMILY}|دوست|رفیق|آقا|خانم|دکتر|همکار|عمو)", p))
    if wants == "where":
        return bool(re.search(rf"{_B}(?:تو|توی|در|به|روی|زیر|پشت|کنار|خونه|رفت|اومد)", p))
    if wants == "number":
        return bool(re.search(rf"\d|{_B}(?:یه|یک|دو|سه|چهار|پنج|شش|شیش|هفت|هشت|نه|ده|بیست|سی|چهل|پنجاه|صد|هزار|میلیون|اول|دوم|سوم|نصف|نیم)[{L}]*{_E}", p))
    return True


def _pieces(text):
    """A long message counts sentence by sentence: only the part that answers is quoted."""
    return [text] if len(text) <= 160 else [x for x in re.split(r"(?<=[.!؟\n])\s+", text) if x.strip()][:12]


_ORDER = re.compile(rf"^(?!.*یادت).*{_B}(?:پخش|پیدا|معرفی|روشن|خاموش|سرچ|جستجو) کن$|{_B}(?:بگو|بذار|بفرست)$")


def statements(messages):
    """What was told, not what was asked or ordered: [(message, text)]."""
    for m in messages:
        for text in _pieces(re.sub(r"^\s*(?:فالیتم|فالی|ربات)(?: جان)?[،, ]+", "", m["text"])):
            if len(text.split()) >= 2 and "؟" not in text and "?" not in text and asked(text) is None and classify(text) not in ("question", "social", "thanks", "bye", "filler") \
                    and not _ORDER.search(plain(text).strip(" .!")):
                yield m, text.strip()


def find(query, messages, now, limit=3):
    """[text] of the messages, given newest first, that answer the query."""
    heavy = any(w >= 1 for _, w in query.words)
    place = {id(m): i for i, m in enumerate(messages)}
    if heavy and not query.vague:                       # only messages that name the subject are worth the costly reading; often there is none
        subject = frozenset().union(*(f for f, w in query.words if w >= 1))
        about = [m for m in messages if any(not subject.isdisjoint(forms(w)) for w in tokens(plain(m["text"])))]
        if not about or not query.now:                  # «الان ...» also looks at what was said after the match
            messages = about
    told = [(m, t, _fits_time(query, t, _days_ago(m["ts"], now))) for m, t in statements(messages)]
    if query.vague:
        there = [x for x in told if x[2]]
        if query.named:                                 # «اسم اون چیزی که گفتم»: something that was given a name
            there = [x for x in there if _CALLED.search(plain(x[1]))][:1] or []
        elif query.order == "first":
            there = there[-1:]
        elif query.order == "last":
            recent = [x for x in there if now - x[0]["ts"] <= 7200]
            there = recent[:2] if recent else there[:1]
        elif not query.span:                            # the talk that is going on, or the last one
            newest = there[0][0]["ts"] if there else 0
            there = [x for x in there if newest - x[0]["ts"] <= 3600]
        return [t for _, t, _ in there[:limit]][::-1]
    total = sum(w for _, w in query.words)
    if not total and not (query.span and query.wants):
        return []
    best = []
    for n, (m, text, then) in enumerate(told):
        have = [f for f, _ in _content(text)]
        hit = [(w, any(f & h for h in have)) for f, w in query.words]
        cover = sum(w for w, ok in hit if ok) / total if total else 0
        strong = any(ok for w, ok in hit if w >= 1)
        if heavy and not strong or cover < (.55 if query.said else .7) or query.span and not then:
            continue
        if query.named and sum(ok for _, ok in hit) < 2 and not (_CALLED.search(plain(text)) or any(w in NAMES for w in plain(text).split())):
            continue                                    # «گربم مریضه» is no answer to «اسم گربم چیه؟»
        if query.strict and (cover < .95 or sum(w >= 1 for w, _ in hit) < 2):
            continue
        if not heavy and not (query.span and then):    # «ظهر کجا رفتم» needs at least the time
            continue
        best.append((cover + .15 * _answers(query.wants, text) + .1 * then - .004 * min(place[id(m)], 25), -n, text))
    if not best and query.span and not heavy and query.wants:
        best = [(1, -n, t) for n, (_, t, then) in enumerate(told) if then == 2 and (query.wants in ("what", "where") or _answers(query.wants, t))][:1]      # «دیشب کجا بودم»
    best.sort(reverse=True)
    if best and query.now and _BEFORE.search(plain(best[0][2])):         # «الان خونه‌م کجاست؟»: not the one that is called the old one
        newer = [t for _, t, _ in told[:-best[0][1]] if _PRESENT.search(plain(t))]
        return newer[-1:] or [best[0][2]]
    return [t for _, _, t in best[:1]]
