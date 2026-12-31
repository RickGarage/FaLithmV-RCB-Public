# -*- coding: utf-8 -*-
"""Dynamic segmentation: one message -> any number of ordered intents.

1. hard boundaries      ؟ ! newline . ؛ and numbered lists
2. soft boundaries      commas, «و», «راستی»… and *no punctuation at all*; accepted only when both
                        sides can stand alone as a question, request or statement
3. distribution         «پایتخت و جمعیت ژاپن چیه» -> two questions sharing one subject
4. clean-up             filler («یه سوال داشتم») is recognised so it never becomes an answer
"""
import re
from dataclasses import dataclass, field
from typing import List

from . import boundary
from .appraisal import exclaims
from .fa_text import L, ZWNJ, plain
from .intent import evidence

_B, _E = rf"(?<![{L}\w])", rf"(?![{L}\w])"
QUESTION_END = (r"کجاست|کجاس|کجان|چیه|چیست|چیا|کیه|کیست|کیا|چنده|چندمه|چندم|چقدره|چقده|چطوره|چجوریه|چطوریه|کدومه|چی بود|کی بود|"
                r"کجا بود|چند میشه|چقدر میشه|چی میشه|چند است|چقدر است|چطور است|کجا است|چه خبره|چه روزیه|چند درجه(?:س|ست| است)|"
                r"چند نفر(?:ه| است)|کدوم شهره|کی هستی(?:د|ن)?|کی بودی|چیکاره ای|چند سالته")
QUESTION_WORD = (rf"{QUESTION_END}|کجا|کی|چی|چه|چند|چقدر|چقد|چطور|چطوری|چجوری|چگونه|چرا|کدوم|کدام|آیا|مگه|what|who|where|when|why|how")
IMPERATIVE = (r"معرفی کن(?:ید|ین)?|پیشنهاد (?:بده|بدید|بدین|کن|میدی)|تعریف کن|توضیح بده|حساب کن|بگو|بگید|بگین|بده|بدید|بفرست|پیدا کن|"
              r"یاد بگیر|تحقیق کن|مطالعه کن|بنویس|ترجمه کن|یادت باشه|یادت بمونه|یادت نره|پاک کن|فراموش کن|بخون|نشون بده|نشونم بده|"
              r"کمک کن|کمکم کن|سرچ کن|جستجو کن|صدام کن|بشمار|مقایسه کن|انتخاب کن")
_VERB = (r"است|هست|هستم|هستی|بود|بودم|نیست|نیستم|شد|شدم|شده|کرد|کردم|کردیم|دارم|داری|داره|داریم|دارن|رفتم|رفت|اومد|اومدم|"
         r"گرفتم|گرفت|خوردم|خورد|دیدم|زدم|زد|گفتم|گفت|خریدم|باختیم|بردیم|میشه|میشم|میشی|"
         rf"ن?می[{L}]{{2,}}(?:م|ی|ه|یم|ن|د)|خستم|خستهم|خوبم|خوشحالم|ناراحتم|عصبانیم|حالم|دلم")
_SOCIAL = (r"خوبی|خوبین|خوبید|چطوری|چطورید|چطورین|حالت چطوره|حالت خوبه|چه خبرا?|چخبرا?|خوب هستی(?:ن|د)?|احوالت چطوره|سلامتی|"
           r"چیکار میکنی|چیکارا میکنی|خسته نباشی(?:د|ن)?")
_THANKS = (r"(?:خیلی )?(?:ممنون(?:م|تم)?(?: ازت)?|مرسی|سپاس(?:گزارم)?|تشکر|دمت گرم|مچکرم?|دستت درد نکنه)")
_BYE = r"خداحافظ|خدافظ|خدانگهدار|فعلا بای|بای|بدرود|شب بخیر|شبت بخیر"
_CONNECT = (r"راستی|همچنین|ضمنا|ضمناً|در ضمن|بعدش|بعدشم|بعدم|بعد هم|یه چیز دیگه(?![\s\u200c]*(?:است|ست|س(?!\w)))|یه سوال دیگه|سوال بعدی|سوال دیگه(?: اینکه)?|"
            r"یکی دیگه اینکه|و اینکه|حالا")
