# -*- coding: utf-8 -*-
"""What somebody wants with a sentence that asks for no fact: to open a story, to be kept company, to say that they arrived.

``appraisal`` says how something feels and ``remark`` what kind of event it was. This says what the sentence is *for*. It is
found in the grammar and not in the subject: who is to speak next («یه چیزی بگم؟»: they do), whether the thing has happened at all
(«شاید اخراجم کنن»: not yet), whether it begins or ends. The subject, whatever it is, plays no part.

    purpose(text) -> one of PURPOSES or ""
"""
import re

from .appraisal import appraise
from .fa_text import L, plain

PURPOSES = ("opens", "opens_good", "opens_bad", "company", "topic", "informs", "feared", "begins", "scored_high", "scored_low", "longs", "shrug")
_B, _E = rf"(?<![{L}])", rf"(?![{L}])"
_THING = r"(?:چیز(?:ی|ایی|هایی)?|اتفاق(?:ی|ات)?|ماجرا(?:یی)?|خاطره(?: ?ای)?|قضیه(?: ?ای)?|داستان(?:ی)?|خبر(?:ی)?|موضوع(?:ی)?|حرف(?:ی)?)"
_TELL = r"(?:بگم|بگویم|تعریف کنم|بهت بگم|بهتون بگم|برات بگم|برات تعریف کنم|برات تعریف می ?کنم|نشونت بدم)"
# they will speak next: the offer to tell, or a happening that is named without saying what it was
_OPENS = re.compile(rf"^(?:خب |راستی |ببین |بچه ها |می ?دونی |امروز |دیروز |دیشب |الان )*(?:(?:می ?خوا(?:م|ستم)|بذار|بزار|بگذار|میشه|می ?تونم|اجازه هست|باید) )?(?:یه|یک|چند ?تا|ی) {_THING}(?: \S+)?(?: (?:رو|را|هست|بود))*(?: که)?(?: (?:بهت|برات|بهتون|باید))* {_TELL}$"
                    rf"|^(?:راستی |وای |امروز |دیروز |دیشب |الان |صبح )*(?:یه|یک) (?:چیز|اتفاق|ماجرا(?:ی)?|قضیه(?: ی)?|صحنه(?: ی)?)(?: خیلی)? ?[{L}]+ (?:افتاد|شد|دیدم|شنیدم|پیش اومد|برام (?:افتاد|پیش اومد))$"
                    rf"|^(?:راستی |وای )*(?:نمی ?دونی|باورت نمیشه|حدس بزن)(?: امروز| دیروز| دیشب)?(?: برام| واسم)? (?:چی|چه اتفاقی) (?:شد|شده|دیدم|شنیدم|افتاد|افتاده)$")
