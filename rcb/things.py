# -*- coding: utf-8 -*-
"""What somebody has, in any word order: statements, questions, corrections and deletions share one small grammar.

    اسم سگم رکسه · سگم اسمش رکسه · یه سگ دارم اسمش رکسه · رکس اسم سگمه          -> ("pet:سگ", "رکس")
    اسم سگم چی بود؟ · سگم اسمش چی بود یادته؟ · یادته اسم سگم رو؟               -> asked("سگ")

The noun is found first (a known noun with «م»/«مون»/«من», or anything after «اسم»), then every other word has to be
one that fits the form. A sentence with a word left over is not a statement of fact and is not stored.
"""
import re

from falithmv.fa_text import L, STOP, plain
from falithmv.intent import model

from .words import ALIASES, ATTRIBUTES, BELONGINGS, BRANDS, FAMILY, FRIENDS, LOOKS, NAMES, PETS

_FULL = {k: re.compile(p) for k, p in (("pet", PETS), ("relative", FAMILY + "|بچه"), ("friend", FRIENDS), ("own", f"{BELONGINGS}|{ATTRIBUTES}"))}
_WHICH = {"کوچیک": "کوچیک", "کوچک": "کوچیک", "بزرگ": "بزرگ", "وسطی": "وسطی", "دوم": "دوم", "اول": "اول", "قبلی": "قبلی", "قدیمی": "قدیمی", "جدید": "جدید", "صمیمی": "صمیمی"}
_SAID_FIRST = {"راستی", "خب", "من", "ما", "هم", "الان", "دیگه", "راستش", "واقعیتش", "که", "و", "بدون", "میدونستی", "سلام", "ببین", "آقا", "بچهها", "منم", "در", "واقع", "از", "امروز", "بعد"}
_BE = {"هست", "هستش", "است", "بود", "بوده", "گذاشتم", "گذاشتیم", "گذاشتمش", "میشه", "باشه"}
_NAME_WORDS = {"اسمش", "اسمشو", "اسمشم", "اسمشون", "نامش"}
_NO_VALUE = set("اسم اسمش اسمم سالمه سالشه چی چیه چیا کی کیه کجا کجاست چرا رو را هم این اون نیست نبود یادم یادت یادته نمیدونم مهم من تو یه یک که همه هیچی دارم داره ندارم گم مرد مرده باید".split()) | {
    "قشنگ", "خوب", "بد", "سخت", "عجیب", "باحال", "طولانی", "زیاد", "مسخره", "ساده", "کوتاه", "معمولی", "زیبا", "جالب", "خنده‌دار", "تکراری", "ندارد", "نداره", "عوض", "خاص", "بامزه", "شبیه", "مثل"}
_ASK = {"بهترین", "چنده", "چقدره", "چقدر", "چندمه", "داشت", "داره", "اسمی", "کدوم", "چی", "چیه", "چیست", "چه", "کی", "کیه", "کجاست", "یادته", "یادت", "یادتون", "هست", "میاد", "مونده", "موند", "میدونی", "بلدی", "بگو", "بگی", "گفتم", "گفته", "بودم", "بود", "چیبود", "میتونی", "میشه", "رو", "را", "دیگه",
        "راستی", "خب", "حالا", "الان", "اصلا", "که", "اگه", "ببینم", "گذاشتم", "گذاشته", "گذاشتیم", "هنوز", "بهت", "من", "بودیم", "داری", "به", "نظرت", "دقیقا", "باز", "یادم", "رفت", "رفته", "نیست", "داداش", "رفیق", "بهم", "چند", "چیز", "و", "هم", "یا", "نه", "فالیتم"}
_ASKING = {"چنده", "چقدره", "چند", "چی", "چیه", "چیست", "یادته", "یادت", "یادتون", "میدونی", "بلدی", "بگو", "بگی", "کیه", "کی"}


def known_noun(w):
    return next((k for k, rx in _FULL.items() if rx.fullmatch(w)), "")


def _bare_noun(w, after_name=False):
    """«سگم» -> «سگ», «گربم»/«گربه‌م» -> «گربه», «خرگوشمون» -> «خرگوش»; "" when nobody owns it."""
    w = w[:-1] if w.endswith("مو") else w                # «سگمو» = «سگم رو»
    for suffix in ("مون", "ام", "م"):
        stem = w[:-len(suffix)]
        if w.endswith(suffix) and len(stem) >= 2:
            for noun in (stem, stem + "ه"):
                if known_noun(noun):
                    return noun
    if after_name and len(w) >= 4:
        return next((w[:-len(s)] for s in ("مون", "هام", "م") if w.endswith(s) and len(w) - len(s) >= 2), "")
    return ""