_FILLER = (r"(?:(?:بعدشم?|بعدم|ضمنا|همچنین|در ضمن|سوال بعدی(?: اینکه)?|یه چیز دیگه|ببخشید|ببین|خب|خوب|میگم|راستی|حالا|لطفا|لطفاً|رفیق(?! (?:صمیمی|قدیمی|دوران|جون ?جونی))|داداش|بچه ها|بچهها|عزیزم|یه لحظه|بگو ببینم|بی زحمت|بیزحمت|"
           r"(?:من )?(?:یه|یک|چند تا|چندتا|دو تا|دوتا|سه تا) سوال(?:ی|ات)?(?: (?:داشتم|دارم|بپرسم|میپرسم|دیگه))?|سوال(?:م)? اینه(?: که)?|سوال داشتم|سوال دارم|میخواستم بپرسم|"
           rf"میشه بپرسم|میتونم بپرسم|اممم?|عه|اوکی|باشه|آها|اها|و|هم)(?![{L}])[\s،,.:!؟]*)+")
_SUBORDINATE = re.compile(rf"^(?:و )?(?:اگه|اگر|وقتی|چون|هرچند|با اینکه|تا وقتی|هر وقت|از وقتی|درسته که){_E}")

_rx = lambda p: re.compile(p, re.I)                                            # noqa: E731
QWORD_RX = _rx(rf"{_B}(?:{QUESTION_WORD}){_E}")
IMP_RX = _rx(rf"{_B}(?:{IMPERATIVE}){_E}")
VERB_RX = _rx(rf"{_B}(?:{_VERB}){_E}|[{L}]{{2,}}ام{_E}")
SOCIAL_RX = _rx(rf"^(?:{_SOCIAL}){_E}")
THANKS_RX = _rx(rf"^(?:(?:واقعا|خیلی|از صمیم قلب|ازت|از شما|ازتون) )*{_THANKS}{_E}")
BYE_RX = _rx(rf"^(?:{_BYE}){_E}")
FILLER_RX = _rx(rf"^{_FILLER}$")
FILLER_LEAD_RX = _rx(rf"^{_FILLER}(?=\S)")
_CONNECT_RX = _rx(rf"\s+(?:و )?(?<!همین )(?<!تا )(?=(?:{_CONNECT}){_E})")
_POLAR = _rx(rf"{_B}(?:رباتی|آدمی|زنده ای|بلدی|میدونی|میشناسی|دوست داری|یادته|هستی|بودی|داری){_E}|{_B}یا (?:نه|نیست){_E}")
# «چه روز قشنگی» admires (or complains), it does not ask
_EXCLAIMS = _rx(r"^(?:به به |وای |عجب |واقعا )*(?:چه|عجب) (?:\S+ ){1,2}(?:قشنگ|خوشگل|زیبا|خوب|خفن|باحال|عالی|جالب|عجیب|بد|مزخرف|گند|بیخود|مسخره|افتضاح|سخت|سرد|گرم|شلوغ|طولانی|باهوش|زرنگ|بامزه|خنده دار|شیرین)(?:ی|ایی|یی)?$|^(?:وای |ببین )*چه [آ-ی]+ی (?:زدم|کردم|خوردم|شد|بود|کردیم|زدیم|خوردیم)(?: (?:امروز|دیروز|دیشب|من|ما|بابا|واقعا))*$")
# «این چه وضعشه», «این چه حرفیه»: the form of a question, never one
_OUTRAGE = _rx(rf"^(?:(?:خب|آخه|داداش|بابا|واقعا|رفیق) )*(?:این|اینا|اینم) (?:دیگه )?چه (?!رنگ|نوع|شهر|کشور|ساعت|روز|سال|زبان|مدل|فیلم|آهنگ|کتاب|بازی|حیوون|گل|شماره|برند)[{L}]+(?: [{L}]+)?(?:یه|شه|ه|یست|شونه)(?: دیگه| بابا| آخه)?$")
_FOUND_OUT = _rx(r"^(?:بالاخره |تازه |الان |خودم |آها |پس )*(?:(?:\S+ ){0,3}یاد گرفت(?:م|یم)|فهمیدم|یادم (?:اومد|افتاد)|متوجه شدم) (?:که )?(?:چرا|چی|چطور|چطوری|کجا|کی|چه)(?!\S)")
_WHOLE = _rx(rf"{_B}(?:همه|هر|هیچ) ?(?:چی|چه|کی|کجا){_E}|{_B}هیچی{_E}")
# «چند روز پیش», «چند دقیقه بیشتر طول نکشید»: some, not how many
_SOME = _rx(rf"^(?:(?:فقط|همین|حدود|تا|بعد از|از|حداقل|بله|آره|نه|یه|یک)[،, ]+)*{_B}چند (?:روز|دقیقه|ساعت|ثانیه|هفته|ماه|سال|بار|نفر|تا|وقت) ?(?:ی|ای)? (?:پیش|قبل|بعد|دیگه|دیگر|بیشتر|اخیر|هم|از|پیاده|راه|طول|اومدن|بیش)|{_B}(?:تا|بعد از|از|هر|برای|طی) چند (?:روز|دقیقه|ساعت|هفته|ماه|سال)(?! (?:باز|کار|طول)){_E}")
_NOT_AN_ASK = _rx(r"^(?:بهم |به من |لطفا |میشه |اگه میشه )*(?:بگو|بگید|بگین|بده)(?: ببینم)?$")

