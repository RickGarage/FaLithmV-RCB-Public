# -*- coding: utf-8 -*-
"""Algorithm(20): همراه — وقتی مشخصاتِ کاربر لازم شد و پیوی باز نشده، یک بار مؤدبانه یادآوری می‌کند"""
from falithmv.base import BaseAlgorithm, Result


class Onboarding(BaseAlgorithm):
    number = 20
    name = "onboarding"
    intent = "onboarding"
    description = "پیشنهادِ باز کردن پیوی، حداکثر هر دو هفته یک بار"
    companion = True

    def match(self, ctx):
        if not ctx.chat or not ctx.chat.is_group or not ctx.primary:
            return 0.0
        return 1.0 if ctx.primary.data.get("needs_profile") and not ctx.chat.opened_private else 0.0

    def run(self, ctx):
        return Result(ctx.say("hint_private"), data={"hinted": True}) if ctx.chat.take_hint() else None
