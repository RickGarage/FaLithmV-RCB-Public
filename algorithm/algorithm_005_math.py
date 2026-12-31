# -*- coding: utf-8 -*-
"""Algorithm(5): ماشین‌حساب امن (AST) با کلمات فارسی"""
import ast
import math
import operator as op
import re
from functools import lru_cache
from falithmv.base import BaseAlgorithm, Result

_OPS = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
        ast.Pow: op.pow, ast.Mod: op.mod, ast.FloorDiv: op.floordiv}
_WORDS = [("ضرب در", "*"), ("ضربدر", "*"), ("×", "*"), ("به علاوه", "+"), ("بعلاوه", "+"), ("به اضافه", "+"),
          ("منهای", "-"), ("تقسیم بر", "/"), ("÷", "/"), ("به توان", "**"), ("^", "**"),
          ("بر", "/"), ("مثبت", "+")]
_CUE = re.compile(r"حاصل|چند (می‌?شود|است)|حساب کن|محاسبه|=|جذر|جمع|تفریق|ضرب|تقسیم|سینوس|تانژانت|\d (?:به علاوه|بعلاوه|منهای|به توان) \d")


# عددِ حروفی و عبارت‌های روزمره -> عبارتِ ریاضی
_UNITS = dict(zip("یک دو سه چهار پنج شش هفت هشت نه ده یازده دوازده سیزده چهارده پانزده شانزده هفده هجده نوزده".split(), range(1, 20)))
_TENS = dict(zip("بیست سی چهل پنجاه شصت هفتاد هشتاد نود صد دویست سیصد چهارصد پانصد ششصد هفتصد هشتصد نهصد هزار".split(),
                 list(range(20, 100, 10)) + list(range(100, 1001, 100))))
_NUMBER = {**_UNITS, **_TENS, "شیش": 6, "پونزده": 15, "شونزده": 16, "هیجده": 18, "پونصد": 500, "شیشصد": 600}
_N = r"(\d+(?:\.\d+)?)"
_FRACTION = {"نصف": "0.5", "نیم": "0.5", "ربع": "0.25", "یک چهارم": "0.25", "یک سوم": "(1/3)", "یک پنجم": "0.2", "دو سوم": "(2/3)", "سه چهارم": "0.75",
             "دو برابر": "2", "سه برابر": "3", "چهار برابر": "4", "دوبرابر": "2"}