ATTR = r"پایتخت|جمعیت|مساحت|وسعت|واحد پول|زبان رسمی|زبان|رئیس ?جمهور"
_PAIR_ATTR = _rx(rf"^(?P<pre>.*?)(?P<attrs>(?:{ATTR})(?:\s*(?:،|و)\s*(?:{ATTR}))+)\s+(?P<rest>\S.*)$")
_PAIR_SUBJ = _rx(rf"^(?P<attr>{ATTR})\s+(?P<a>[{L}{ZWNJ}]+(?: [{L}{ZWNJ}]+)?)\s+و\s+(?P<b>[{L}{ZWNJ}]+(?: [{L}{ZWNJ}]+)?)\s+(?P<end>(?:{QUESTION_END}).*)$")
_SHARED = rf"{ATTR}|هوای|آب و هوای|آبوهوای|دمای|قیمت|تاریخچه"
# «پایتخت مصر، چین و عراق کجاست»: any number of subjects share the head and the ending
_LIST_SUBJ = _rx(rf"^(?P<attr>{_SHARED})\s+(?P<items>[{L}{ZWNJ}]+(?: [{L}{ZWNJ}]+)?(?:\s*(?:،|\sو\s)\s*[{L}{ZWNJ}]+(?: [{L}{ZWNJ}]+)??)+)\s+(?P<end>(?:{QUESTION_END}|رو بگو|رو هم بگو|رو میگی).*)$")
# «یه فیلم، یه کتاب و یه بازی پیشنهاد بده»: several objects share one verb
_LIST_OBJ = _rx(rf"^(?P<items>(?:یه|یک) [{L}{ZWNJ} ]+?(?:\s*(?:،|\sو\s)\s*(?:یه|یک) [{L}{ZWNJ} ]+?)+)\s+(?:هم |برام |بهم )?(?P<end>{IMPERATIVE})(?P<tail>.*)$")
_COMPOUND = ("بوسنی و هرزگوین", "ترینیداد و توباگو", "سنت کیتس و نویس", "آب و هوا")


# «چطوری استیک می‌پزی», «چطوری آشپزی یاد بگیرم»: a way of doing something, not «how are you»
_HOW_TO = _rx(rf"^(?:چطوری|چطور|چجوری) (?:(?!هستی|حالت|شما|تو )\S+ ){{1,10}}(?:(?:می|ب|نمی)[{L}]{{2,}}|(?:می ?)?کن(?:م|ی|یم|ن|ه))$")
_LETTER = "(?:ای|بی|سی|دی|اف|جی|اچ|آی|جی|کی|ال|ام|ان|او|پی|کیو|آر|اس|تی|یو|وی|ایکس|وای|زد)"
_LETTERS = _rx(rf"(?<![{L}]){_LETTER}(?:\.\s+{_LETTER}(?![{L}])){{1,}}\.?")      # «سی. ان. ان. را»


