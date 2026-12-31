# -*- coding: utf-8 -*-
"""What does something told mean to the one who tells it: a loss, a nuisance, good news, something they look forward to?

Whole sentences are never listed. Words that judge («فوق‌العاده», «خراب»), events that are good or bad for anybody («نامزد»,
«تصادف») and wishes are found one by one, and the end of the Persian clause decides what becomes of them: «بد نیست» is fine,
«موفق نشدم» is not, «همچین چیز قشنگی ندیده بودم» is the highest praise. What follows «ولی» counts more than what comes before.
Several signs of both kinds without «ولی» leave the matter open, and "" then says so: no mood is better than the wrong one.
"""
import re

from .fa_text import L, plain

_B, _E = rf"(?<![{L}])", rf"(?![{L}])"
_ANY = rf"[{L}]*"


def _rx(words):
    return re.compile(rf"{_B}(?:{words})")


# ---- events and states, the gravest first: (kind, words)
_BAD = [(k, _rx(w)) for k, w in (
    ("grief", rf"فوت{_E}|درگذشت|سر ?(?:ی )?(?:خاک|مزار|قبر)|(?:مراسم )?(?:ختم|چهلم|تشییع|خاکسپاری){_ANY}|مرحوم{_ANY}|(?:دیگه|دیگر) (?:بین ما|پیشمون|پیشم|در میان ما) نیست|(?:دوست|رفیق|عزیز){_ANY} .*(?:دیگه|دیگر) نیست|از دنیا رفت|عزادار{_ANY}|جاش{_E}.* خالی"),
    ("trouble", rf"تصادف{_ANY}|دستبرد|دزدید{_ANY}|دزد{_E}|سرقت|طلاق{_ANY}|ورشکست{_ANY}|بدهکار{_ANY}|بستری|بیمارستان{_ANY}|سرطان|سکته|آتیش (?:گرفت|سوزی)|آتش سوزی|اخراج{_ANY}|بیکار شد{_ANY}|"
                rf"(?:دست|پا|سر|کمر){_ANY} (?:شکست|در ?رفت|بخیه){_ANY}|زخمی{_ANY}|دستگیر{_ANY}|مریض{_ANY}|بیمار(?:م|ه|ی|یم)?{_E}|سرماخوردگی{_ANY}|کلاهبردار{_ANY}|خیانت|زلزله|سیل{_E}|ترکم|بدبخت{_ANY}|(?:حال|اوضاع|وضع|روحیه){_ANY} (?:.* )?(?:بد{_E}|بده|خراب|داغون|افتضاح)"),
    ("nuisance", rf"خراب{_ANY}|قطع(?:ه|ی|ه?{_E}| شد)|چکه|پنچر{_ANY}|جریمه{_ANY}|گم (?:شد|کرد|کن){_ANY}|سوخت(?:ه|م|ن)?{_E}|سوزوند{_ANY}|ترکید{_ANY}|شکست(?:م|ه|ن|یم)?{_E}|شکوند{_ANY}|خش (?:افتاد|دار)|خط انداخت{_ANY}|گیر (?:کرد|افتاد){_ANY}|"
                 rf"جا (?:گذاشت|موند){_ANY}|دیر (?:کرد|رسید|شد|اومد){_ANY}|ترافیک{_ANY}|معطل{_ANY}|هنگ (?:کرد|می){_ANY}|خاموش شد|کند شده|شلوغ{_ANY}|سر ?و ?صدا{_ANY}|کثیف{_ANY}|ریخت رو{_ANY}|لکه{_ANY}|پاره{_ANY}|خیس (?:شد|آب){_ANY}|از کار افتاد{_ANY}|"
                 rf"گرون{_ANY}|کلافه{_ANY}|رو ?(?:ی )?(?:مخ|اعصاب){_ANY}|اعصاب{_ANY}|عصبانی{_ANY}|عصبانیت|لعنت{_ANY}|مزاحم{_ANY}|بوی? بد{_ANY}"),
    ("letdown", rf"افتضاح{_ANY}|مزخرف{_ANY}|بد(?:ی|تر{_ANY}|جور|ترین)?{_E}|(?:خیلی|چقدر|واقعا|چه|انقدر|اینقدر) بده{_E}|زشت{_ANY}|وحشتناک{_ANY}|ضعیف{_ANY}|چرت{_ANY}|بی ?مزه{_ANY}|بی ?کیفیت|بدمزه|ناامید{_ANY}|ناراحت{_ANY}|ناراضی{_ANY}|غمگین{_ANY}|دلخور{_ANY}|دل ?شکسته|پشیمو?ا?ن{_ANY}|خجالت{_ANY}|آبرو{_ANY}|"
                rf"حیف{_E}|کاش(?:کی)?{_E}|متاسفانه|کنسل{_ANY}|لغو{_ANY}|باخت{_ANY}|شکست خورد{_ANY}|مردود{_ANY}|رد (?:شدم|کردن){_ANY}|از دست (?:داد|رفت){_ANY}|یاد(?:ش|شو|م|شون|شان|مون){_ANY} رفت{_ANY}|فراموشم? کرد{_ANY}|دروغ{_ANY}|تهمت|قهر{_ANY}|دعوا{_ANY}|"
                rf"تنها(?:م|یم|یی){_E}|تنها (?:شد|موند){_ANY}|دلتنگ{_ANY}|غصه{_ANY}|گریه(?:م| می{_ANY}| کرد{_ANY})|سخت(?:ه|ی|م|تر{_ANY})?{_E}|مشکل{_ANY}|بدشانس{_ANY}|بیچاره|سوت و کور{_ANY}|سر جا(?:ش|م) نیست|یه جوری ?ا?م{_E}|دعوام|نگران{_ANY}|ترسید{_ANY}|می ?ترس{_ANY}|استرس{_ANY}|اضطراب{_ANY}|وحشت{_ANY}"),
    ("dislike", rf"متنفر{_ANY}|بیزار{_ANY}|بدم (?:میاد|می ?آ?ید|اومد)|(?:دیگه )?تحمل{_ANY} .*ندار{_ANY}|چندش{_ANY}|حالم (?:رو |از )?.*به ?هم"),
)]
_FINE = [(k, _rx(w)) for k, w in (
    ("joy", rf"قبول شد{_ANY}|قبولم کرد{_ANY}|استخدام{_ANY}|ترفیع{_ANY}|ارتقا{_ANY}|نامزد (?:کرد|شد){_ANY}|عقد{_E}|عروسی(?:م|مه|مون|مونه|شه|شونه)?{_E}|ازدواج (?:کرد|می ?کن(?:م|یم)|کن(?:م|یم)){_ANY}|(?:مامان|مادر|بابا|پدر|خاله|عمو|عمه|دایی) (?:.* )?(?:شد(?:م|یم)|میش(?:م|یم))|به دنیا (?:اومد|آمد|میاد){_ANY}|باردار{_ANY}|حامله{_ANY}|"
            rf"برنده{_ANY}|بردیم|برد(?:م|یم)ش?ون?{_E}|موفق{_ANY}|جایزه{_ANY}|مدال{_ANY}|رتبه{_ANY}|رکورد{_ANY}|فارغ ?التحصیل{_ANY}|منتشر شد{_ANY}|(?:مقاله|کتاب|آهنگ|داستان|کار|طرح){_ANY} .*(?:چاپ|پذیرفته|تایید|پسند){_ANY}|اولین (?:روز|حقوق|بار|قدم|کلمه){_ANY}|پیدا(?:ش|شون)? (?:شد|کردم)|خوب شد{_ANY}|بهتر شد{_ANY}|درست(?:ش)? شد|"
            rf"مرخص شد{_ANY}|آشتی{_ANY}|تموم(?:ش)? کرد(?:م|یم)|(?:بالاخره|تازه|ماشین|خونه|موتور|گوشی|لپ ?تاپ){_ANY} .*خرید(?:م|یم)(?:ش|شون)?{_E}|رویا{_ANY} .*(?:رسید|واقعی){_ANY}|به آرزو{_ANY} رسید{_ANY}|بالاخره .*یاد گرفتم|از پسش? بر ?اومد{_ANY}|رسیدم به"),
    ("eager", rf"مشتاق{_ANY}|از (?:الان|ذوق|خوشحالی|هیجان) (?:که )?(?:خواب ندارم|خوابم نمی ?بره)|بی ?صبرانه|(?:لحظه|روز|ثانیه) ?شماری|نمی ?تونم (?:صبر|منتظر){_ANY}|دل تو دلم|هیجان ?زده{_ANY}|هیجان دار{_ANY}|ذوق{_ANY}|منتظر (?:این |دیدن|سفر|دیدار){_ANY}"),
    ("delight", rf"فوق ?ا?ا?ل?عاده{_ANY}|عالی{_ANY}|محشر{_ANY}|معرکه{_ANY}|شاهکار{_ANY}|بی ?نظیر{_ANY}|قشنگ{_ANY}|زیبا{_ANY}|خوشگل{_ANY}|ناز(?:ه|ی|ن)?{_E}|خوشمزه{_ANY}|خوش ?(?:طعم|بو|رنگ|تیپ|اخلاق|برخورد|ساخت|حال|بخت|شانس){_ANY}|دوست ?داشتنی{_ANY}|دلنشین{_ANY}|جذاب{_ANY}|شگفت ?انگیز{_ANY}|"
                rf"هیجان ?انگیز{_ANY}|باحال{_ANY}|بامزه{_ANY}|خفن{_ANY}|بهشت{_ANY}|لذت{_ANY}|می ?چسب{_ANY}|چسبید|کیف (?:کرد|داد|میده){_ANY}|حال داد|خوش گذشت|افتخار{_ANY}|راضی ?ا?م{_E}|بهترین{_E}|(?:خیلی|چقدر|چه|واقعا|بسیار|خوب) .*خوب(?:ه|یه|ی|یم|م)?{_E}|خوشم اومد|عاشق(?:ش|شم|شونم|م){_E}|سرحال{_ANY}|خوشوقت{_ANY}|مهربو?ا?ن{_ANY}|آرامش{_ANY}|باصفا{_ANY}|دلچسب{_ANY}|(?:خیلی|چقدر|چه) جالب{_ANY}"),
)]
_LIKED = _rx(rf"خوشم{_E}|دوست(?:ش|شون)?{_E}|علاقه{_ANY}|حوصله{_ANY}|خوب{_ANY}|راحت{_E}|موفق{_ANY}|خوش{_E}|جالب{_E}")
# ---- the end of the clause turns it around
_NOT = re.compile(rf"{_B}(?:نیست(?:م|ی|ن|ش|یم)?|نبود(?:م|ن|ه|یم)?|نشد(?:م|ه|ن|یم)?|نداره?(?:م|یم|ن|ی)?|نداشت(?:م|ن|یم|ه)?|نکرد(?:م|ه|ن|یم)?|نمی ?(?:شه|شم|کنه|کنم|خواد|دونم|تونم|آد|یاد|اد)|نمیاد|نیومد(?:م|ه|ن)?|نگذشت|نخورد|نموند(?:ه|م)?|نرفت|نباش(?:ه|م)?){_E}")
_NEVER_SAW = re.compile(rf"(?:تا ?(?:به )?حالا|تا ?کنون|هیچ ?وقت|عمرم|زندگیم|همچین|همچی|چنین|به این|اینقدر|انقدر).*{_B}ن(?:دید|خورد|داشت|رفت|شنید|کرد){_ANY}")
_FAILED = re.compile(rf"{_B}(?:نتونست{_ANY}|نشد (?:که )?(?:برم|بریم|بیام|بگیرم|ببینم{_ANY}|برسم|بخرم|انجام)|نرسید(?:م|یم|ه)?{_E}|جواب نداد{_ANY}|قبول نکرد{_ANY}|قبول نشد{_ANY}|قبولم نکرد{_ANY}|راهم? نداد{_ANY}|گیر(?:م|مون) نیومد|موفق نشد{_ANY}|جور نشد|درست نشد|نیومد{_E}|تحویل ندادن)|باید .*{_B}(?:می ?شد|می ?کردن|می ?گفتی?|می ?رسید){_E}")
_SOOTHES = re.compile(rf"{_B}(?:نگران|ناراحت|دلخور|عصبانی) (?:نباش|نشو|نشی|نباشی){_ANY}|غصه نخور|(?:زود(?:تر)?|حتما) (?:خوب|بهتر) (?:میشی|بشی|شی)")
_HOPES = re.compile(rf"^(?:خب |منم? |فقط )*(?:امیدوار{_ANY}|ایشالا|ایشالله|ان ?شا ?ء? ?الله|انشالله|خدا کنه){_E}")
_BUT = re.compile(rf"\s(?:ولی|اما|منتها|عوضش|فقط حیف){_E}")
_CLAUSE = re.compile(r"[.!؟?؛\n…]+|،")
_SORRY = re.compile(rf"^(?:نه |اوه |آخ |وای |خیلی |واقعا )*(?:متاسف|شرمنده|ببخش|معذرت|عذر){_ANY}")
# somebody else's judgement of a thing for sale, a rule or a duty is no feeling
_IF = re.compile(rf"^(?:ممنون{_ANY}|مرسی|تشکر|سپاس{_ANY}|مگه|اگه|اگر|شاید|ممکنه|یا|هر وقت|وقتی){_E}")