def _owned(words):
    """(noun, start, end) of the thing somebody calls theirs."""
    for i, w in enumerate(words):
        named = i > 0 and words[i - 1] == "اسم" or i > 1 and words[i - 2:i] == ["اسم", "بهترین"]
        other = i > 1 and words[i - 2:i] == ["اون", "یکی"] or i > 0 and words[i - 1] == "دومی"
        after = words[i + 1] if i + 1 < len(words) else ""
        whole = named and not _bare_noun(w) and re.fullmatch(rf"[{L}]{{2,}}(?:مون|م)", after) and i + 2 < len(words) and w in model().vocabulary
        noun = "" if whole else _bare_noun(w, named)            # «اسم معلم ریاضیمون» is not «معلِ من»
        if noun:
            return noun + (" دیگه" if other else ""), i - (2 if other else 0), i + 1
        if (known_noun(w) or named) and len(w) >= 2:
            if after in ("من", "ما", "خودم"):
                return w, i, i + 2
            which = next((v for k, v in _WHICH.items() if after in (k + "م", k + "ترم", k + "مون")), "")
            if which:                                      # «خواهر بزرگم»
                return f"{w} {which}", i, i + 2
            if named and w != "بهترین" and re.fullmatch(rf"[{L}]{{2,}}(?:مون|م)", after) and i + 2 < len(words) and not known_noun(w + after):          # «اسم معلم ریاضیمون»
                rest = _bare_noun(after, True)
                if rest and after not in _BE and after not in _NO_VALUE:
                    return f"{w} {rest}", i, i + 2
            if after in ("دیگم", "دیگهم", "دومم", "دومیم"):
                return w + " دیگه", i, i + 2
    return None


def kind_of(noun):
    """«سگ» -> «pet:سگ», «دوست» -> «friend», «موتور» -> «own:موتور», anything else -> «thing:…»."""
    group = known_noun(noun) or known_noun(noun.split()[0])
    return group if group == "friend" else f"{group or 'thing'}:{noun}"


def kinds_for(noun):
    """Every kind a noun may be stored under, its synonyms included: «داداشم» also finds «برادرم»."""
    head, _, rest = noun.partition(" ")
    same = [f"{w} {rest}".strip() for w in next((g for g in ALIASES if head in g), (head,))]
    same.sort(key=lambda w: w != noun)
    return list(dict.fromkeys(k for w in same for k in (kind_of(w), "thing:" + w)))


def bare_value(words):
    """The name in «رکسه», «کاکل زریه», «لونا هست», «آپولوئه» without the verb that is glued to it."""
    words, spoken = list(words), False
    while len(words) > 1 and words[-1] in _BE:
        words.pop()
        spoken = True
    last = words[-1]
    if re.search(r"\d(?:ه|ست|هست)$", last):
        return " ".join(words[:-1] + [re.sub(r"\D+$", "", last)])
    if spoken or last in NAMES or last in ENDS_H or len(last) < 3:
        return " ".join(words)
    if last.endswith("ئه"):
        last = last[:-2]
    elif last.endswith("ست") and last[-3:-2] in ("ا", "آ", "ه", "و", "ی"):
        last = last[:-2]
    elif last.endswith("ه") and len(last) > 3 and not (len(last) > 4 and last in model().vocabulary and last[:-1] not in model().vocabulary and last[:-1] not in NAMES):
        last = last[:-1]
    return " ".join(words[:-1] + [last])


ENDS_H = set("پنبه شکوفه فندقه ستاره ترانه پروانه قهوه نقره دونه پسته خاله ژاله لاله تخته حلقه بنفشه پونه غنچه سایه جوجه مه سه ماه سیاه شاه کوه راه فرمانده".split())


_NUMBERS = set("یک دو سه چهار پنج شش شیش هفت هشت نه ده صفر هیچ".split())
_VERB = re.compile(r"ن?می.{2,}(?:م|ی|ه|د|ن)$")