@dataclass
class Segment:
    text: str
    kind: str = "statement"         # question | request | social | thanks | bye | filler | statement
    depends_on: List[int] = field(default_factory=list)




def classify(text: str) -> str:
    p = plain(text).strip(" ؟!.،,؛:")
    if not p or FILLER_RX.match(p):
        return "filler"
    if THANKS_RX.match(p):
        return "thanks"
    if BYE_RX.match(p):
        return "bye"
    if SOCIAL_RX.match(p) and len(p.split()) <= 5 and not _HOW_TO.match(p):
        return "social"
    if IMP_RX.search(p) and not _NOT_AN_ASK.match(p):
        return "request"
    if exclaims(text) or "؟" not in text and (_EXCLAIMS.match(p) or _FOUND_OUT.match(p)) or _OUTRAGE.match(p):
        return "statement"
    if QWORD_RX.search(_WHOLE.sub(" ", _SOME.sub(" ", p) if "؟" not in text else p)) or "؟" in text or _POLAR.search(p):
        return "question"
    return "statement"


def _stands_alone(text: str) -> bool:
    """Can this piece be a segment of its own, judged without punctuation?"""
    p = plain(text).strip(" ؟!.،,؛")
    if not p or _SUBORDINATE.match(p):
        return False
    return (classify(p) in ("question", "request", "social", "thanks", "bye")
            or bool(VERB_RX.search(p) and len(p.split()) >= 2))


def _different_wants(left: str, right: str) -> bool:
    """Two neighbours the intent model reads as two clearly different wishes: «احساس تنهایی و ساعت الان».

    Punctuation-free grammar rules only know clauses with a verb; this covers noun phrases. Both sides need
    more than one word (or be small talk), otherwise a name or a list item would become a segment.
    """
    a, b = evidence(left), evidence(right.split("،")[0])
    return (a.best != b.best and min(a.p, b.p) >= 0.6 and "statement" not in (a.best, b.best)
            and all(len(t.split()) > 1 or e.best in ("social", "emotion", "identity") for t, e in ((left, a), (right, b)))
            and not _SUBORDINATE.match(plain(left)) and not _SUBORDINATE.match(plain(right)))


def _strong(text: str) -> bool:
    return classify(plain(text).strip(" ؟!.،,؛")) in ("question", "request", "social", "thanks", "bye")


def _split_plain_flow(piece: str) -> List[str]:
    """Split a run of clauses that has no punctuation: «... کجاست هوای برلین چطوره یه جوک بگو»."""
    words = piece.split()
    for i in range(1, len(words)):
        left, right = " ".join(words[:i]), " ".join(words[i:])
        if right.startswith(("،", ",")):
            continue
        pl = plain(left)
        ended = (re.search(rf"(?:^|\s)(?:{QUESTION_END})$", pl) or re.search(rf"(?:^|\s)(?:{IMPERATIVE})$", pl)
                 or re.match(rf"^(?:{_SOCIAL}|{_THANKS})$", pl))
        if len(words) - i <= 2 and pl in ("چیا", "کیا") or i == 1 and pl in ("چیا", "کیا"):          # «چیا ازم یادته»
            continue
        if not ended or _NOT_AN_ASK.match(pl) or FILLER_RX.match(pl):
            continue
        # «حساب کن ۲+۲ چنده» / «بگو پایتخت ... کجاست»: the verb introduces the question
        if re.match(rf"^(?:\S+ ){{0,1}}(?:{IMPERATIVE})$", pl) and classify(right) == "question" and len(pl.split()) <= 2:
            continue
        if classify(left) == "social" and SOCIAL_RX.match(plain(right)) and len(right.split()) <= 3:
            return [piece]                          # «چه خبرا خوبی خوشی» is one «how are you»
        # «چند میشه» may still be completed: «چی میشه اگه ...»
        if _SUBORDINATE.match(plain(right)) or right.startswith("که "):       # «مرسی که هستی»
            continue
        body = re.sub(r"^(?:و|هم)\s+", "", right)
        if _strong(body):
            return [left] + _split_plain_flow(body)
    return [piece]


