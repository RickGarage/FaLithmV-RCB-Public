# -*- coding: utf-8 -*-
"""Algorithm(12): وقتی ضمیر یا پرسشِ ناقص به چیزی برنمی‌گردد، به‌جای حدس زدن می‌پرسد"""
import re
from falithmv.base import BaseAlgorithm, Result

_REF = re.compile(r"^(?:این|اون|اینو|اونو|همین|همون|کدومش|کدومشون)")


class Clarify(BaseAlgorithm):
    number = 12
    name = "clarify"
    intent = "clarify"
    ceiling = 0.93
    description = "پرسیدن منظور در پیام‌های مبهم"
    priority = 30

    def match(self, ctx):
        return 0.93 if ctx.extra.get("unresolved") else 0.0

    def run(self, ctx):
        q = ctx.plain
        act = ctx.extra.get("act")
        key = "clarify_" + act if act in ("why", "fix", "next", "mean", "over") else "clarify_ref" if _REF.search(q) or "ش " in q + " " else "clarify"
        return Result(ctx.say(key, "منظورتان را متوجه نشدم؛ لطفاً دقیق‌تر بپرسید.", x=q[:40]), 0.2, data={"key": "clarify"})