def _value(words, limit=3):
    if not 1 <= len([w for w in words if w not in _BE]) <= limit or set(words) & _NO_VALUE:
        return ""
    v = bare_value(words)
    parts = v.split()
    if len(parts) == 1 and v in _NUMBERS:
        return ""
    if len(parts) > 1 and any(_bare_noun(w) or _bare_noun(re.sub("مم$", "م", w)) for w in parts):          # «فاطمه‌ست بابام ...»: the next thing begins here
        return ""
    if any(w in _NO_VALUE or _VERB.match(w) and w not in NAMES for w in parts) or parts[0] in STOP or not re.fullmatch(rf"[{L}a-z0-9 \-]{{2,40}}", v):
        return ""
    return v


def _proper(v):
    """Does this look like a name or a make («آپاچی»), rather than a description («خراب»)?"""
    return all(w in NAMES or w not in model().vocabulary for w in v.split()) or bool(re.search(r"[a-z0-9]", v))


def stated(p):
    """(kind, value) of one plain clause, or None."""
    words = p.split()
    while words and words[0] in _SAID_FIRST and len(words) > 2:
        words.pop(0)
    if len(words) < 2 or len(words) > 10:
        return None
    m = re.match(rf"^(?:(?:یه|یک|یدونه|دو تا|سه تا) )?(?P<k>{PETS}|{FAMILY}|{FRIENDS}|{BELONGINGS})(?P<o> دیگه| دیگهم)?(?: هم)? (?:به اسم|به نام) (?P<v>.+?) (?:هم )?(?:دارم|داریم|خریدم|گرفتم)$", " ".join(words)) or \
        re.match(rf"^(?:یه|یک|یدونه) (?P<k>{PETS}|{FAMILY}|{FRIENDS}|{BELONGINGS})(?P<o> دیگه| دیگهم)?(?: هم)? (?:دارم|داریم|خریدم|خریدیم|گرفتم|گرفتیم|آوردم|آوردیم)(?: که| و)?(?: هم)? "
                 rf"(?:به اسم|به نام|اسمش(?: رو)?|اسمشو|اسمش هم|اسمشم) (?P<v>.+)$", " ".join(words))
    if m:
        v = _value(m.group("v").split())
        return (kind_of(m.group("k") + (" دیگه" if m.group("o") else "")), v) if v else None
    m = re.match(rf"^(?P<v>[{L}a-z0-9]+(?: [{L}]+)?) صداش (?:می ?کن|می ?زن)(?:م|یم) (?P<k>\S+)$", " ".join(words)) or re.match(rf"^(?:اسم )?(?P<k>\S+?م(?:ون)?)(?:و| رو) (?:رو )?عوض(?:ش)? کرد(?:م|یم)[،, ]+(?:و )?(?:شد|گذاشت(?:م|یم)(?:ش)?|کردم(?:ش)?) (?P<v>.+)$", " ".join(words))
    if m:                                                  # «رکس صداش می‌کنیم سگمونو», «اسم سگمو عوض کردیم شد هاچی»
        noun, v = _bare_noun(re.sub("(?<=م)و$|(?<=مون)و$", "", m.group("k"))), _value(m.group("v").split())
        return (kind_of(noun), v) if noun and v else None
    if "اسم" in words[1:-1] and re.fullmatch(r".{2,}(?:مه|ممه|مونه|مست)", words[-1]) and _bare_noun(words[-1][:-1].removesuffix("س")):
        words[-1:] = [words[-1][:-1].removesuffix("س"), "هست"]                    # رکس اسم سگمه
    found = _owned(words)
    if not found:
        return None
    noun, a, b = found
    before, after = [w for w in words[:a] if w != "بهترین"], words[b:]
    if before[:1] == ["به"] and len(before) == 1 and len(after) > 1 and re.fullmatch(r"می ?گ(?:م|یم)", after[0]):          # به سگم می‌گیم رکس
        v = _value(after[1:])
        return (kind_of(noun), v) if v else None
    if after and after[0] in ("هست", "هستش", "گذاشتم", "گذاشتیم") and len(after) > 1:                    # اسم سگم هست رکس
        after = after[1:]
    if before and before[-1] == "اسم":                     # اسم سگم رکسه · رکس اسم سگم هست
        before = before[:-1]
        while after and after[0] in ("هم", "رو", "الان", "دیگه", "شد", "شده") and len(after) > 1:
            after = after[1:]
        if not before and after and noun not in ("کاربری", "پروژه", "فامیلی", "رمز"):
            v = _value(after)
            return (kind_of(noun), v) if v else None
        if before and not [w for w in after if w not in _BE]:
            v = _value(before)
            return (kind_of(noun), v) if v else None
        return None
    if before:
        return None
    while after and after[0] in ("هم", "که", "الان"):
        after = after[1:]
    if after and after[0] in _NAME_WORDS:                  # سگم اسمش رکسه
        after = after[1:]
        while after and after[0] in ("رو", "هم", "شد") and len(after) > 1:
            after = after[1:]
        v = _value(after) if after else ""
        return (kind_of(noun), v) if v else None
    if len(after) >= 3 and after[0] == "رو" and after[-2] == "صدا":             # سگم رو رکس صدا می‌کنم
        v = _value(after[1:-2])
        return (kind_of(noun), v) if v else None
    group = known_noun(noun.split()[0])
    if group == "own" and len(after) > 1 and after[0] in ("یه", "یک") and re.search(rf"(?<![{L}])(?:{BRANDS})(?![{L}])|\d", " ".join(after)):          # موتورم یه هوندا ۱۲۵ قرمزه
        v = _value(after[1:], 4)
        return (kind_of(noun), v) if v else None
    if after and (after[-1] in _BE or after[-1].endswith(("ه", "ست"))):         # موتورم آپاچیه · خواهرم مهنازه
        v = _value(after)
        if v and (group in ("relative", "friend", "pet") and v in NAMES or group == "pet" and len(v.split()) == 1 and _proper(v) and not re.fullmatch(LOOKS, v) or group == "own" and (_proper(v) or re.match(rf"(?:{BRANDS})(?![{L}])", v) or re.fullmatch(ATTRIBUTES, noun.split()[0]) and len(after) <= 3)):
            return kind_of(noun), v
    return None