_OTHER_PERSON = _rx(rf"^(?:\S+ ){{0,3}}?(?:کجا|چطور|چطوری|چجوری|چگونه|کی|چی|با چی) .*?[{L}]{{2,}}(?:م|یم|ی)(?:ش|شون)?$")
_ABOUT_IT = _rx(rf"^(?!که |نه )[{L}]{{2,}}(?: [{L}]+){{0,3}} (?:داره|هست|میشه|ممکنه|خوبه|لازمه)$")


def _split_soft(piece: str) -> List[str]:
    """Commas and «و» between two clauses that can both stand alone."""
    if len(_distribute(piece)) > 1:                 # «پایتخت مصر، چین و عراق کجاست»: one question about three
        return [piece]
    for m in re.finditer(r"\s*[،,]\s*(?:و\s+)?|\s+و\s+", piece):
        left, right = piece[:m.start()], piece[m.end():]
        if not left.strip() or any(c in piece[max(0, m.start() - 9):m.end() + 9] for c in _COMPOUND):
            continue
        if boundary.is_number(left, right):
            continue                                                   # «بیست و هشت اسفند»
        is_and = "،" not in m.group() and "," not in m.group()
        if is_and and boundary.waits(left, right):
            continue
        if is_and and "؟" in right and _OTHER_PERSON.match(plain(left).strip()) and _ABOUT_IT.match(plain(right).strip(" ؟")):
            return _split_soft(left) + _split_soft(right)             # «از کجا بخرمش و ارزش خرید داره؟»: another person, another question
        if (_stands_alone(left) and (_strong(right) or (not is_and and _stands_alone(right)))) or _different_wants(left, right):
            return _split_soft(left) + _split_soft(right)
    # a bare noun list such as «پایتخت ژاپن، جمعیت برزیل، واحد پول روسیه»
    parts = [x.strip() for x in re.split(r"[،,]", piece) if x.strip()]
    if len(parts) > 1 and all(re.match(rf"^(?:{ATTR})\s+\S", plain(x)) for x in parts):
        return parts
    return [piece]


_BOTH_NAMES = _rx(rf"^(?:اسم )(?P<a>[{L}{ZWNJ}]{{2,}})\s*(?:،|\sو)\s*(?:اسم )?(?P<b>[{L}{ZWNJ}]{{2,}}?(?:م|مون|هام))(?P<end>(?: رو)? (?:چی|بگو|یادته|یادت|رو بگو).*)$")


# «هوای تبریز امروز و فردا چطوره»: one place on two days
_DAYS = r"امروز|امشب|فردا|فرداشب|پس ?فردا"
_TWO_DAYS = _rx(rf"^(?P<pre>(?:(?:آب ?و ?)?هوای|دمای)\s+[{L}{ZWNJ}]+(?: [{L}{ZWNJ}]+)?)\s+(?P<a>{_DAYS})\s*(?:،|\sو)\s*(?P<b>{_DAYS})(?P<end>(?:\s.*|؟)?)$")
# «واحد پول هند، چین و ژاپن»: the same without a question at the end; «زبان بدن و ارتباط» is one topic
_LIST_BARE = _rx(rf"^(?P<attr>پایتخت|جمعیت|مساحت|وسعت|واحد پول|زبان رسمی|رئیس ?جمهور|هوای|آب و هوای|قیمت)\s+(?P<items>[{L}{ZWNJ}]+(?: [{L}{ZWNJ}]+)?(?:\s*(?:،|\sو\s)\s*[{L}{ZWNJ}]+(?: [{L}{ZWNJ}]+)?)+)(?P<end>\s*[؟.!]?)$")


