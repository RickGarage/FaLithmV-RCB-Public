# -*- coding: utf-8 -*-
"""Algorithm(5): ماشین‌حساب امن (AST) با کلمات فارسی"""
import ast
import math
import operator as op
import re
from falithmv.base import BaseAlgorithm, Result

_OPS = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
        ast.Pow: op.pow, ast.Mod: op.mod, ast.FloorDiv: op.floordiv}
_WORDS = [("ضرب در", "*"), ("ضربدر", "*"), ("×", "*"), ("به علاوه", "+"), ("بعلاوه", "+"),
          ("منهای", "-"), ("تقسیم بر", "/"), ("÷", "/"), ("به توان", "**"), ("^", "**"),
          ("بر", "/"), ("مثبت", "+")]
_CUE = re.compile(r"حاصل|چند (می‌?شود|است)|حساب کن|محاسبه|=|جذر|جمع|تفریق|ضرب|تقسیم")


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
    t = text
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
        rest = re.sub(r"[\d.\s+\-*/%()]+", " ", ctx.flat).split()
        if _CUE.search(ctx.flat) or len(rest) <= 1:
            return 0.9 if self._compute(ctx) else 0.0
        return 0.0

    def run(self, ctx):
        r = self._compute(ctx)
        if not r:
            return None
        expr, val = r
        if isinstance(val, float):
            val = int(val) if val == int(val) and abs(val) < 1e15 else round(val, 10)
        shown = expr.replace("sqrt:", "جذر ").replace("**", "^").replace("*", "×").replace("/", "÷")
        return Result(ctx.say("calc", f"حاصل {shown} برابر است با {val}.", e=shown, v=val), data={"expression": expr, "value": val})
