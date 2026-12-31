# -*- coding: utf-8 -*-
"""درک متن فارسی: نرمال‌سازی، تبدیل محاوره به رسمی، توکن، ریشه‌یابی سبک، سلام و ..."""
import re
import unicodedata

ZWNJ = "\u200c"
L = r"\u0621-\u063A\u0641-\u064A\u067E\u0686\u0698\u06A9\u06AF\u06CC"   # حروف فارسی/عربی

_TRANS = {ord("ي"): "ی", ord("ك"): "ک", ord("ۀ"): "ه", ord("ة"): "ه",
          ord("أ"): "ا", ord("إ"): "ا", ord("ٱ"): "ا", ord("ى"): "ی"}
_TRANS.update({ord(c): str(i) for i, c in enumerate("۰۱۲۳۴۵۶۷۸۹")})
_TRANS.update({ord(c): str(i) for i, c in enumerate("٠١٢٣٤٥٦٧٨٩")})
_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_MARKS = re.compile("[\u064B-\u065F\u0670\u0640]")
_REPEAT = re.compile(rf"([{L}])\1{{2,}}")
_TOKEN = re.compile(rf"[{L}{ZWNJ}]+|[A-Za-z]+|\d+(?:[.,]\d+)?|\s+|.", re.S)
_WORD = re.compile(rf"[{L}{ZWNJ}]+|[A-Za-z][A-Za-z0-9]*|\d+")


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text or "")
    t = t.translate(_TRANS)
    t = _MARKS.sub("", t)
    t = t.replace("?", "؟")
    t = _REPEAT.sub(r"\1", t)                 # سلاااام -> سلام
    t = re.sub(r"\s*\u200c\s*", ZWNJ, t)
    t = re.sub(r"[ \t\r\f\v\u00a0]+", " ", t)
    return t.strip()


def to_fa_digits(s: str) -> str:
    return s.translate(_FA_DIGITS)


# ---------------------------------------------------------------- محاوره -> رسمی
COLLOQUIAL = {
    "چیه": "چیست", "کیه": "کیست", "کجاس": "کجاست", "کجایه": "کجاست",
    "چطوره": "چطور است", "چطوریه": "چطور است", "چنده": "چند است",
    "چندمه": "چندم است", "چقدره": "چقدر است", "چیکار": "چه‌کار",
    "چی": "چه", "چیا": "چه چیزهایی", "کیا": "چه کسانی",
    "میشه": "می‌شود", "نمیشه": "نمی‌شود", "میخوام": "می‌خواهم", "نمیخوام": "نمی‌خواهم",
    "میخوای": "می‌خواهی", "میخواستم": "می‌خواستم", "میدونی": "می‌دانی",
    "میدونم": "می‌دانم", "نمیدونم": "نمی‌دانم", "میتونی": "می‌توانی",
    "میتونم": "می‌توانم", "نمیتونم": "نمی‌توانم", "میتونید": "می‌توانید",
    "میکنی": "می‌کنی", "میکنه": "می‌کند", "میکنید": "می‌کنید", "میگن": "می‌گویند",
    "میگه": "می‌گوید", "میگی": "می‌گویی", "بگید": "بگویید", "بزار": "بگذار",
    "بذار": "بگذار", "اون": "آن", "اونجا": "آنجا", "اونا": "آنها", "اینجوری": "این‌طور",
    "اونجوری": "آن‌طور", "واسه": "برای", "برا": "برای", "رو": "را", "دیگه": "دیگر",
    "هستش": "است", "خوبه": "خوب است", "اینه": "این است", "اونه": "آن است",
    "بدونم": "بدانم", "بدونی": "بدانی", "تهرون": "تهران",
    "اصفهون": "اصفهان", "ایرون": "ایران", "بارون": "باران",
    "میاد": "می‌آید", "نمیاد": "نمی‌آید",
    "کجان": "کجا هستند", "چجوریه": "چطور است", "چجوری": "چطور",
    "چیه؟": "چیست", "کدومه": "کدام است", "کدوم": "کدام", "چن": "چند", "چندتا": "چند تا", "چقد": "چقدر", "چقده": "چقدر است",
    "شهره": "شهر است", "روزیه": "روزی است", "درجهس": "درجه است", "درجهست": "درجه است", "داره": "دارد", "دارن": "دارند",
    "میشن": "می‌شوند", "هواش": "هوایش", "بهش": "به آن", "میزنن": "می‌زنند", "میدن": "می‌دهند", "توی": "در",
    "منو": "من را", "تورو": "تو را", "ازش": "از آن", "باهاش": "با آن",
}
_COL = {k.replace(ZWNJ, ""): v for k, v in COLLOQUIAL.items()}


