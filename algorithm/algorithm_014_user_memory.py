# -*- coding: utf-8 -*-
"""Algorithm(14): یاد گرفتن، اصلاح و پاک کردنِ چیزهایی که کاربر درباره‌ی خودش می‌گوید"""
import re
from falithmv.base import BaseAlgorithm, Result
from rcb.profile import extract_all

_FORGET = re.compile(r"(?:هر ?چی|همه چی|همه چیز|اطلاعات|چیزایی|حافظه)[^؟]{0,30}(?:ازم|از من|من|م)[^؟]{0,25}(?:پاک کن|حذف کن|فراموش کن)|"
                     r"^(?:منو|من رو) (?:فراموش کن|از حافظه ?ت پاک کن)|^فراموشم کن")
_FORGET_ONE = re.compile(r"^(?P<k>پروژه|اسم|شهر|شغل|علاقه)[^؟]{0,12}(?:رو |را )?(?:فراموش کن|پاک کن|حذف کن)$")
_YES = re.compile(r"^(?:آره|اره|بله|بلی|پاک کن|مطمئنم|حتما|اوکی|باشه|yes)(?: (?:پاک کن|مطمئنم|دیگه))*$")
_NAME = r"(?:اسمم|اسم من|اسم پروفایلم|نام من|نامم)"
_NAME_NO = re.compile(rf"(?:گروه|گپ|جمع)[^؟]{{0,20}}{_NAME}[^؟]{{0,15}}(?:نگو|نیار|نبر|صدام? نکن|استفاده نکن)|"
                      rf"{_NAME}[^؟]{{0,10}}(?:تو|توی|در)? ?(?:گروه|گپ|جمع)[^؟]{{0,12}}(?:نگو|نیار|نبر|استفاده نکن)")
_NAME_OK = re.compile(rf"(?:گروه|گپ|جمع)[^؟]{{0,20}}{_NAME}[^؟]{{0,15}}(?:صدام? (?:کن|بزن)|بگو|بیار|استفاده کن)|"
                      rf"{_NAME}[^؟]{{0,10}}(?:تو|توی|در)? ?(?:گروه|گپ|جمع)[^؟]{{0,12}}(?:بگو|بیار|استفاده کن|صدام? کن)")
_KIND = {"پروژه": ("project",), "اسم": ("name",), "شهر": ("city",), "شغل": ("job",), "علاقه": ("like", "dislike")}


class UserMemory(BaseAlgorithm):
    number = 14
    name = "user_memory"
    intent = "user_memory"
    description = "به‌خاطر سپردن و پاک کردن اطلاعاتِ خودِ کاربر، فقط در محدوده‌ی همان گفتگو"
    priority = 22

    def match(self, ctx):
        if not ctx.chat or not ctx.plain:
            return 0.0
        if ctx.chat.pending == "forget" and ctx.raw_is_segment:
            return 1.0
        if any(rx.search(ctx.plain) for rx in (_FORGET, _FORGET_ONE, _NAME_NO, _NAME_OK)):
            return 0.97
        ctx.extra["facts"] = extract_all(ctx.segment)
        return 0.9 if ctx.extra["facts"] else 0.0

    def run(self, ctx):
        chat = ctx.chat
        if chat.pending == "forget" and ctx.raw_is_segment:
            if _YES.match(ctx.plain):
                chat.forget_me()
                return Result(chat.say("forgotten"), data={"forgotten": True})
            chat.pending = ""
            if re.match(r"^(?:نه|نخیر|بیخیال|ولش|no)", ctx.plain):
                return Result(chat.say("forget_cancel"))
            return None                                  # حرفِ دیگری زده؛ نوبتِ الگوریتم بعدی
        if _FORGET.search(ctx.plain):
            return Result(chat.say("forget_confirm"), data={"pending": "forget"})
        m = _FORGET_ONE.match(ctx.plain)
        if m:
            n = sum(chat.memory.forget(k) for k in _KIND[m.group("k")])
            return Result(chat.say("forgotten_one") if n else chat.say("dont_remember"))
        if _NAME_NO.search(ctx.plain):
            chat.allow_name(False)
            return Result(chat.say("name_groups_off"))
        if _NAME_OK.search(ctx.plain):
            return Result(chat.say("name_groups_on" if chat.allow_name(True) else "name_groups_disabled"))
        kept = []
        for kind, value, conf in ctx.extra["facts"]:
            state = chat.memory.remember(kind, value, "explicit" if kind == "note" else "statement", conf)
            if state:
                kept.append((kind, value, state))
                if kind == "name":
                    chat.set_name(value)
        if not kept:
            return Result(chat.say("not_storable"), data={"stored": False})
        kind, value, state = kept[0]
        if kind == "name":
            return Result(chat.say("noted_name", x=value), data={"stored": True, "kind": kind})
        if kind == "style":
            return Result(chat.say("style_brief" if value == "کوتاه" else "style_long"), data={"stored": True})
        if state == "changed":
            return Result(chat.say("updated", x=value), data={"stored": True, "kind": kind})
        return Result(chat.say({"note": "noted", "project": "noted_project", "city": "noted_city"}.get(kind, "noted_fact"), x=value),
                      data={"stored": True, "kind": kind})