_UNIT = r"(?: (?!و |تقسیم|ضرب|منها|به |بعلاوه|درصد|تا |بار |نفر)[آ-ی]{2,8})?"          # «۱۲ واحد ضربدر ۳۵۰»
_TO = r"(?: ?را| ?رو|و)?"
_IDIOMS = [
    (re.compile(rf"{_N}{_TO} (?:به|با) {_N} (?:اضافه|جمع|بعلاوه)"), r"\1+\2 جمع"),          # who does what to whom is in the prepositions
    (re.compile(rf"(?:به|با) {_N} {_N}(?: تا)?{_TO} (?:اضافه|جمع)"), r"\1+\2 جمع"),
    (re.compile(rf"{_N}(?: تا)?{_TO} از {_N}(?: تا)? (?:کم|کسر|منها)"), r"\2-\1 تفریق"),
    (re.compile(rf"از {_N}(?: تا)? {_N}(?: تا)?{_TO} (?:کم|کسر|منها|بردار)"), r"\1-\2 تفریق"),
    (re.compile(rf"(?:مجموع|جمع)(?: (?:دو|2|این دو) عدد)? {_N} (?:و|با) {_N}"), r"\1+\2 جمع"),
    (re.compile(rf"(?:تفاضل|اختلاف) {_N} (?:و|با|از) {_N}"), lambda m: f"{max(m.group(1), m.group(2), key=float)}-{min(m.group(1), m.group(2), key=float)} تفریق"),
    (re.compile(rf"{_N} برابر(?: عدد| با)? {_N}"), r"\1*\2 ضرب"),
    (re.compile(rf"{_N} نفر\b.*?{_N}{_UNIT}[^\d]*(?:نفری|هر نفر|هرکس|هر کس|سهم هر)|(?:نفری|هر نفر|سهم هر)[^\d]*{_N} نفر\b.*?{_N}"),
     lambda m: f"{m.group(2) or m.group(4)}/{m.group(1) or m.group(3)} حساب کن"),
    (re.compile(rf"{_N}{_UNIT} (ضرب ?در|تقسیم بر|منهای|به علاوه|بعلاوه) {_N}"), r"\1 \2 \3"),
    (re.compile(rf"{_N} ?(?:درصد|٪|%) ?(?:از )?{_N}"), r"\1/100*\2"),
    (re.compile(rf"({'|'.join(_FRACTION)}) (?:عدد |از )?{_N}"), lambda m: f"{_FRACTION[m.group(1)]}*{m.group(2)}"),
    (re.compile(rf"{_N} ?(?:تا|بار|دفعه|ضرب) {_N} ?(?:تا)?"), r"\1*\2"),
    (re.compile(rf"{_N} (?:را |رو )?تقسیم ?(?:کن|کنیم|کنم|می ?کنیم)? ?(?:بر|به) {_N}"), r"\1/\2"),
    (re.compile(rf"{_N} (?:را |رو )?ضرب (?:کن|کنیم|کنم|می ?کنیم) (?:در|تو|توی) {_N}"), r"\1*\2"),
    (re.compile(rf"{_N} (?:را|رو) (?:تقسیم بر|بر) ?{_N}"), r"\1/\2"),
    (re.compile(rf"{_N} (?:را|رو) (?:ضرب ?در|در) ?{_N}"), r"\1*\2"),
    (re.compile(rf"(?:جمع|حاصل جمع) {_N} (?:و|با) {_N}|{_N} و {_N} (?=جمع|(?:را|رو) (?:با هم )?جمع)"),
     lambda m: f"{m.group(1) or m.group(3)}+{m.group(2) or m.group(4)}"),
    (re.compile(rf"ضرب {_N} (?:در|و) {_N}"), r"\1*\2"),
    (re.compile(rf"^{_N} در {_N} (?=چند|چقدر|می ?شه|می ?شود)"), r"\1*\2 "),
    (re.compile(rf"(?:نتیجه|حاصل|جواب)(?: ?ی)? {_N} در {_N}(?! ?درصد)"), r"\1*\2 ضرب"),
    (re.compile(rf"(?:^| )چند(?: تا)? {_N}(?: تا)? (?:در|تو|توی) {_N} (?:وجود دارد|وجود داره|هست|جا میشه|جا می ?شود|داریم)"), r" \2/\1 تقسیم"),
    (re.compile(rf"{_N} (?:بر|به) {_N} (?=بخش ?پذیر|بخشپذیر|قابل قسمت)"), r"\1/\2 تقسیم "),
    (re.compile(rf"{_N} (ضرب ?در|تقسیم بر|منهای|به علاوه|بعلاوه) {_N} (?:برابر(?: است| هست)? با|مساوی(?: است)? با|میشه|می ?شود) {_N}"), r"\1 \2 \3 حاصل"),
    (re.compile(rf"(?:مجذور|مربع) {_N}"), r"\1**2"),
    (re.compile(rf"ریشه (?:ی )?(?:دوم|دو) {_N}"), r"جذر \1"),
]
# how many of the smallest unit of its kind; the first name is the one shown
_MEASURES = [
    {"میلی متر": 1, "سانتی متر|سانت|سانتی": 10, "متر": 1000, "کیلومتر": 10 ** 6, "اینچ": 25.4, "فوت|پا": 304.8, "یارد": 914.4, "مایل": 1609344},
    {"میلی گرم": 1, "گرم": 1000, "کیلو|کیلوگرم": 10 ** 6, "تن": 10 ** 9, "پوند": 453592.37, "اونس": 28349.523, "مثقال": 4608},
    {"ثانیه": 1, "دقیقه": 60, "ساعت": 3600, "روز": 86400, "هفته": 604800},
    {"میلی لیتر|سی سی": 1, "لیتر": 1000, "گالن": 3785.411784},
    {"کیلوبایت": 1, "مگابایت|مگ": 1024, "گیگابایت|گیگ": 1024 ** 2, "ترابایت": 1024 ** 3},
]
_UNIT_OF = {name: (kind, names.split("|")[0], size) for kind, table in enumerate(_MEASURES) for names, size in table.items() for name in names.split("|")}
_UNIT_RX = "|".join(re.escape(n).replace("\\ ", " ?") for n in sorted(_UNIT_OF, key=len, reverse=True))
_CONVERT = re.compile(rf"(?:^| )(?P<n>\d+(?:\.\d+)?|هر|یه) (?P<a>{_UNIT_RX})(?P<half> و نیم)?(?: (?:را|رو|معادل|برابر(?: با)?|میشه|می ?شود))* (?:(?:به|چند(?: تا)?|چقدر) )+(?P<b>{_UNIT_RX})(?:ه|ست| است)?(?= |$)")
_CONVERT_BACK = re.compile(rf"(?:^| )چند(?: تا)? (?P<b>{_UNIT_RX}) (?:میشه|می ?شود|توی?|در|برابره? با) (?P<n>\d+(?:\.\d+)?|هر|یه) (?P<a>{_UNIT_RX})(?= |$)")


