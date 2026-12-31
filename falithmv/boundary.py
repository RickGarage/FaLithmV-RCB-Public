# -*- coding: utf-8 -*-
"""Where does one wish end and the next begin, when no «؟», full stop or new line says so?

A small linear model looks at the words on both sides of a gap, at what joins them (a comma, «و», «بعد», nothing)
and at what the intent model reads on each side. It is trained by ``training.train_intent`` on joined training
sentences, so it learns general signs (a finished question, a verb at the end) instead of a list of phrases.
"""
import re
import zlib

from .fa_text import plain
from .intent import evidence, model

BUCKETS = 1 << 13
WINDOW = 6                             # words of the right side that are looked at
CUT = 1.0                              # log-odds needed to cut at a comma, «و», «بعد» (0 when the two sides are clearly different wishes)
CUT_BARE = 3.0                         # the same where nothing but a space joins the words: a cut inside a phrase is worse than a missed one
SURE = 0.5                             # both sides of a bare cut must be a clear wish of their own
CUT_APART = 0.7                        # ... unless the two sides are clearly two different wishes: «خیلی خستم یه آهنگ بده»
CLEAR = 0.75
NO_WISH, SHORT = 4.0, 14                 # added to all three in a short piece that asks for nothing: a remark in two halves gets two odd replies
HINT = -3.0                            # below this the words alone rule a cut out and the intents are not computed
_GAP = re.compile(r"\s*[،,]\s*(?:(?:و|بعدش?|راستی)\s+)?|\s+(?:و|بعدش?|راستی|و بعدش?)(?!\s+از\s)\s+|\s+")
_NUM = re.compile(r"\d+")
_NUMBER = re.compile(r"(?:\d+|یک|دو|سه|چهار|پنج|شش|شیش|هفت|هشت|نه|ده|یازده|دوازده|سیزده|چهارده|پانزده|پونزده|شانزده|شونزده|هفده|هیفده|هجده|هیجده|نوزده|"
                     r"بیست|سی|چهل|پنجاه|شصت|هفتاد|هشتاد|نود|[آ-ی]*صد|هزار|میلیون|میلیارد|[آ-ی]+وم|سوم|(?:یک|چهار|پنج|شش|شیش|هفت|هشت|نه|ده)م)$")
_OTHERWISE = re.compile(r"^(?:یه|یک) (?:چیز|جور|حال|عالم|دنیا)[آ-ی]? (?:و حال )?(?:دیگست|دیگه ?ا?ست|دیگه ای|دیگه داره|دیگری)")
_WISH = re.compile(r"؟|(?<![آ-ی])(?:چی|چیه|چیست|چه|کی|کیه|کجا|کجاست|چرا|چطور|چطوره|چطوری|چجوری|چند|چنده|چندمه|چقدر|چقدره|کدوم|آیا|یعنی|معنی|بگو|بده|کن|بزن|بخون|بساز|تعریف|هوا|هوای|ساعت|پایتخت|سلام|جوک)(?![آ-ی])")
# «تاریخ بیست و هشت اسفند | یک قرار بساز»: when it should happen, not a wish of its own
_WHEN = re.compile(r"^(?:(?:تاریخ|روز|برای|واسه|در|ساعت|امروز|فردا|پس ?فردا|امشب|صبح|ظهر|عصر|شب|هفته|ماه|بعد|دیگه|آینده|و|0|یک|دو|سه|چهار|پنج|شش|هفت|هشت|نه|ده|یازده|دوازده|بیست|سی|شنبه|یکشنبه|دوشنبه|سه ?شنبه|چهارشنبه|پنجشنبه|جمعه|"
                   r"فروردین|اردیبهشت|خرداد|تیر|مرداد|شهریور|مهر|آبان|آذر|دی|بهمن|اسفند|[آ-ی]+وم|سوم)(?: |$)){2,}$")
_FINISHED = re.compile(r"(?:چنده|چندمه|چیه|چیست|چطوره|کجاست|کیه|چقدره|یعنی چی)$")
_ORDER = re.compile(r"(?<![آ-ی])(?:بساز|بذار|بزار|بگذار|تنظیم کن|یادم بنداز|یادآوری کن|اضافه کن|ثبت کن|بفرست|کوک کن|بیدارم کن)(?![آ-ی])")
_CONDITION = re.compile(r"^(?:اگه|اگر|وقتی|چون|هر وقت|تا وقتی)(?!\S)")


