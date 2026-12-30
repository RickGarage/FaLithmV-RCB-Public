# -*- coding: utf-8 -*-
"""Algorithm(21): کارهایی که ربات نمی‌تواند بکند (آلارم، چراغ، سفارش، ایمیل)؛ صادقانه می‌گوید، نه جستجوی وب"""
import re

from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import L

# «چراغو خاموش کن», «درو ببند»: an order to do something to a thing outside the chat
_ORDER = re.compile(rf"^(?:(?:لطفا|بی ?زحمت|یه لحظه|پاشو|برو) )?(?P<thing>[{L}]{{2,}}?)(?:و| (?:رو|را)) (?:(?:برام|واسم|زود|زودتر) )?(?:(?:خاموش|روشن|باز|پیدا|تمیز|جمع|وصل|شارژ|خالی|پر) کن|ببند|بخر|بیار|بفرست|بشور)(?![{L}])")
_IN_CHAT = {"پروژه", "سوال", "جواب", "اسمم", "حرف", "نظرت", "کد", "معنی", "اینا"}


class Limits(BaseAlgorithm):
    number = 21
    name = "limits"
    intent = "device"
    description = "گفتنِ صریحِ محدودیت‌ها برای دستورهای بیرون از گفتگو"
    priority = 4
    ceiling = 0.9

    def match(self, ctx):
        m = _ORDER.match(ctx.plain)
        return 0.8 if m and m.group("thing") not in _IN_CHAT else 0.0

    def accepts(self, ctx):
        return ctx.kind in ("request", "statement", "question") and ctx.evidence.p >= 0.5

    def run(self, ctx):
        return Result(ctx.say("limits", "این کار از من برنمی‌آید؛ فقط می‌توانم در همین گفتگو جواب بدهم."), 0.6, data={"key": "limits"})