def formalize(text: str) -> str:
    out = []
    for m in _TOKEN.finditer(text):
        tok = m.group(0)
        out.append(_COL.get(tok.replace(ZWNJ, ""), tok))
    return re.sub(r"\s+", " ", "".join(out)).strip()


def plain(text: str) -> str:
    """نسخه‌ی تطبیق: نرمال، بدون نیم‌فاصله، «می رم» و «می‌رم» هر دو «میرم»."""
    t = normalize(text).replace(ZWNJ, "").replace("ؤ", "و").lower()
    return re.sub(rf"(?<![{L}])(ن?می) (?=[{L}])", r"\1", t)


# واژه‌های راه‌انداز؛ غلطِ تایپیِ یک‌حرفی در همین‌ها اصلاح می‌شود، نه در کلِ متن
TRIGGERS = ("پایتخت", "جمعیت", "مساحت", "ساعت", "تاریخ", "امروز", "معرفی", "پیشنهاد", "ضربدر", "تقسیم",
            "کجاست", "فرانسه", "آلمان", "ایتالیا", "اسپانیا", "ترکیه", "روسیه", "برزیل", "انگلیس", "کانادا")
_KNOWN = {"سعادت", "ساعته", "ساعتی", "معرف", "تقسیمات", "جمعیتی", "تاریخی", "امروزه", "روسی", "ترکی", "ساخت", "سابت", "اسپانیایی"}


def _near(a: str, b: str) -> bool:
    """فاصله‌ی ویرایشِ حداکثر یک (حذف، درج، جایگزینی یا جابه‌جاییِ دو حرفِ کنار هم)."""
    if a == b or abs(len(a) - len(b)) > 1:
        return False
    i = 0
    while i < min(len(a), len(b)) and a[i] == b[i]:
        i += 1
    return (a[i + 1:] == b[i:] or a[i:] == b[i + 1:] or a[i + 1:] == b[i + 1:]
            or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:]))


def fix_typos(text: str, known=frozenset()) -> str:
    """``known``: واژه‌هایی که درست‌اند هرچند به یک راه‌انداز شبیه باشند («سرعت» غلطِ «ساعت» نیست)."""
    def fix(m):
        w = m.group()
        bare = w.replace(ZWNJ, "")
        if len(bare) < 4 or bare in _KNOWN or bare in known or bare in TRIGGERS or bare in _COL or bare in _STOP_FLAT:
            return w
        # صرفِ درستِ همان واژه («ساعتت»، «جمعیتش») غلط نیست
        if any(bare.startswith(t) for t in TRIGGERS):
            return w
        hits = [t for t in TRIGGERS if len(t) >= 4 and _near(bare, t)]
        return hits[0] if len(hits) == 1 else w
    return re.sub(rf"[{L}{ZWNJ}]+", fix, text)


_GLUED = re.compile(rf"(?<![{L}{ZWNJ}])([{L}]{{2,}}?)(چطوره|چطور|چنده|چیه|چیست|کجاست|کیه|چقدره|چندمه)(?=[؟!\s]|$)")
_SHORT = set("هوا حال اسم وضع دما قیمت نرخ سن این اون دلار طلا سکه عید".split())
_BORROWED = {"movie": "فیلم", "film": "فیلم", "suggest": "پیشنهاد", "recommend": "پیشنهاد", "song": "آهنگ", "music": "آهنگ", "book": "کتاب", "game": "بازی", "weather": "هوا", "joke": "جوک", "time": "ساعت", "food": "غذا"}


# the first letter of these is typed without its madd more often than not
_MADD = re.compile(rf"(?<![{L}{ZWNJ}])ا(?!قامت|دمین|مارات|دما)(?=(?:سمون|سمان|هنگ|درس|ینده|مار|زاد|لمان|شپز|موزش|خرین|دم|قا|فتاب|تیش|رامش|شنا|سیا|مریکا|سون|بان|ذر)(?:[{L}{ZWNJ}]{{0,4}})(?![{L}{ZWNJ}])|(?:ره|ب|خر)(?![{L}{ZWNJ}]))")
_ADDRESSED = "داداش|حاجی|داش|دادا|رفیق|عزیزم|مشتی|گلم|آبجی|جیگر"