def converted(text: str):
    """«ده اینچ را به سانتی متر تبدیل کن» -> (10, اینچ, 25.4, سانتی متر); None when it is no such question."""
    t = re.sub(r"[؟?!.]+$|\u200c", lambda m: " " if m.group() == "\u200c" else "", spoken(text)).strip()
    m = (_CONVERT.search(t) or _CONVERT_BACK.search(t)) if re.search(r"چند|چقدر|تبدیل", t) else None
    if not m:
        return None
    a, b = (next(v for k, v in _UNIT_OF.items() if k.replace(" ", "") == m.group(g).replace(" ", "")) for g in "ab")
    if a[0] != b[0] or a[1] == b[1]:
        return None
    n = float(m.group("n")) if m.group("n")[0].isdigit() else 1.0
    n += 0.5 if m.groupdict().get("half") else 0
    return n, a[1], float(f"{n * a[2] / b[2]:.6g}"), b[1]


_ASKED = re.compile(r"چند|چقدر|حساب|حاصل|جواب|نتیجه|میشود|می‌شود")


_SCALE = {"هزار": 1000, "میلیون": 10 ** 6, "میلیارد": 10 ** 9}


def numbers(text: str) -> list:
    """The words, with every spelled number as one figure: «دو هزار و پانصد و بیست» -> 2520, «سیزده و چهارده» stays two."""
    words = re.sub(r"(علاوه|اضافه)[\u200c ]?ی(?= )|\u200c(?:ی|ام)?(?= |$)", r"\1", re.sub(r"([؟?!،,؛:=])", r" \1 ", text)).split()
    out, done, part, least, spelled = [], 0, None, 0, False             # done: thousands so far; least: size of the last piece of the part
    for i, w in enumerate(words + [""]):
        n = _NUMBER.get(w) if w not in _SCALE else None
        if n is None and w.isdigit() and i + 1 < len(words) and words[i + 1] in _SCALE:
            n = int(w)
        joined = part is not None and words[i - 1] == "و"
        if w in _SCALE and (part or not joined) and (part is None or words[i - 1] != "و"):
            done, part, least = done + (part or 1) * _SCALE[w], 0, _SCALE[w]
        elif w in _SCALE and joined and part == 0 and _SCALE[w] < least:
            done, least = done + _SCALE[w], _SCALE[w]
        elif n is not None and joined and n < least and least >= 20:
            part, least = part + n, 0 if n < 20 else 10 if n < 100 else 100
            least = max(least, 1) if n < 20 else 20 if n < 100 else 100
        elif w == "و" and part is not None and i + 1 < len(words):
            continue
        else:
            if part is not None:
                out += [str(done + part)] + (["و"] if words[i - 1] == "و" else [])
            done, part = 0, None
            if n is not None:
                part, least = n, 1 if n < 20 else 20 if n < 100 else 100
            elif w:
                out.append(w)
    return out


