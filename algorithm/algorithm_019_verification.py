# -*- coding: utf-8 -*-
"""Algorithm(19): همراهِ پژوهش — اگر منبع‌ها اختلاف داشتند یا فقط یک منبعِ ضعیف بود، همان را صادقانه می‌گوید"""
from falithmv.base import BaseAlgorithm, Result


class Verification(BaseAlgorithm):
    number = 19
    name = "verification"
    intent = "verification"
    description = "یادداشتِ اختلاف منابع کنار جواب"
    companion = True

    def match(self, ctx):
        d = ctx.primary.data if ctx.primary else {}
        if not ctx.chat or ctx.chat.brief or ctx.primary.status != "ok" or d.get("kind") not in ("pattern", "sentence"):
            return 0.0
        return 1.0 if d.get("rival") or (ctx.primary.confidence < 0.65 and d.get("support", 2) < 2) else 0.0

    def run(self, ctx):
        rival = ctx.primary.data.get("rival")
        return Result(ctx.say("disputed", r=rival) if rival else ctx.say("weak_source"), data={"rival": rival or ""})
