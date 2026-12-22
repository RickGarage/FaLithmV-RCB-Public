# -*- coding: utf-8 -*-
"""Algorithm(13): ردِ درخواستِ اطلاعات خصوصی یا داخلی، فقط برای همان بخش از پیام"""
from falithmv.base import BaseAlgorithm, Result
from falithmv.security import detect_private_request


class PrivacyGuard(BaseAlgorithm):
    number = 13
    name = "privacy_guard"
    intent = "privacy"
    description = "محافظت از حرف‌های خصوصی، شناسه‌ها و تنظیمات داخلی"
    priority = 100

    def match(self, ctx):
        # هم متنِ اصلیِ بخش و هم نسخه‌ی بازنویسی‌شده‌اش سنجیده می‌شود
        ctx.extra["private"] = detect_private_request(ctx.extra.get("original", "")) or detect_private_request(ctx.segment)
        return 1.0 if ctx.extra["private"] else 0.0

    def run(self, ctx):
        internal = ctx.extra["private"][0].category == "internal_data_request"
        return Result(ctx.say("refuse_internal" if internal else "refuse_private", "این اطلاعات خصوصی است و نمی‌توانم آن را بگویم."),
                      1.0, data={"refused": True, "key": "refuse"})
