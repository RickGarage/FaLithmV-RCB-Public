# -*- coding: utf-8 -*-
"""Algorithm(14): یاد گرفتن، اصلاح و پاک کردنِ چیزهایی که کاربر درباره‌ی خودش می‌گوید"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import L
from rcb.facts import TYPES, base
from rcb.profile import correction, extract_all, named_kind

_FORGET = re.compile(r"(?:هر ?چی|همه چی|همه چیز|اطلاعات|چیزایی|حافظه)[^؟]{0,30}(?:ازم|از من|من|م)[^؟]{0,25}(?:پاک کن|حذف کن|فراموش کن)|"
                     r"^(?:منو|من رو) (?:فراموش کن|از حافظه ?ت پاک کن)|^فراموشم کن")
_FORGET_ONE = re.compile(r"^(?P<k>اسم|شهر|شغل|علاقه)[^؟]{0,12}(?:رو |را )?(?:فراموش کن|پاک کن|حذف کن)$")
_YES = re.compile(r"^(?:آره|اره|بله|بلی|پاک کن|مطمئنم|حتما|اوکی|باشه|yes)(?: (?:پاک کن|مطمئنم|دیگه))*$")
_FORGET_THING = re.compile(rf"^(?:لطفا )?(?:(?P<sub>اسم|سن) )?(?P<k>[{L}]{{2,14}}?)(?: مورد علاقه)?(?:م| من)(?: رو| را)? (?:فراموش کن|پاک کن|حذف کن|یادت بره)$")
_SHARE = re.compile(rf"^(?:میتونی |میشه |اشکال نداره |اجازه داری )?(?:اسم )?(?P<k>[{L}]{{2,14}}?)(?:م| من)(?: رو| را)? (?:هم )?(?:تو|توی|به) (?:گروه|گپ|بقیه|جمع)(?: ?ها)? (?:هم )?(?:(?P<no>نگو|نگی)|بگو|بگی)$")
_PROFILE_NO = re.compile(r"(?:رفتار|پیام ?ها|پیامام)(?:م|ی من| من|ای من)?(?: رو)?[^؟]{0,15}(?:تحلیل نکن|ثبت نکن|نشمر|بررسی نکن)|(?:رفتار|پروفایل)(?:م| من)(?: رو)? (?:پاک کن|حذف کن)")
_PROFILE_OK = re.compile(r"(?:رفتار|پیام ?ها|پیامام)(?:م|ی من| من|ای من)?(?: رو)?[^؟]{0,15}(?:تحلیل کن|دوباره ثبت کن|بشمر)")
_NAME = r"(?:اسمم|اسم من|اسم پروفایلم|نام من|نامم)"
_NAME_NO = re.compile(rf"(?:گروه|گپ|جمع)[^؟]{{0,20}}{_NAME}[^؟]{{0,15}}(?:نگو|نیار|نبر|صدام? نکن|استفاده نکن)|"
                      rf"{_NAME}[^؟]{{0,10}}(?:تو|توی|در)? ?(?:گروه|گپ|جمع)[^؟]{{0,12}}(?:نگو|نیار|نبر|استفاده نکن)")
_NAME_OK = re.compile(rf"(?:گروه|گپ|جمع)[^؟]{{0,20}}{_NAME}[^؟]{{0,15}}(?:صدام? (?:کن|بزن)|بگو|بیار|استفاده کن)|"
                      rf"{_NAME}[^؟]{{0,10}}(?:تو|توی|در)? ?(?:گروه|گپ|جمع)[^؟]{{0,12}}(?:بگو|بیار|استفاده کن|صدام? کن)")
# «شوخی کردم», «الکی گفتم» right after a fact: it was not true, so it is not kept
_TAKE_BACK = re.compile(r"(?:شوخی|الکی|دروغ|چرت|سرکاری)(?: ?ی)? (?:کردم|گفتم|بود)(?![آ-ی])|^اشتباه گفتم$")
_KIND = {"اسم": ("name",), "شهر": ("city",), "شغل": ("job",), "علاقه": ("like", "dislike")}


_REPLY = {"note": "noted", "city": "noted_city", "pet": "noted_pet", "like": "ack_like", "favorite": "ack_like", "game": "ack_like", "hobby": "ack_like", "goal": "noted_goal",
          "birthday": "noted_date", "friend": "noted_person", "collaborator": "noted_person", "helper": "noted_person", "relative": "noted_person", "skill": "noted_skill"}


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
        if any(rx.search(ctx.plain) for rx in (_FORGET, _NAME_NO, _NAME_OK, _PROFILE_NO, _PROFILE_OK)) or _FORGET_ONE.match(ctx.plain):
            return 0.97
        if ctx.chat.focus.kind == "fact" and ctx.raw_is_segment and _TAKE_BACK.search(ctx.plain) and ctx.chat.memory.recall(ctx.chat.focus.relation, 1):
            return 0.98
        m = _FORGET_THING.match(ctx.plain) or (None if ctx.chat.is_group else _SHARE.match(ctx.plain))
        if m and self._stored(ctx.chat, m.group("k")):
            return 0.97
        ctx.extra["facts"] = extract_all(ctx.segment)
        if not ctx.extra["facts"] and ctx.chat.focus.kind == "fact" and ctx.raw_is_segment | bool(re.match(r"^(?:نه|نخیر|ببخشید|اشتباه)", ctx.plain)):
            fixed = correction(ctx.raw)
            if fixed:
                ctx.extra["facts"] = [(ctx.chat.focus.relation, fixed, 0.9)]
                return 0.97
        return (0.96 if ":" in ctx.extra["facts"][0][0] else 0.9) if ctx.extra["facts"] else 0.0

    @staticmethod
    def _stored(chat, noun):
        """Kinds stored about a noun: «سگ» -> pet:سگ, pet_age:سگ; «رنگ» -> favorite:رنگ."""
        kind = named_kind(noun)
        return [k for k in dict.fromkeys((kind, "pet_age:" + noun, "favorite:" + noun, "thing:" + noun)) if chat.memory.recall(k, 1)]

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
        if chat.focus.kind == "fact" and ctx.raw_is_segment and _TAKE_BACK.search(ctx.plain) and chat.memory.forget(chat.focus.relation):
            return Result(chat.say("taken_back"), data={"deleted": True, "focus": {"kind": "", "subject": "", "relation": "", "value": ""}})
        m = _FORGET_THING.match(ctx.plain)
        if m and self._stored(chat, m.group("k")):
            chat.memory.forget(*self._stored(chat, m.group("k")))
            return Result(chat.say("forgotten_one"), data={"deleted": True})
        m = _FORGET_ONE.match(ctx.plain)
        if m:
            n = sum(chat.memory.forget(k) for k in _KIND[m.group("k")])
            return Result(chat.say("forgotten_one") if n else chat.say("dont_remember"))
        m = None if chat.is_group else _SHARE.match(ctx.plain)
        if m:
            allow = not m.group("no")
            n = sum(chat.memory.share(k, allow) for k in self._stored(chat, m.group("k")))
            return Result(chat.say(("shared_on" if allow else "shared_off") if n else "dont_remember", x=chat.join(f.value for f in chat.memory.recall(self._stored(chat, m.group("k"))[0], 1))))
        if _PROFILE_NO.search(ctx.plain) or _PROFILE_OK.search(ctx.plain):
            allow = not _PROFILE_NO.search(ctx.plain)
            chat.allow_profiling(allow)
            return Result(chat.say("profiling_on" if allow else "profiling_off"))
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
        if kind == "humor":
            return Result(chat.say("humor_off" if value == "جدی" else "humor_on"), data={"stored": True})
        data = {"stored": True, "kind": kind, "fact_type": TYPES.get(base(kind), "other")}
        if base(kind) != "note":
            data["focus"] = {"kind": "fact", "subject": "", "relation": kind, "value": value}      # «نه، مکس بود» corrects this one
        if state == "changed":
            return Result(chat.say("corrected" if ":" in kind else "updated", x=value), data=data)
        if state == "known" and base(kind) != "like":
            return Result(chat.say("known", x=value), data=data)
        return Result(chat.say(_REPLY.get(base(kind), "noted_fact"), x=value), data=data)
