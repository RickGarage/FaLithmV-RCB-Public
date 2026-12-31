# -*- coding: utf-8 -*-
"""Everyday knowledge without a network: what a remark is about, and what somebody sensible would say to it.

``knowledge/situations.json`` holds hand-written situations. This module finds the one a text is about, turns a short
clause around («ماشینم خراب شده» -> «ماشینت خراب شده») and reads whether a remark is good or bad news.
"""
import json
import re
from functools import lru_cache
from pathlib import Path

from .fa_text import L, normalize, plain
from .intent import model

FILE = Path(__file__).resolve().parent.parent / "knowledge" / "situations.json"
_BAD = re.compile(r"بد(?:ه|م|جور)?(?![آ-ی])|خراب|گند|افتضاح|داغون|باخت|از دست|نشد(?![آ-ی])|نمیشه|سخته|مشکل|لعنت|حیف|گم (?:کرد|شد)|دزدید|شکست|سوخت|قطع|بدبخت|بدشانس|رو اعصاب|زهرمار|مزخرف|رد شدم|عقب افتاد")
_GOOD = re.compile(r"خوشحال|عالی|قبول شد|بردیم|بردم(?![آ-ی])|موفق شد|خوش گذشت|باحال|تموم کردم|(?:خونه|ماشین|موتور|گوشی|لپ ?تاپ|کنسول|دوچرخه|بلیط)\S* .*خریدم|گرفتم بیست|جایزه|هور+ا|ایول|ازدواج کرد|عقد کرد|بچه ?دار شد|به دنیا اومد|استخدام شد|آشتی کرد|جور شد|درست شد(?![آ-ی])|(?:پس|برش) گرفتم")
_WILL_NOT = re.compile(r"(?<![آ-ی])(?:نمی ?[آ-ی]+|ن(?:رس|تون|یا|ر|ش|خور|بین|گیر|خواب)[آ-ی]*)(?:م|یم)(?![آ-ی])")      # «فردا نرسم» is no plan to wish luck for
_PLAN = re.compile(r"(?<![آ-ی])(?:میخوام|میخوایم|قراره|قصد دارم|تصمیم گرفتم|فردا|پس ?فردا|هفته ?ی? (?:بعد|دیگه)|بعدا)(?![آ-ی])")


class Situation(dict):
    @property
    def pattern(self):
        return _compiled()[self["id"]]


@lru_cache(maxsize=1)
def _data():
    d = json.loads(FILE.read_text(encoding="utf-8"))
    return [Situation(s) for s in d["situations"]], [(re.compile(n["rx"]), n) for n in d["notions"]]


@lru_cache(maxsize=1)
def _compiled():
    return {s["id"]: re.compile(s["rx"]) for s in _data()[0]}


def situation(text: str):
    """The situation a text describes, or None. More specific situations come first in the file."""
    p = plain(text)
    return next((s for s in _data()[0] if s.pattern.search(p)), None)


def notion(text: str):
    p = plain(text)
    return next((n for rx, n in _data()[1] if rx.search(p)), None)


def valence(text: str) -> str:
    p = plain(text)
    return "bad" if _BAD.search(p) else "good" if _GOOD.search(p) else "plan" if _PLAN.search(p) and not _WILL_NOT.search(p) else ""