def unglue(text: str, known) -> str:
    """«هواچطوره», «سعت چندع», «یه movie خوب suggest کن»: words run together, slipped on the keyboard, or borrowed for the moment."""
    text = _MADD.sub("آ", text)
    text = re.sub(rf"(?<![{L}{ZWNJ}])چن(?![{L}{ZWNJ}])", "چند", text)
    # «هواا چطورهه»: the last letter was held too long
    text = re.sub(rf"(?<![{L}{ZWNJ}])([{L}]*([{L}]))\2+(?![{L}{ZWNJ}])", lambda m: m.group(1) if m.group() not in known and (m.group(1) in known or m.group(1) in _COL) else m.group(), text)
    text = _GLUED.sub(lambda m: f"{m.group(1)} {m.group(2)}" if m.group() not in known and (m.group(1) in known or m.group(1) in _SHORT) else m.group(), text)
    text = re.sub(rf"(?<![{L}{ZWNJ}])([{L}]{{2,}})[عغ](?![{L}{ZWNJ}])", lambda m: m.group(1) + "ه" if m.group() not in known and m.group(1) + "ه" in _COL else m.group(), text)
    if len(re.findall(rf"[{L}]{{2,}}", text)) >= 2:
        text = re.sub(r"(?<![A-Za-z./@#])([A-Za-z]{4,9})(?![A-Za-z./@])", lambda m: _BORROWED.get(m.group(1).lower(), m.group()), text)
    return re.sub(r"(?<!\S)(?:سعت|ساهت|ساغت|سات|ساعتت?)(?= ?(?:چند|چنده|چن)(?!\S))", "ساعت", text)


def attach_is(text: str, known) -> str:
    """«شنبس»، «خستس»، «خوبس»: «سِ» محاوره‌ایِ «است» که به واژه چسبیده و «ه»ی آن را خورده است."""
    text = re.sub(r"(?<!\S)س(?= ?چند)", "ساعت", text)           # the usual one-letter abbreviation

    def fix(m):
        w = m.group().replace(ZWNJ, "")
        return w[:-1] + "ه" if w not in known and w not in _COL and w[:-1] + "ه" in known else m.group()
    return re.sub(rf"(?<![{L}{ZWNJ}])[{L}{ZWNJ}]{{3,}}س(?![{L}{ZWNJ}])", fix, text)


def flat(text: str) -> str:
    """بدون نیم‌فاصله؛ برای regex ساده."""
    return text.replace(ZWNJ, "")


# ---------------------------------------------------------------- توکن و کلمات
STOP = set("""و در به از که این آن را با برای تا هم یا اما اگر هر چه چیست کیست کجاست
کجا کی کدام چند چقدر چگونه چطور چرا آیا است هست بود شد شود می‌شود نمی‌شود می نمی هستند هستم
هستی باشد بر نیز یک من تو او ما شما آنها بگو بگویید بده بدهید لطفا لطفاً ببخشید سلام درباره
مورد توضیح چیزی کسی ممنون مرسی سپاس تشکر راستی خب خوب می‌خواهم می‌دانی می‌دانم بدانم
بگذار می‌توانی می‌توانید هستید کنم کنی کنید بفرمایید بفرما اکنون الان""".split())
_STOP_FLAT = {s.replace(ZWNJ, "") for s in STOP}


def tokens(text: str):
    return [t.strip(ZWNJ) for t in _WORD.findall(text) if t.strip(ZWNJ)]


def stem(tok: str) -> str:
    t = tok.replace(ZWNJ, "")
    for suf in ("هایی", "های", "ها"):
        if t.endswith(suf) and len(t) - len(suf) >= 2:
            return t[:-len(suf)]
    # «ایران/تهران/پایان» نباید «ایر/تهر/پای» شوند: فقط پسوند «ان» اگر بعد از حرف کوتاهِ «ا» نیامده باشد
    if len(t) >= 6 and t.endswith("ان") and t[-3] != "ا":
        return t[:-2]
    if len(t) >= 4 and t.endswith(("ای", "وی")):
        return t[:-1]
    return t


def terms(text: str):
    """کلمات معنادار به ترتیب اصلی (بدون ریشه‌یابی)."""
    return [t for t in tokens(text) if t.replace(ZWNJ, "") not in _STOP_FLAT and len(t) > 1]