KINDS = ("grief", "trouble", "nuisance", "letdown", "dislike", "relief", "joy", "eager", "delight", "hope", "soothed", "regret")
_UPSET = ("grief", "trouble", "nuisance", "letdown", "dislike")


# «متأسفم، نمی‌تونم بیام»: a refusal with regret; it needs neither comfort nor a bare nod
_REGRETS = re.compile(rf"(?:^|[.!؟] ?)(?:نه |اوه |آخ |خیلی |واقعا )*(?:متاسف(?:م|انه)|شرمنده(?:م|ام)?) [^.!؟]*(?:نمی ?(?:تون|ش|رس|خوا)|ندار|نیست|تموم|رزرو|پر (?:شد|است|ه)|نشد|نبود|دیر){_ANY}")


def _clause(p: str) -> str:
    if _REGRETS.match(p):
        return "regret"
    if _IF.match(p) or _SORRY.match(p):
        return ""
    if _SOOTHES.search(p):
        return "soothed"
    if _HOPES.match(p):
        return "hope"
    bad = next(((k, m) for k, rx in _BAD for m in [rx.search(p)] if m), None)
    fine = next(((k, m) for k, rx in _FINE for m in [rx.search(p)] if m), None)
    if _NEVER_SAW.search(p) and (fine or re.search(rf"{_B}(?:خوب|جالب|راحت){_ANY}", p)) and not bad:
        return "delight"
    if re.search(rf"{_B}(?:نه (?:خیلی|چندان|زیاد)|نه اونقدر){_E}", p):
        return ""
    if bad and re.search(rf"{_B}(?:بدون|بی|بدون هیچ) (?=$)", p[:bad[1].start()]):
        bad = None
    if fine and re.search(rf"{_B}(?:اومده|شده|آمده) بود$", p) and "خوشم" in p:
        return "letdown"                                          # «خیلی ازش خوشم اومده بود»: it is gone
    # the negation must come after the word it turns around and close to it: Persian says «خراب نشد», «استرس ندارم»
    at_end = lambda m: (n := _NOT.search(p, m.end())) and len(p[n.end():].split()) <= 1                       # noqa: E731
    turned = lambda m: bool(_NOT.search(p, m.end()) and len(p[m.end():_NOT.search(p, m.end()).start()].split()) <= 3 or _NOT.search(m.group()))      # noqa: E731
    if bad and bad[0] in ("grief", "dislike"):
        return bad[0]
    if bad and turned(bad[1]) and not re.search(rf"{_B}نمی ?[{L}]+$|هیچ ?وقت", p) and (at_end(bad[1]) or _NOT.search(bad[1].group())) and not re.search(rf"نیست$|خالی$", bad[1].group()):
        return "relief" if bad[0] in ("trouble", "nuisance", "letdown") else ""
    if fine and fine[0] != "eager" and turned(fine[1]):
        return "letdown"
    if bad and fine:
        return "joy" if fine[0] == "joy" and bad[0] == "letdown" and bad[1].start() < fine[1].start() else ""
    if bad:
        return bad[0]
    if fine:
        return fine[0]
    if _FAILED.search(p):
        return "letdown"
    liked = _LIKED.search(p)
    if liked and turned(liked):
        return "letdown" if re.match("خوب|موفق|خوش$|جالب", liked.group()) else "dislike"
    return ""