# ------------------------------------------------------------------ turning a clause around
_WORDS = {"من": "تو", "منم": "تو هم", "منو": "تو رو", "ما": "شما", "خودم": "خودت", "خودمون": "خودتون", "برام": "برات", "واسم": "واست", "بهم": "بهت", "ازم": "ازت", "باهام": "باهات",
          "هستم": "هستی", "نیستم": "نیستی", "دارم": "داری", "ندارم": "نداری", "داریم": "دارید", "داشتم": "داشتی", "بودم": "بودی", "نبودم": "نبودی", "شدم": "شدی", "کردم": "کردی", "نکردم": "نکردی",
          "رفتم": "رفتی", "نرفتم": "نرفتی", "زدم": "زدی", "خوردم": "خوردی", "گرفتم": "گرفتی", "دیدم": "دیدی", "ندیدم": "ندیدی", "گفتم": "گفتی", "اومدم": "اومدی", "نیومدم": "نیومدی", "خریدم": "خریدی",
          "دادم": "دادی", "رسیدم": "رسیدی", "خوندم": "خوندی", "نوشتم": "نوشتی", "ساختم": "ساختی", "پختم": "پختی", "موندم": "موندی", "خوابیدم": "خوابیدی", "افتادم": "افتادی", "گذاشتم": "گذاشتی",
          "برم": "بری", "کنم": "کنی", "بشم": "بشی", "شم": "شی", "بدم": "بدی", "بزنم": "بزنی", "بخرم": "بخری", "بگیرم": "بگیری", "بخونم": "بخونی", "ببینم": "ببینی", "بخورم": "بخوری", "بسازم": "بسازی",
          "هستیم": "هستید", "نیستیم": "نیستید", "کردیم": "کردید", "رفتیم": "رفتید", "شدیم": "شدید", "خوردیم": "خوردید", "دیدیم": "دیدید", "بودیم": "بودید", "گرفتیم": "گرفتید", "بریم": "برید", "کنیم": "کنید", "خستم": "خسته‌ای", "پام": "پات", "سرم": "سرت", "دلم": "دلت", "دستم": "دستت"}
_NATIVE = frozenset("هم چشم اسم قلم تیم فیلم مردم خانم سلام کدوم کدام مهم جسم علم رحم زخم تخم کم نیم سیم بیم دم غم نم بم خم سم گم جم آدم عالم حاکم خادم قدم حرم کرم گرم نرم شرم فرم ترم هرم شبنم پرچم ستم رستم "
                    "انجام اقدام پیام بام دام رام شام جام نام کام عام خام آرام آروم تموم تمام محکم درهم پنجم ششم هفتم هشتم نهم دهم یکم دوم سوم چهارم اول حجم وهم فهم سهم مریم ابراهیم کریم رحیم قدیم مستقیم تسلیم تقویم تنظیم "
                    "سیستم الگوریتم تلگرام اینستاگرام اعلام احترام اسلام امام اینم اونم همینم بازم دیگم معلوم محروم مرحوم مظلوم خرم حتم جرم ورم متهم لازم ملازم ناظم عازم صمیم عظیم حلیم سالم ظالم معلم مترجم مراسم موسم مقاوم".split())
# «وامم», «پام»: a word that may belong to the speaker and would have to be turned around
MINE_ENDING = rf"(?<![{L}])(?!(?:{'|'.join(sorted(_NATIVE))})(?![{L}]))[{L}]{{2,}}م(?![{L}])"
_STATES = frozenset("خوب بهتر خوشحال ناراحت عصبانی نگران کلافه گشنه تشنه خسته مریض منتظر عاشق متنفر مطمئن مجبور بیکار بیدار تنها پشیمان پشیمون راضی دلتنگ آماده گیج هیجان‌زده".split())
_SELF = frozenset(k for k in _WORDS if k not in ("ما", "برام"))
# past and present stems whose «م» is the speaker: «شنیدم» -> «شنیدی», while «امیدم» (my hope) is no verb
_STEMS = re.compile(r"^ن?(?:شنید|پرسید|فهمید|کشید|خندید|ترسید|چرخید|پرید|دوید|پوشید|چشید|خرید|رسید|جنگید|رقصید|موند|خوند|روند|رسوند|نشست|شست|شکست|بست|دونست|تونست|خواست|دوخت|پخت|انداخت|شناخت|فروخت|باخت|ریخت|سوخت|ساخت|گشت|برگشت|نوشت|گذاشت|برداشت|کاشت|کشت|آورد|برد|باخت|شمرد|سپرد|ایستاد|فرستاد|یاد گرفت|چید|دزدید|لرزید|پیچید|گنجید|جا موند)م$")
_REPORTED = re.compile(rf"(?<![{L}])(?:لازمه|باید|نباید|بهتره)(?![{L}])|(?<![{L}])ن?ب[{L}]{{2,}}م(?![{L}])|(?<![{L}])فک(?:ر)? ?(?:می ?)?کنم|شرط می ?بندم|(?<![{L}])(?:تو|تورو|بهت|ازت|خودت|نظرت|شما|ولی|اما|چون|که|اگه|وقتی|یا|خدایا)(?![{L}])|^میشه |^(?:چه|عجب|وای|این|دیگه|هر) |(?<![{L}])(?:اینو|اونو|همینو|اینم|اینا|هیچ|هیچی|هیچوقت)(?![{L}])|(?:کنید|بدید|باشید|بگیر|کنین|بکن|نکن)$|[؟:«»]")


