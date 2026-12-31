# -*- coding: utf-8 -*-
"""Algorithm(16): اطلاعات واقعی گروه فعلی (نام، یوزرنیم، تعداد دیده‌شده) — چیزی که API ندهد حدس زده نمی‌شود"""
import re
from falithmv.base import BaseAlgorithm, Result

_G = r"(?:گروه|گپ|گروپ)(?:مون|ه|مونو|تون)?"
_NAME = re.compile(rf"(?:اسم|نام|عنوان) (?:این |همین |اون )?(?:{_G}|اینجا)(?: ما)?(?![^؟]*(?:دیگه|بذار|عوض))|^(?:این |اینجا )?(?:چه|کدوم) {_G}(?:ی|یه|ه)$|اینجا (?:چه|کدوم) گروه")
_USER = re.compile(rf"(?:آیدی|یوزرنیم|username|لینک) (?:این |همین )?(?:{_G}|اینجا)")
_COUNT = re.compile(rf"(?:چند ?(?:نفر|تا|عضو)|تعداد)[^؟]{{0,20}}(?:عضو|اعضا|{_G}|اینجا)|(?:{_G}|اینجا)[^؟]{{0,12}}چند ?(?:نفر|تا عضو|عضو)")
_ADMIN = re.compile(rf"(?:ادمین|مدیر(?!عامل| عامل)|مالک)[^؟]{{0,20}}(?:{_G}|اینجا)?[^؟]{{0,10}}(?:کیه|کیا|کیان|کیست|کی)\b")
_DESC = re.compile(rf"(?:توضیحات|بیو|دیسکریپشن|قوانین) (?:این )?{_G}")


class GroupInfo(BaseAlgorithm):
    number = 16
    name = "group_info"
    intent = "group_info"
    ceiling = 0.95
    description = "نام و مشخصات گروه فعلی"
    priority = 25

    def match(self, ctx):
        t = ctx.plain
        return 0.95 if ctx.chat and any(rx.search(t) for rx in (_NAME, _USER, _COUNT, _ADMIN, _DESC)) else 0.0

    def run(self, ctx):
        chat, t = ctx.chat, ctx.plain
        if not chat.is_group:
            return Result(chat.say("not_in_group"))
        info = chat.group_info()
        if _NAME.search(t):
            return Result(chat.say("group_name", x=info["title"])) if info.get("title") else Result(chat.say("group_name_unknown"), 0.3)
        if _USER.search(t):
            if info.get("username"):
                return Result("@" + info["username"].lstrip("@"))
            return Result(chat.say("group_no_meta", x="آیدی یا لینک این گروه"), 0.3)
        if _COUNT.search(t):
            return Result(chat.say("group_members", n=info["seen_members"]), 0.6, data={"estimate": True})
        return Result(chat.say("group_no_meta", x="لیست ادمین‌ها" if _ADMIN.search(t) else "توضیحات گروه"), 0.3)