def appraise(text: str) -> str:
    """One of KINDS or "". ``text`` may have several sentences; the gravest thing said wins, then the last one."""
    if _REGRETS.search(re.sub(r"[،,]|(?<!\S)(?:ولی|اما)(?!\S)|\s+", " ", plain(text)).replace("  ", " ")):
        return "regret"
    found = []
    for part in _CLAUSE.split(plain(text)):
        pieces = [re.sub(r"\s+", " ", x).strip() for x in _BUT.split(part)]
        kinds = [_clause(x) for x in pieces if x]
        if len(kinds) > 1:                                       # «گرون بود ولی خیلی خوشگله»
            kinds = kinds[-1:]
        found += [k for k in kinds if k]
    if not found:
        return ""
    upset = [k for k in found if k in _UPSET]
    if upset and len(upset) < len(found):
        grave = [k for k in upset if k in ("grief", "trouble")]
        if grave:
            return min(grave, key=KINDS.index)
        return "" if any(k in ("joy", "delight", "eager") for k in found) else upset[0]
    return min(upset, key=KINDS.index) if upset else next((k for k in ("joy", "eager", "delight") if k in found), found[-1])


# «چه منظره‌ی قشنگی!», «چقدر خوبه که …»: admires or complains, asks nothing
_CRY = re.compile(rf"^(?:به ?به |وا+ی+ |عجب |اوه |ا+ |واقعا |ببین |خدایا )*(?:چه|عجب|چقدر|چقد){_E} (?!کار|خبر|ساعت|جوری|طوری|طور |وقت|روزی |کسی|چیز|شهر|کشور|رنگ|نوع|مدل|زبان|زبون|سالی|ماهی|عددی|شکلی|موقع|فرقی|ربطی|قدر|زمان|پول|طول)")
_ENDS = re.compile(rf"(?:ی|یه|ایه|ایی|هستی|داری|میاد|میرسی|بنظر میاد|دار(?:یم|ید|ن|ه)|اینجا|امروز|اینجاست){_E}$")


def admires(text: str) -> bool:
    return appraise(text) in ("joy", "eager", "delight")


def exclaims(text: str) -> bool:
    p = re.sub(r"\s+", " ", re.sub(r"[!\s.]+$|[،,]", " ", plain(text))).strip()
    if "؟" in text or "?" in text:
        return False
    m = _CRY.match(p)
    if not m or len(p.split()) > 12:
        return False
    rest = p[m.end():]
    judged = any(rx.search(rest) for _, rx in _BAD + _FINE) or re.search(rf"{_B}(?:خوب|جالب|عجیب|بزرگ|باهوش|زرنگ|مهربون){_ANY}", rest)
    return bool(judged and (_ENDS.search(p) or "!" in text or p.startswith(("چقدر خوبه", "چه خوب"))))