def _distribute(seg: str) -> List[str]:
    m = _TWO_DAYS.match(seg)
    if m and not re.search(r"\s(?:و|،)\s", m.group("end")):
        return [f"{m.group('pre')} {m.group(d)}{m.group('end')}" for d in "ab"]
    m = _LIST_BARE.match(seg) if not any(c in seg for c in _COMPOUND[:3]) else None
    if m:
        items = [x.strip() for x in re.split(r"\s*،\s*(?:و\s+)?|\s+و\s+", m.group("items")) if x.strip()]
        odd = lambda x: QWORD_RX.search(x) or IMP_RX.search(x) or VERB_RX.search(x) or re.search(rf"{_B}(?:{ATTR}|هوا|هوای|یه|یک|این|اون|{_DAYS}|من|تو){_E}|(?:شون|اش|ش|م|ت|ه)$", x)       # noqa: E731
        if len(items) > 1 and not any(odd(plain(x)) for x in items[1:]) and not QWORD_RX.search(plain(items[0])):
            return [f"{m.group('attr')} {x}{m.group('end').strip()}" for x in items]
    m = _BOTH_NAMES.match(plain(seg).strip())                   # «اسم سگ و طوطیم چیه؟», «اسم داداشم و خواهرم رو بگو»
    if m:
        a = m.group("a") if m.group("a").endswith("م") else m.group("a") + "م"
        end = " چیه" + ("؟" if "؟" in seg else "")
        return [f"اسم {a}{end}", f"اسم {m.group('b')}{end}"]
    if any(c in seg for c in _COMPOUND):
        return [seg]
    m = _PAIR_ATTR.match(seg)
    if m:
        attrs = [a.strip() for a in re.split(r"\s*(?:،|و)\s+", m.group("attrs")) if a.strip()]
        return [f"{a} {m.group('rest')}" for a in attrs]
    for rx, form in ((_LIST_SUBJ, "{attr} {x} {end}"), (_LIST_OBJ, "{x} {end}")):
        m = rx.match(seg)
        if m:
            items = [x.strip() for x in re.split(r"\s*،\s*(?:و\s+)?|\s+و\s+", m.group("items")) if x.strip()]
            if len(items) > 1 and not any(QWORD_RX.search(plain(x)) or IMP_RX.search(plain(x)) for x in items):
                return [form.format(x=x, **{k: v for k, v in m.groupdict().items() if k in ("attr", "end")}) for x in items]
    m = _PAIR_SUBJ.match(seg)
    if m and not QWORD_RX.search(plain(m.group("b"))):
        return [f"{m.group('attr')} {m.group(k)} {m.group('end')}" for k in ("a", "b")]
    return [seg]


_TOLD_BEFORE = _rx(r"^(?:قبلا |من |خودم |که )*(?:بهت )?(?:گفتم|گفته بودم)(?: بهت| که| قبلا)*$")


def segment(text: str) -> List[Segment]:
    """Ordered segments of a normalized message (greeting already removed)."""
    t = re.sub(rf"(?:^|(?<=\s))\d{{1,2}}\s*[.)\-]\s+(?=[{L}A-Za-z])", "\n", text or "")
    t = _LETTERS.sub(lambda m: m.group().replace(".", ""), t)       # «بی. بی. سی.»
    t = re.sub(r"چه روزی? و چه ماهی", "چه روزی از چه ماهی", t)
    pieces = re.split(r"(?<=[؟!؛])\s*|(?<=\.)\s+|(?<=…)\s*|\n+", t)
    out = []
    for piece in pieces:
        for part in _CONNECT_RX.split(piece):
            for soft in _split_soft(part.strip()):
                for flow in _split_plain_flow(soft):
                    # one subject shared by several questions is handled below and must arrive there in one piece
                    out += [flow] if len(_distribute(flow)) > 1 else boundary.split(flow, message=t)
    segs = []
    for raw in out:
        raw = raw.strip(" ،,")
        if not re.search(rf"[{L}A-Za-z0-9]", raw):
            continue
        body = raw if FILLER_RX.match(plain(raw).strip(" ؟!.،,؛:")) else _strip_lead(raw)
        if segs and _TOLD_BEFORE.match(plain(body).strip(" ؟!.،,؛")) and segs[-1].kind == "question":
            segs[-1] = Segment(f"{body.strip(' ؟!.،,؛')} {segs[-1].text}", "question")       # «چمدونم دست کیه؟ گفته بودم بهت» is one question
            continue
        # leading small talk glued to a real request: «خوبی چه خبر ساعت چنده»
        segs += [Segment(x, classify(x)) for x in _distribute(body)]
    return segs