def about_speaker(text: str) -> bool:
    """«داشتم», «پروژه‌ام», «منو»: the clause tells something about the person who says it."""
    words = re.sub(r"(?<=[ه])ام(?![آ-ی])", " من", plain(text)).split()
    return any(w in _SELF or w == "من" or re.fullmatch(r"ن?می\S{2,}(?:م|یم)", w) for w in words)


_TAG_END = re.compile(rf"[\s،,]+(?:باورت می ?\u200c?شه|به خدا|والا|دیگه|خلاصه|می ?\u200c?دونی|بگم بهت)$")


def mirror(text: str) -> str:
    """The clause as the listener says it back, or "" when any word is uncertain. Better no echo than a wrong one."""
    t = re.sub(rf"[^{L}\w\s\u200c؟:«»].*$", "", normalize(text)).strip(" .!،")
    t = _TAG_END.sub("", t)
    words = t.split()
    if not 2 <= len(words) <= 7 or _REPORTED.search(plain(t)):
        return ""
    if re.search(r"(?:عزیزم|جان|جون|بابا|داداش|حاجی|آقا|داش|مشتی)$|[آ-ی]{3,}تو(?![آ-ی])|(?<![آ-ی])(?:نیست|بود|هست)$", plain(t)):
        return ""
    known, out, turned = model().vocabulary, [], False
    for i, w in enumerate(words):
        p = plain(w)
        flat = p.replace(" ", "")
        if flat in _WORDS:
            out.append(_WORDS[flat])
            turned |= flat not in ("بهم",)
        elif _STEMS.match(flat):
            out.append(re.sub(r"م$", "ی", w))
            turned = True
        elif p.startswith(("می", "نمی")) and re.search(r"(?:یم|م)$", p) and (len(flat) > 4 or flat in ("میشم", "میرم", "میدم", "میگم")):
            out.append(re.sub(r"م$", "د", w) if p.endswith("یم") else re.sub(r"م$", "ی", w))
            turned = True
        elif re.search(r"(?:مو|م)$", flat) and flat not in _NATIVE and len(flat) >= 4:
            if flat[:-1] in _STATES:
                out.append(re.sub(r"(?:\u200c?ا?م)$", "\u200cای" if flat[-2] == "ه" else "ی", w))
                turned = True
                continue
            object_, base = flat.endswith("مو"), re.sub(r"(?:مو|م)$", "", flat)
            if flat in ("شمو", "عمو", "لیمو") or not (base in known or base + "ه" in known):
                return ""
            out.append(re.sub(r"مو$" if object_ else r"م$", "تو" if object_ else "ت", w))
            turned = True
        elif flat.endswith("مون") and len(flat) > 4 and (flat[:-3] in known or flat[:-3] + "ه" in known):          # «کوچه‌مون» -> «کوچه‌تون»
            out.append(re.sub(r"مون$", "تون", w))
            turned = True
        elif re.search(r"(?:مون|ام)$", flat) and flat not in known:
            return ""
        else:
            out.append(w)
    if any(re.search(r"(?:ید|یت)$", plain(w)) and plain(v).endswith("یم") for w, v in zip(out, words)):      # «ما رفتیم»: «شما رفتید», not «تو رفتید»
        out = ["شما" if w == "تو" else w for w in out]
    return " ".join(out) if turned else ""