def keywords(text: str):
    seen, out = set(), []
    for t in terms(text):
        s = stem(t)
        if s not in seen:
            seen.add(s)
            out.append(s)
    return out


def tokset(text: str):
    return {stem(t) for t in tokens(text)}


def persian_ratio(text: str) -> float:
    letters = re.findall(r"[A-Za-z" + L + "]", text)
    if not letters:
        return 0.0
    fa = re.findall(rf"[{L}]", text)
    return len(fa) / len(letters)


# ---------------------------------------------------------------- جمله‌ها
def split_sentences(text: str):
    parts = re.split(r"(?<=[.؟!؛])\s+|\n+", text or "")
    return [p.strip() for p in parts if p and p.strip()]


def clean_sentence(s: str) -> str:
    s = re.sub(r"\[[^\]]{1,25}\]", "", s)
    s = re.sub(r"\([A-Za-z0-9 ,.\-–:;'\"/]*\)", "", s)
    s = re.sub(r"\s+([،.؟!])", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


# ---------------------------------------------------------------- گزاره / فهرست
# جمله‌ی «شبیه جواب» باید گزاره داشته باشد؛ «استان‌های فرانسه» گزاره نیست
_ANS_CLAIM = re.compile(r"است(?:\s|[.،؟!؛]|$)|می‌باشد|میباشد|\bبود\b|بوده|"
                        r"هست(?:\s|[.،؟!؛]|$)|\bشد\b|\bدارد\b|شود|واقع|به‌شمار|شناخته|دارای")
_LISTY = re.compile(r"^(?:\s*(?:\d+|[•\-–*])[\).\:\-]|\s*[-–—])")
# پانویس/منو/تیتر: نه متنِ یک گزاره (نشانه‌های [۱۲] را قبلاً clean_sentence برداشته)
_NOISE = re.compile(r"مقالهٔ اصلی|ویرایش\s*$|رجوع به|منبع:|خبر فوری|ادامهٔ مطلب|"
                    r"ادامه مطلب|کلیک کنید|نظر بدهید|°|′|″")


def has_claim(text: str) -> bool:
    """آیا متن یک گزاره (فعل/نسبت) دارد؟"""
    return bool(_ANS_CLAIM.search(text or ""))


def is_listy(text: str) -> bool:
    """متن‌های فهرستی/جدولی/سرعنوانی/تو در تو که جوابِ یک پرسش نیستند."""
    t = (text or "").strip()
    if len(t) < 15:
        return True
    if t.count("،") >= 3 or t.count("؛") >= 2 or t.count("|") >= 2:
        return True
    if _LISTY.search(t):
        return True
    # خطِ فهرستِ مطالب / راهنمای صفحه: بلند و بدون نقطه‌ی پایانِ جمله
    if len(t) > 160 and not re.search(r"[.؟!]\s*$", t):
        return True
    # «اسم، اسم، اسم» بدون هیچ گزاره‌ای = سطرِ فهرست
    if t.count("،") >= 1 and not has_claim(t):
        return True
    # پانویس وکیپدیا، منو و تیترِ خبری
    if _NOISE.search(t):
        return True
    return False


# ---------------------------------------------------------------- سلام و بخش‌بندی
_OPEN = re.compile(
    r"^\s*((?:سلام(?:\s*علیکم)?|درود|هلو|hi|hello|صبح\s*بخیر|ظهر\s*بخیر|عصر\s*بخیر|شب\s*بخیر|"
    r"وقت\s*بخیر|روز\s*بخیر)(?:\s*(?:و\s*)?(?:وقت|صبح|ظهر|عصر|شب|روز)\s*بخیر)?)(?:[\s،,!.:؛\-]+|$)",
    re.I)


def greeting_reply(g: str) -> str:
    g = flat(g).strip().lower()
    if "علیکم" in g:
        return "سلام علیکم!"
    if g.startswith(("سلام", "hi", "hello", "هلو")):
        return "سلام!"
    for key in ("صبح", "ظهر", "عصر", "شب", "وقت", "روز"):
        if g.startswith(key):
            return f"{key} بخیر!"
    return "درود!"


def split_greeting(text: str):
    """(سلام یا None، بقیه‌ی متن)"""
    m = _OPEN.match(text)
    if not m:
        return None, text
    return m.group(1), text[m.end():].strip()