def asked(p, is_question):
    """The noun of a question about something the asker has, else ""."""
    words = p.split()
    m = re.match(rf"^(?:راستی )?(?P<a>[{L}]{{3,10}}) (?P<b>[{L}]{{3,12}}?)(?:م|مون) (?:کیه|کی بود|کی بودش|اسمش چیه|اسمش چی بود)$", p)
    if m and m.group("b") in _WHICH and known_noun(m.group("a")):                          # «رفیق صمیمیم کیه؟»
        return f"{m.group('a')} {m.group('b')}"
    if m and not known_noun(m.group("a")) and m.group("a") not in STOP and not known_noun(m.group("b")):         # «معلم ریاضیمون کیه؟»
        return f"{m.group('a')} {m.group('b')}"
    found = _owned(words)
    if not found or len(words) > 12:
        return ""
    noun, a, b = found
    rest = words[:a] + words[b:]
    names = [w for w in rest if w in ("اسم", "اسمی") or w in _NAME_WORDS]
    signal = [w for w in rest if w in _ASKING]
    if not (signal or is_question and names) or [w for w in rest if w not in _ASK and w not in names]:
        return ""
    if not names and known_noun(noun.split()[0]) in ("pet", "relative", "friend") and rest in (["کیه"], ["کی", "بود"], ["کیه", "یادته"]):
        return noun
    if not names and (known_noun(noun.split()[0]) != "own" or not {"چی", "چیه", "چیست", "چنده", "چقدره", "چند", "چقدر", "چندمه"} & set(rest)):
        return ""                                          # «سگم یادته؟» is not a question about a name
    return noun


# ------------------------------------------------------------------ is it meant as a fact at all?
_UNSURE = r"فکر (?:کنم|میکنم)|فک (?:کنم|میکنم)|گمونم|گمان(?: کنم| میکنم)|شاید|احتمالا|انگار(?:ی)?|شک دارم|مطمئن نیستم|نمیدونم|ممکنه|یادم نیست"
_HEDGE = re.compile(rf"(?<![{L}])(?:{_UNSURE})(?![{L}])")
_LATER = re.compile(rf"(?<![{L}])(?:شک دارم|مطمئن نیستم)(?![{L}])")
_SUPPOSED = re.compile(rf"(?<![{L}])(?:اگه|اگر|کاش|کاشکی|فرض کن(?:ید|یم)?|فرضا|مثلا|انگار که|به قول|گفته بود(?:ن)?|میگه|میگفت|میگن|گفت|جوک|لطیفه)(?![{L}])")
_FICTION = re.compile(rf"(?<![{L}])(?:تو|توی|در|برای|واسه)(?: این| اون| یه| یک)? (?:بازی|داستان|رمان|فیلم|سریال|خواب|نمایش|فیلمنامه|قصه|رویا|انیمه|رول ?پلی)(?:م|ام|مون|ی|ه|هه|یه)?(?![{L}])|"
                      rf"(?<![{L}])(?:خواب دیدم|شخصیت (?:داستان|اصلی)|قهرمان (?:داستان|رمان|قصه)|نقش|کاراکتر(?:م|ش)?)(?![{L}])")