# «فیلمی را که دوست دارم | پخش کن», «جوک درباره پرتقال و | موز را پیدا کن»: the verb that everything before it waits for has not come yet
_WAITS = re.compile(r"(?:^| )(?:را|رو|\S{2,}(?:ی|یی)) که (?:\S+ ){0,4}\S+$|(?:^| )(?:درباره|درباره ی|راجع به|در مورد) (?!چی|چه)\S+(?: \S+)?$")
_VERB_LEFT = re.compile(r"(?<![آ-ی])(?:بگو|بده|کن|بزن|بخون|چیه|چیست|چیا|بگی|می ?گی|کنی|بدی)(?![آ-ی])")
_ORDERS = re.compile(r"^(?:به (?:طور|صورت|شکل) \S+ |(?:کمی|یه کم|خلاصه|بیشتر|کامل) )?(?:\S+ (?:را|رو) )?(?:\S+ )?(?:کن|بده|بگو|بذار|بزن|بفرست|بخون|بیار)(?:ید|ین|ی)?(?: |$)")


# «فاصله زمانی بین تهران و | توکیو چقدره», «اختلاف ساعت ژاپن و | ایران»: one question about two places
_BETWEEN = re.compile(r"(?:^| )(?:(?:ما)?بین|میان|(?:فاصله|اختلاف|تفاوت) ?(?:ی )?(?:زمانی|ساعت|قیمت|سنی?)?) (?!.*(?:چقدر|چند|چیه|چیست))(?:\S+ ){0,2}\S+$")


_CLAUSE = re.compile(r"[،,؟!؛]\s*|(?:^| )(?:راستی|بعدش|ضمنا|همچنین) ")
_ABOUT = re.compile(r"(?:^| )(?:درباره|درباره ی|راجع به|در مورد|در باره)$")
_ABOUT_ONE = re.compile(r"(?:^| )(?:درباره|درباره ی|راجع به|در مورد) (?!چی|من |تو )\S+$")                  # «درباره پرتقال | و موز یه جوک بگو»
# «به من بگو | الان ساعت چنده»: it introduces the wish and is none
_INTRODUCES = re.compile(r"^(?:(?:لطفا|راستی|خب|بعدش|میشه|سلام) )*(?:(?:به من|بهم|برام) )?(?:بگو|بگید|نشان بده|نشون بده|نشانم بده|نشونم بده)$")


def waits(left: str, right: str) -> bool:
    """Does the left side still need the verb that the right side brings?"""
    a = _CLAUSE.split(plain(left).strip())[-1]                   # a verb of an earlier wish does not finish this one
    if _ABOUT.search(a):
        return True
    if _BETWEEN.search(a) and not _VERB_LEFT.search(re.sub(r"^.*?(?=(?:بین|میان|فاصله|اختلاف|تفاوت))", "", a)):
        return True
    return bool(_WAITS.search(a) and not _VERB_LEFT.search(a) and _ORDERS.match(plain(right).strip()))


_ASK_ALONE = {"چی", "چیا", "کی", "کیا", "کجا", "چرا", "چطور", "چجوری", "چند", "چقدر", "کدوم", "چه"}


def _joint(gap: str) -> str:
    g = gap.strip()
    return "," if g[:1] in ("،", ",") else g[:3] or "_"


def _hash(names) -> list:
    return sorted({zlib.crc32(n.encode("utf-8")) % BUCKETS for n in names})


def words_around(left: list, joint: str, right: list) -> list:
    a, a2, b, b2 = left[-1], " ".join(left[-2:]), right[0], " ".join(right[:2])
    out = [f"j:{joint}", f"a:{a}", f"a2:{a2}", f"b:{b}", f"b2:{b2}", f"ab:{a}|{b}", f"ja:{joint}{a}", f"jb:{joint}{b}",
           f"n:{min(len(left), 5)}", f"m:{min(len(right), 5)}", f"jn:{joint}{min(len(left), 3)}/{min(len(right), 3)}"]
    out += [f"e{n}:{a[-n:]}" for n in (1, 2, 3, 4)] + [f"s{n}:{b[:n]}" for n in (2, 3, 4)]
    out += [f"l:{w}" for w in left[-5:]] + [f"r:{w}" for w in right[:4]]
    return _hash(out)