_NEWS = re.compile(rf"^(?:راستی |وای |بچه ها |سلام |من )*(?:یه |یک )?خبر(?:ای|های)? (?:خیلی )?(?P<k>خوب|بد|عالی|ناراحت ?کننده|جدید|مهم)(?:ی)?(?: (?:دارم|براتون دارم|برات دارم|شنیدم|رسید|بهم دادن))?$")
_COMPANY = re.compile(rf"(?:^| )(?:باهام|با من) (?:یه ?کم |یکم |کمی )?(?:حرف|صحبت|گپ|چت) (?:بزن(?:ی|ید)?|می ?زنی|کن(?:ی|ید)?|می ?کنی)$|^(?:کسی|یکی) (?:هست )?(?:باهام|با من) (?:حرف|گپ) بزنه$|^(?:بیا )?(?:یه ?کم |یکم )?(?:حرف|گپ) بزنیم$|^(?:دلم )?(?:می ?خوام|میخواد) (?:فقط )?(?:با یکی|با کسی|باهات) حرف بزنم$")
_TOPIC = re.compile(rf"^(?:خب |راستی |حالا |بیا |بیاید |بیاین |میشه |می ?تونیم )*(?:درباره(?: ی)?|راجع به|در مورد|از) (?P<x>(?!این |اون |چی |چه )[{L}]+(?: [{L}]+){{0,3}}) (?:حرف|گپ|صحبت) (?:بزنیم|کنیم|بکنیم)$")
_INFORMS = re.compile(rf"^(?:فقط |خواستم |می ?خواستم |همین ?جوری )+(?:بگم|خبر بدم|بدونی|بدونید) ?(?:که )?(?P<x>.*)$")
_NOT_YET = re.compile(rf"{_B}(?:شاید|ممکنه|احتمالا|احتمال داره|نکنه|می ?ترسم|قراره){_E}(?P<x>.+)$")
_BEGINS = re.compile(rf"^(?:من |منم |امروز |از امروز |الان |تازه |جدیدا |چند وقته |دارم )*(?:دارم .{{2,40}} یاد می ?گیرم|(?:تازه |امروز |از \S+ )?(?:شروع کردم|شروع کردیم)(?: به)? .{{2,40}}|.{{2,40}} (?:رو |را )?(?:تازه )?شروع کردم|.{{2,40}} ثبت ?نام کردم)$")
_OVER = re.compile(rf"{_B}(?:دعوا|گریه|جر و بحث|غر|دوباره سیگار){_E}")
_SCORE = re.compile(rf"(?:^| )(?:نمره|معدل)[{L}]* (?:.{{0,20}} )?(?P<n>\d{{1,2}}(?:\.\d+)?|بیست|نوزده|هجده|هیجده|هفده|شانزده|شونزده|پانزده|پونزده|ده|نه|هشت|هفت|شش|شیش|پنج|چهار|سه|دو|یک|صفر)(?: (?:شد|شدم|گرفتم|بود|اومد))?$"
                    rf"|(?:^| )(?:نمره|معدل)[{L}]* .*{_B}(?:شد|شدم|گرفتم) (?P<m>\d{{1,2}}|بیست|نوزده|هجده|هیجده|هفده|شانزده|شونزده|پانزده|پونزده|ده|نه|هشت|هفت|شش|شیش|پنج|چهار|سه|دو|یک|صفر)$"
                    rf"|(?:^| )(?P<k>\d{{1,2}}|بیست|نوزده|هجده|هیجده|هفده|نه|هشت|هفت|شش|پنج) (?:شدم|گرفتم) (?:تو |از )?(?:امتحان|درس|ریاضی|فیزیک|شیمی){_E}")
_MARKS = dict(zip("بیست نوزده هجده هیجده هفده شانزده شونزده پانزده پونزده ده نه هشت هفت شش شیش پنج چهار سه دو یک صفر".split(), (20, 19, 18, 18, 17, 16, 16, 15, 15, 10, 9, 8, 7, 6, 6, 5, 4, 3, 2, 1, 0)))
_LONGS = re.compile(rf"(?:^| )دلم (?:خیلی |واقعا |بدجور )*(?:برای|واسه|هوای) (?!تو |شما ).{{2,30}}(?:(?:خیلی|بدجور|واقعا) )?(?:تنگ|کرده|تنگه)")
_SHRUG = re.compile(r"^(?:نمی ?دونم |والا |خب )*چی بگم(?: والا| دیگه| آخه)*$")


def purpose(text):
    p = re.sub(r"\s+", " ", re.sub(r"[!！.…،,؛؟?]+", " ", plain(text))).strip()
    if not p or len(p.split()) > 16:
        return ""
    m = _NEWS.match(p)
    if m:
        return {"خوب": "opens_good", "عالی": "opens_good", "بد": "opens_bad", "ناراحت کننده": "opens_bad", "ناراحتکننده": "opens_bad"}.get(m.group("k"), "opens")
    for key, rx in (("opens", _OPENS), ("company", _COMPANY), ("topic", _TOPIC), ("longs", _LONGS), ("shrug", _SHRUG)):
        if rx.search(p):
            return key
    m = _INFORMS.match(p)
    if m and appraise(m.group("x")) == "":
        return "informs"
    m = _SCORE.search(p)
    if m:
        n = next(x for x in m.groups() if x)
        n = _MARKS[n] if n in _MARKS else float(n)
        return "scored_high" if 17 <= n <= 20 else "scored_low" if n < 10 else ""
    m = _NOT_YET.search(p)
    if m and appraise(m.group("x")) in ("grief", "trouble", "letdown"):
        return "feared"
    if _BEGINS.match(p) and not _OVER.search(p) and appraise(p) not in ("grief", "trouble", "nuisance", "letdown", "dislike"):
        return "begins"
    return ""


def topic_of(text):
    m = _TOPIC.match(re.sub(r"[!؟?.،]+", " ", plain(text)).strip())
    return m.group("x") if m else ""