def meant(clause, message):
    """"" when a clause is meant as a fact, else why not: unsure | supposed."""
    p = plain(clause)
    if _FICTION.search(plain(message)):
        return "supposed"
    around = next((plain(s) for s in re.split(r"[.!؟?\n]+", message) if p and p.strip(" ،,") in plain(s)), p)
    if _SUPPOSED.search(p) or re.match(r"^(?:.{0,12} )?(?:اگه|اگر|کاش|فرض کن)(?![آ-ی])", around):
        return "supposed"
    return "unsure" if _HEDGE.search(p) or _LATER.search(plain(message)) or re.search(r"(?:فکر|فک|گمون)\S* ?\S*$", around.split(p)[0].strip(" ،,")) else ""


def without_doubt(text):
    return re.sub(r"\s+", " ", _HEDGE.sub(" ", _LATER.sub(" ", plain(text)))).replace("باشه", "هست").strip(" ،,.!")


# ------------------------------------------------------------------ «نه ببخشید، پنبه»: a new value for what was just said
_MARK = re.compile(r"^(?:(?:نه|نخیر|ببخشید|ای وای|وای|آخ|عه|چیز|(?:اسمش ?(?:رو|و)? ?)?(?:اشتباه|غلط|اشتباهی)(?: \S*?(?:گفتم|شد|کردم|نوشتم|تایپ کردم))?|منظورم|یعنی|درستش(?: اینه)?|در واقع|بابا|راستش|دیگه|الان|(?:اسمش ?(?:رو|و)? ?)?عوضش? (?:کردم|کردیم|شد))(?=[\s،,.!:]|$)[\s،,.!:]*)+")
_CUE = re.compile(r"ببخشید|اشتباه|غلط|منظورم|درستش|عوض")
_NOT = [re.compile(p) for p in (rf"^(?:.*? )?(?P<old>[{L}a-z0-9]{{2,15}}) نیست[،,.!\s]+(?:بلکه |در واقع )?(?P<new>.{{2,30}})$", rf"^(?P<new>.{{2,30}}?)[،,\s]+نه (?P<old>[{L}a-z0-9]{{2,15}})$")]
_NOT_FIX = set("بابا ممنون مرسی نمیخوام بیخیال ولش گفتم میخوام اصلا فعلا واقعا همون درست درسته نبود اینطور جدی خوبم خوبه خوب هیچی باشه آره اره بله عزیزم داداش رفیق دیگه الان فردا شوخی کردم سگ گربه دروغ الکی معلومه ناراحت خسته بد".split())


def fixed(text, kind, old=""):
    """The new value for a fact of ``kind`` that was told or read out just before; "" when the message is about something else."""
    p = re.sub(r"\s+", " ", plain(text)).strip(" .،,!")
    if "؟" in text or len(p.split()) > 9:
        return ""
    for rx in _NOT:
        m = rx.match(p)
        if m and old and plain(m.group("old")).replace(" ", "") == plain(old).replace(" ", ""):
            return _fix_value(m.group("new"), kind, True)
    rest = _MARK.sub("", p)
    named = re.match(r"^(?:اسمش(?: رو)?|اسمشو|شد|گذاشتم(?:ش)?|کردمش) (?=\S)", rest)
    if rest == p and not named:
        return ""
    return _fix_value(rest, kind, bool(named or _CUE.search(p) or re.search(r" (?:بود|هست|درسته)$", p)))


def _fix_value(rest, kind, certain):
    rest = re.sub(r"^(?:(?:اسمش(?: رو)?|اسمشو|شد|گذاشتم(?:ش)?|تو|توی|از|میشه|همون) )+(?=\S)", "", rest.strip(" ،,.!"))
    rest = re.sub(r" (?:درسته|درستشه|هستم|زندگی میکنم|گذاشتم|گذاشتیم)$", "", rest)
    if kind in ("age",) or kind.startswith("pet_age"):
        m = re.match(r"^(\d{1,2})(?: ?(سال|ماه))?(?:مه|شه|ه|م)?$", rest)
        return (m.group(1) + (f" {m.group(2) or 'سال'}" if kind != "age" else "")) if m else ""
    v = _value(rest.split())
    if not v or set(v.split()) & _NOT_FIX or re.search(r"(?:م|ی)$", rest) and not certain and v not in NAMES:
        return ""
    return v if certain or v in NAMES or _proper(v) or kind in ("city", "job") and len(rest.split()) == 1 else ""


