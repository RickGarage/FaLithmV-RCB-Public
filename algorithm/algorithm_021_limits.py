# -*- coding: utf-8 -*-
"""Algorithm(21): کارهایی که ربات نمی‌تواند بکند (آلارم، چراغ، سفارش، ایمیل)؛ صادقانه می‌گوید، نه جستجوی وب"""
from falithmv.base import BaseAlgorithm, Result


class Limits(BaseAlgorithm):
    number = 21
    name = "limits"
    intent = "device"
    description = "گفتنِ صریحِ محدودیت‌ها برای دستورهای بیرون از گفتگو"
    priority = 4

    def accepts(self, ctx):
        return ctx.kind in ("request", "statement", "question") and ctx.evidence.p >= 0.5

    def run(self, ctx):
        return Result(ctx.say("limits", "این کار از من برنمی‌آید؛ فقط می‌توانم در همین گفتگو جواب بدهم."), 0.6, data={"key": "limits"})
