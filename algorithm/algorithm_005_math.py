# -*- coding: utf-8 -*-
"""Algorithm(5): ماشین‌حساب امن (AST) با کلمات فارسی"""
import ast
import math
import operator as op
import re
from falithmv.base import BaseAlgorithm, Result

_OPS = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
        ast.Pow: op.pow, ast.Mod: op.mod, ast.FloorDiv: op.floordiv}
_WORDS = [("ضرب در", "*"), ("ضربدر", "*"), ("×", "*"), ("به علاوه", "+"), ("بعلاوه", "+"), ("به اضافه", "+"),
          ("منهای", "-"), ("تقسیم بر", "/"), ("÷", "/"), ("به توان", "**"), ("^", "**"),
          ("بر", "/"), ("مثبت", "+")]
_CUE = re.compile(r"حاصل|چند (می‌?شود|است)|حساب کن|محاسبه|=|جذر|جمع|تفریق|ضرب|تقسیم")


# عددِ حروفی و عبارت‌های روزمره -> عبارتِ ریاضی
_UNITS = dict(zip("یک دو سه چهار پنج شش هفت هشت نه ده یازده دوازده سیزده چهارده پانزده شانزده هفده هجده نوزده".split(), range(1, 20)))
_TENS = dict(zip("بیست سی چهل پنجاه شصت هفتاد هشتاد نود صد دویست سیصد چهارصد پانصد ششصد هفتصد هشتصد نهصد هزار".split(),
                 list(range(20, 100, 10)) + list(range(100, 1001, 100))))
_NUMBER = {**_UNITS, **_TENS, "شیش": 6, "پونزده": 15, "شونزده": 16, "هیجده": 18, "پونصد": 500, "شیشصد": 600}
_N = r"(\d+(?:\.\d+)?)"
_FRACTION = {"نصف": "0.5", "نیم": "0.5", "ربع": "0.25", "یک چهارم": "0.25", "یک سوم": "(1/3)", "یک پنجم": "0.2", "دو سوم": "(2/3)", "سه چهارم": "0.75",
             "دو برابر": "2", "سه برابر": "3", "چهار برابر": "4", "دوبرابر": "2"}
_UNIT = r"(?: (?!و |تقسیم|ضرب|منها|به |بعلاوه|درصد|تا |بار |نفر)[آ-ی]{2,8})?"          # «۱۲ واحد ضربدر ۳۵۰»
_IDIOMS = [
    (re.compile(rf"{_N} نفر\b.*?{_N}{_UNIT}[^\d]*(?:نفری|هر نفر|هرکس|هر کس|سهم هر)|(?:نفری|هر نفر|سهم هر)[^\d]*{_N} نفر\b.*?{_N}"),
     lambda m: f"{m.group(2) or m.group(4)}/{m.group(1) or m.group(3)} حساب کن"),
    (re.compile(rf"{_N}{_UNIT} (ضرب ?در|تقسیم بر|منهای|به علاوه|بعلاوه) {_N}"), r"\1 \2 \3"),
    (re.compile(rf"{_N} ?(?:درصد|٪|%) ?(?:از )?{_N}"), r"\1/100*\2"),
    (re.compile(rf"({'|'.join(_FRACTION)}) (?:عدد |از )?{_N}"), lambda m: f"{_FRACTION[m.group(1)]}*{m.group(2)}"),
    (re.compile(rf"{_N} ?(?:تا|بار|دفعه|ضرب) {_N} ?(?:تا)?"), r"\1*\2"),
    (re.compile(rf"{_N} (?:را|رو) (?:تقسیم بر|بر) ?{_N}"), r"\1/\2"),
    (re.compile(rf"{_N} (?:را|رو) (?:ضرب ?در|در) ?{_N}"), r"\1*\2"),
    (re.compile(rf"(?:جمع|حاصل جمع) {_N} (?:و|با) {_N}|{_N} و {_N} (?=جمع|(?:را|رو) (?:با هم )?جمع)"),
     lambda m: f"{m.group(1) or m.group(3)}+{m.group(2) or m.group(4)}"),
    (re.compile(rf"ضرب {_N} (?:در|و) {_N}"), r"\1*\2"),
    (re.compile(rf"^{_N} در {_N} (?=چند|چقدر|می ?شه|می ?شود)"), r"\1*\2 "),
    (re.compile(rf"(?:مجذور|مربع) {_N}"), r"\1**2"),
    (re.compile(rf"ریشه (?:ی )?(?:دوم|دو) {_N}"), r"جذر \1"),
]
_ASKED = re.compile(r"چند|چقدر|حساب|حاصل|جواب|نتیجه|میشود|می‌شود")


def spoken(text: str) -> str:
    """«پنج ضربدر دو» -> «5 ضربدر 2»، «۲۰ درصد ۴۵۰» -> «20/100*450»."""
    words, out = text.split(), []
    for i, w in enumerate(words):
        n = _NUMBER.get(w)
        # «بیست و پنج»: یک عدد است، نه دو تا
        if n is not None and len(out) >= 2 and out[-1] == "و" and i >= 2 and words[i - 2] in _TENS and n < _NUMBER[words[i - 2]]:
            out.pop()
            out[-1] = str(int(out[-1]) + n)
        else:
            out.append(w if n is None else str(n))
    # کسرها («یک سوم») پیش از تبدیل باید همان واژه بمانند
    t = re.sub(r"به اضافه(?:\u200c| )?ی?(?= ?\d)", "به علاوه", " ".join(out))
    for name in _FRACTION:
        t = t.replace(" ".join(str(_NUMBER.get(w, w)) for w in name.split()), name)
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
    ceiling = 0.9
    description = "محاسبات ریاضی"
    priority = 14

    def _compute(self, ctx):
        expr = extract_expr(ctx.flat)
        if not expr:
            return None
        if expr.startswith("sqrt:"):
            return expr, math.sqrt(float(expr[5:]))
        try:
            return expr, _eval(ast.parse(expr, mode="eval"))
        except Exception:
            return None

    def match(self, ctx):
        expr = extract_expr(ctx.flat)
        if not expr:
            return 0.0
        rest = re.sub(r"[\d.\s+\-*/%()]+", " ", spoken(ctx.flat)).split()
        if _CUE.search(ctx.flat) or len(rest) <= 1:
            return 0.9 if self._compute(ctx) else 0.0
        return 0.0

    def accepts(self, ctx):
        return self._compute(ctx) is not None and (bool(_ASKED.search(ctx.flat)) or len(ctx.plain.split()) <= 5)

    def run(self, ctx):
        r = self._compute(ctx)
        if not r:
            return None
        expr, val = r
        if isinstance(val, float):
            val = int(val) if val == int(val) and abs(val) < 1e15 else round(val, 10)
        shown = expr.replace("sqrt:", "جذر ").replace("**", "^").replace("*", "×").replace("/", "÷")
        return Result(ctx.say("calc", f"حاصل {shown} برابر است با {val}.", e=shown, v=val), data={"expression": expr, "value": val, "focus": {"kind": "calc", "value": str(val)}})