# ------------------------------------------------------------------ «دیگه لازم نیست اسم سگم یادت بمونه»
_DROP = re.compile(rf"(?<![{L}])(?:(?:فراموش|پاک|حذف)(?:ش)? (?:کن|کنی|بکن|بشه)|(?:یادت|یادتون) (?:بره|نمونه|نباشه|نگه ندار)|از (?:یاد|ذهن|حافظه ?)ت (?:ببر|بره|پاکش? کن|حذفش? کن|بندازش? بیرون)|نگهش? ندار|"
                   rf"(?:لازم نیست|نمیخوام|نمیخواد|نیازی نیست)(?=.*(?:یادت|بدونی|نگه))|(?<=نیست ).*?بدونی)(?![{L}])")
_DROP_REST = re.compile(rf"(?<![{L}])(?:دیگه|لطفا|لطفاً|لازم نیست|نمیخوام|نمیخواد|نیازی نیست|یادت|بمونه|باشه|بدونی|نگه|داری|رو|را|که|هم|بیزحمت|میشه|از حافظه ?ت|از ذهنت|اینکه|این|پاک|کن|فراموش|حذف|من|الان|راستی|برو|خب|کنی|بره|حافظت|از)(?![{L}])")
KIND_WORDS = [(kinds, re.compile(p)) for kinds, p in (
    (("workplace",), r"محل کار(?:م| من)|کجا کار میکنم"), (("city",), r"شهر(?:م| من)|محل زندگی(?:م| من)|کجا زندگی میکنم|کجا میشینم|اهل کجام"), (("job",), r"شغل(?:م| من)|^کارم$|چیکاره ?ا?م"),
    (("age",), r"^سن(?:م| من)$|چند سالمه"), (("birthday",), r"تولد(?:م| من)"), (("goal",), r"هدف(?:م| من)|آرزو(?:م| من)"), (("hobby",), r"سرگرمی(?:م| من)|تفریح(?:م| من)"),
    (("like", "dislike", "favorite:"), r"علاقه ?(?:ها)?(?:م|ام| من)|سلیقه ?(?:م| من)"), (("name",), r"^(?:اسم(?:م| من)|نام(?:م| من))$"), (("note",), r"یادداشت(?:م|ام|هام)?"))]


def dropped(p):
    """What should be forgotten: None when nobody asks for that, else the words that say what («» = the thing just talked about)."""
    if "؟" in p or not _DROP.search(p):
        return None
    return re.sub(r"\s+", " ", _DROP_REST.sub(" ", _DROP.sub(" ", p))).strip()


def drop_kinds(rest):
    """Kinds named by the rest of a request to forget; [] when it names nothing personal."""
    rest = re.sub(rf"(?<=[{L}]م)و(?![{L}])", "", rest)                     # «سنمو» = «سنم رو»
    for kinds, rx in KIND_WORDS:
        if rx.search(rest):
            return list(kinds)
    words = rest.split()
    words = [re.sub("(?<=م)و$", "", w) for w in words]
    found = _owned(words)
    if not found or [w for w in words[:found[1]] + words[found[2]:] if w not in ("اسم", "اسمش", "سن", "سنش", "مورد", "علاقه")]:
        m = re.match(rf"^(?P<k>[{L}]{{2,12}}) (?:مورد علاقه|محبوب)(?:م|ام| من)$", rest)
        return ["favorite:" + m.group("k")] if m else []
    noun = found[0]
    return kinds_for(noun) + ["pet_age:" + noun, "favorite:" + noun]


def told_next(p):
    """«گربم پیشی» right after «اسم سگم رکسه»: the word «اسم» still counts."""
    words = [w for w in p.split() if w not in ("هم", "و", "اسم")]
    found = _owned(words)
    if not found or found[1] != 0:
        return None
    v = _value(words[found[2]:])
    return (kind_of(found[0]), v) if v and not re.fullmatch(LOOKS, v) and (_proper(v) or v in NAMES) else None