def _strip_lead(raw: str) -> str:
    """Drop filler words from the start («ببخشید یه سوال، پایتخت ...») but never the whole text."""
    m = FILLER_LEAD_RX.match(raw.replace(ZWNJ, ""))
    if not m:
        return raw
    rest = raw.replace(ZWNJ, "")[m.end():]
    # map back to the original string so that ZWNJ inside the remaining text survives
    keep = len(rest)
    i = len(raw)
    while keep and i > 0:
        i -= 1
        keep -= raw[i] != ZWNJ
    return raw[i:].strip() or raw


# ------------------------------------------------------------------ one thought typed in several messages
_GREET = _rx(r"^(?:سلام+|درود|هی|الو|hi|hello|سلام علیکم|صبح بخیر|عصر بخیر)(?: \S+){0,2}$")
_HANGS = _rx(r"(?:^| )(?:به|از|با|تو|توی|در|برای|واسه|که|و|یا|یه|یک|این|اون|هوای|درباره|درباره ی|راجع به|در مورد|مثل|بدون|ضربدر|ضرب در|تقسیم بر|به علاوه|منهای|اسم|پایتخت|جمعیت|قیمت|معنی|واحد پول|زبان رسمی)$")
_GOES_ON = _rx(r"^(?:که|چون|ولی|اما|تا|یعنی|و|یا|وگرنه|برای اینکه|واسه اینکه)(?: |$)")
_END_ONLY = _rx(rf"^(?:(?:الان|امروز|فردا|دقیقا) )?(?:{QUESTION_END})$")
_IS = _rx(rf"[{L}]{{2,}}(?:ست|ه)$")


def _open(text: str) -> bool:
    """«اسم سگم», «وای امروز»: the beginning of something, not something said."""
    p = plain(text).replace("ؤ", "و").strip()
    if re.search(r"[؟?!.…,،:]$", p) or len(p.split()) > 4 or FILLER_RX.match(p) or _GREET.match(p) or not re.search(r"\w", p):
        return False
    if _HANGS.search(p):
        return True
    if classify(p) != "statement" or VERB_RX.search(p):
        return False
    said = evidence(p)
    return not (said.best in ("emotion", "social", "identity", "chitchat") and said.p >= 0.6) and not (len(p.split()) > 1 and _IS.search(p))


def compose(messages: List[str]) -> str:
    """The messages of one burst as one text: a new line between two thoughts, a space inside one («هوای», «تهران», «چطوره؟»)."""
    out = ""
    for text in (m.strip() for m in messages):
        if not text or not out:
            out = out or text
            continue
        last, p = out.rsplit("\n", 1)[-1], plain(text).replace("ؤ", "و").strip(" ؟!.،,؛")
        whole = _stands_alone(text) and len(p.split()) >= 3 and evidence(last).p >= 0.8 and evidence(last).best not in ("statement", "calc")      # «جوک», then «ساعت الان چنده»
        joined = (_open(last) and (not whole or bool(_HANGS.search(plain(last).strip()))) and not FILLER_RX.match(p) and not _GREET.match(p) and not re.match(rf"(?:{_CONNECT}){_E}", p)
                  or not re.search(r"[؟?!.]$", last) and (_GOES_ON.match(p) or _END_ONLY.match(p) and classify(last) == "statement" and not FILLER_RX.match(plain(last)) and not _GREET.match(plain(last))))
        out += (" " if joined else "\n") + text
    return out