@lru_cache(maxsize=16)                                  # several checks of one message ask for the same sentence
def spoken(text: str) -> str:
    """«پنج ضربدر دو» -> «5 ضربدر 2»، «۲۰ درصد ۴۵۰» -> «20/100*450»."""
    out = numbers(text)
    # کسرها («یک سوم») پیش از تبدیل باید همان واژه بمانند
    t = re.sub(r"به اضافه(?:\u200c| )?ی?(?= ?\d)", "به علاوه", " ".join(out))
    for name in _FRACTION:
        t = re.sub(re.escape(" ".join(str(_NUMBER.get(w, w)) for w in name.split())) + r"(?! (?:است|هست|با)(?: |$))", name, t)      # «سه ضربدر دو برابر است با ...»
    for rx, repl in _IDIOMS:
        t = rx.sub(repl, t)
    return t


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        a, b = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(b) > 1000 or abs(a) > 1e6):
            raise ValueError("too big")
        return _OPS[type(node.op)](a, b)
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
        v = _eval(node.operand)
        return -v if isinstance(node.op, ast.USub) else v
    raise ValueError("unsafe")


def extract_expr(text: str):
    t = spoken(text)
    sqrt = re.search(r"جذر\s+(\d+(?:\.\d+)?)", t)
    if sqrt:
        return f"sqrt:{sqrt.group(1)}"
    angle = re.search(r"(?<![آ-ی])(سینوس|کسینوس|تانژانت) (?:زاویه ?(?:ی )?)?(\d+(?:\.\d+)?)", t)
    if angle:
        return f"{angle.group(1)}:{angle.group(2)}"
    for w, s in _WORDS:
        t = t.replace(w, f" {s} ")
    t = re.sub(r"(?<=\d)\s*[xX]\s*(?=\d)", " * ", t)
    cands = re.findall(r"[\d.\s+\-*/%()]+", t)
    cands = [c.strip() for c in cands if re.search(r"\d", c) and re.search(r"[+\-*/%]", c)]
    return max(cands, key=len) if cands else None


class Calc(BaseAlgorithm):
    number = 5
    name = "calculator"
    intent = "calc"
    ceiling = 0.965
    description = "محاسبات ریاضی"
    priority = 14

    def _compute(self, ctx):
        expr = extract_expr(ctx.flat)
        if not expr:
            return None
        if expr.startswith("sqrt:"):
            return expr, math.sqrt(float(expr[5:]))
        if ":" in expr:
            name, degrees = expr.split(":")
            a = math.radians(float(degrees))
            if name == "تانژانت" and abs(math.cos(a)) < 1e-12:
                return None
            return expr, round({"سینوس": math.sin, "کسینوس": math.cos, "تانژانت": math.tan}[name](a), 10) + 0.0
        try:
            return expr, _eval(ast.parse(expr, mode="eval"))
        except Exception:
            return None

    def match(self, ctx):
        ctx.extra["converted"] = converted(ctx.flat)
        if ctx.extra["converted"]:
            return 0.965                                   # «دو ساعت چند دقیقه‌ست» is no question about the clock
        expr = extract_expr(ctx.flat)
        if not expr:
            return 0.0
        rest = re.sub(r"[\d.\s+\-*/%()]+", " ", spoken(ctx.flat)).split()
        if _CUE.search(spoken(ctx.flat)) or len(rest) <= 1:
            return 0.9 if self._compute(ctx) else 0.0
        return 0.0

    def accepts(self, ctx):
        return bool(ctx.extra.get("converted")) or self._compute(ctx) is not None and (bool(_ASKED.search(ctx.flat)) or len(ctx.plain.split()) <= 5)

    def run(self, ctx):
        if ctx.extra.get("converted"):
            n, a, val, b = ctx.extra["converted"]
            n, val = (int(x) if x == int(x) else x for x in (n, val))
            return Result(ctx.say("calc_unit", f"{n} {a} برابر است با {val} {b}.", n=n, a=a, v=val, b=b), data={"value": val, "unit": b})
        r = self._compute(ctx)
        if not r:
            return None
        expr, val = r
        if isinstance(val, float):
            val = int(val) if val == int(val) and abs(val) < 1e15 else round(val, 10)
        shown = re.sub(r"(سینوس|تانژانت):(.+)", r"\1 \2 درجه", expr.replace("sqrt:", "جذر ")).replace("**", "^").replace("*", "×").replace("/", "÷")
        return Result(ctx.say("calc", f"حاصل {shown} برابر است با {val}.", e=shown, v=val), data={"expression": expr, "value": val, "focus": {"kind": "calc", "value": str(val)}})