def wishes(left: list, joint: str, right: list) -> list:
    x, y, z = evidence(" ".join(left)), evidence(" ".join(right)), evidence(" ".join(left + right))
    level = lambda e: "high" if e.p > 0.8 else "mid" if e.p > 0.5 else "low"                            # noqa: E731
    same = "same" if x.best == y.best else "other"
    drop = min(x.p, y.p) - z.p                               # two different wishes read together confuse the model
    return _hash([f"x:{x.best}/{level(x)}", f"y:{y.best}/{level(y)}", f"xy:{same}/{level(x)}/{level(y)}", f"jxy:{joint}/{same}/{level(x)}/{level(y)}",
                  f"d:{round(drop * 4)}/{same}", f"pair:{x.best}/{y.best}", f"z:{z.best == x.best}/{z.best == y.best}/{level(z)}"])


def _words(text: str) -> list:
    return _NUM.sub("0", plain(text)).replace("؟", " ").replace("،", " ").replace(",", " ").split()


def gaps(piece: str) -> list:
    """[(start, end, joint)] of every place where the piece could be cut."""
    return [(m.start(), m.end(), _joint(m.group())) for m in _GAP.finditer(piece) if 0 < m.start() and m.end() < len(piece)]


def is_number(left: str, right: str) -> bool:
    """Do the words around «و» form one number, such as «صد و نود و شش»?"""
    a, b = _words(left), _words(right)
    return bool(a and b and _NUMBER.match(a[-1]) and _NUMBER.match(b[0]))


def is_remark(message: str) -> bool:
    """A short message in which nobody asks for anything."""
    return len(message.split()) <= SHORT and not _WISH.search(plain(message))


def split(piece: str, weights=None, message: str = "") -> list:
    w = weights or model().boundary
    more = NO_WISH if is_remark(message or piece) else 0.0
    start, out = 0, []
    for a, b, joint in gaps(piece):
        left, right = _words(piece[start:a]), _words(piece[b:])[:WINDOW]
        if len(left) == 1 and left[0] in _ASK_ALONE and len(right) <= 4 and joint == "_":
            continue                                                       # «چیا ازم یادته», «چی شد پس»: the question word belongs to what follows
        if not left or not right or right[0] == "که" or _CONDITION.match(" ".join(left)):
            continue
        if _OTHERWISE.match(" ".join(right)) or _WHEN.match(" ".join(left)) and _ORDER.search(plain(piece[b:])):
            continue                                                       # «بوی نون یه چیز دیگه‌ست» is one remark, a date belongs to its order
        if joint in ("و", "_") and (waits(piece[start:a], piece[b:]) or _INTRODUCES.match(" ".join(left)) or joint == "و" and _ABOUT_ONE.search(plain(piece[start:a]).strip())):
            continue
        if joint == "و" and _NUMBER.match(left[-1]) and _NUMBER.match(right[0]):
            continue                                                       # «صد و نود و شش» is one number
        s = sum(w[i] for i in words_around(left, joint, right))
        if s <= HINT:
            continue
        s += sum(w[i] for i in wishes(left, joint, right))
        x, y = evidence(" ".join(left)), evidence(" ".join(right))
        sure = min(x.p, y.p)
        apart = x.best != y.best and sure >= CLEAR
        if x.best != y.best and _FINISHED.search(" ".join(left)):              # «ساعت چنده | یه آهنگ بذار»: the first question is complete
            s += CUT_APART
            apart = apart or sure >= SURE
        if s <= more + ((CUT_APART if apart else CUT_BARE) if joint == "_" else 0.0 if apart else CUT):
            continue
        if joint != "_" or sure >= SURE:
            out.append(piece[start:a])
            start = b
    return out + [piece[start:]]
