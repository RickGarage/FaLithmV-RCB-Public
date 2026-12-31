# -*- coding: utf-8 -*-
"""Algorithm(14): یاد گرفتن، اصلاح و پاک کردنِ چیزهایی که کاربر درباره‌ی خودش می‌گوید"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import L, plain
from falithmv.security import deletes_own_data
from rcb.facts import TYPES, base
from rcb import things
from rcb.phrases import phrase
from rcb.profile import doubted, extract_all

_FORGET = re.compile(r"(?:هر ?چی|همه چی|همه چیز|اطلاعات|چیزایی|حافظه)[^؟]{0,30}(?:ازم|از من|من|م)[^؟]{0,25}(?:پاک کن|حذف کن|فراموش کن)|"
                     r"^(?:منو|من رو) (?:فراموش کن|از حافظه ?ت پاک کن)|^فراموشم کن")
_YES = re.compile(r"^(?:آره|اره|بله|بلی|پاک کن|مطمئنم|حتما|اوکی|باشه|yes)(?: (?:پاک کن|مطمئنم|دیگه))*$")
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

_REPLY = {"note": "noted", "city": "noted_city", "pet": "noted_pet", "like": "ack_like", "favorite": "ack_like", "game": "ack_like", "hobby": "ack_like", "goal": "noted_goal",
          "birthday": "noted_date", "friend": "noted_person", "collaborator": "noted_person", "helper": "noted_person", "relative": "noted_person", "skill": "noted_skill", "workplace": "noted_work"}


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
        if deletes_own_data(ctx.plain) or any(rx.search(ctx.plain) for rx in (_FORGET, _NAME_NO, _NAME_OK, _PROFILE_NO, _PROFILE_OK)):
            return 0.97
        if ctx.chat.focus.kind == "fact" and ctx.raw_is_segment and _TAKE_BACK.search(ctx.plain) and ctx.chat.memory.recall(ctx.chat.focus.relation, 1):
            return 0.98
        ctx.extra["drop"] = self._to_drop(ctx)
        if ctx.extra["drop"] is not None:
            return 0.98
        m = None if ctx.chat.is_group else _SHARE.match(ctx.plain)
        if m and self._stored(ctx.chat, m.group("k")):
            return 0.97
        ctx.extra["facts"] = extract_all(ctx.segment, ctx.raw)
        if ctx.kind != "question" and not ctx.raw_is_segment:
            # «دو تا داداش دارم، علی و حسین»: a part that says something only together with the rest of the message
            here, own = plain(ctx.segment), ctx.extra["facts"]
            ctx.extra["facts"] = own + [f for f in extract_all(ctx.raw) if f not in own and plain(f[1]) in here and f[0] not in {k for k, _, _ in own}]
        focus = ctx.chat.focus
        if focus.kind == "fact" and things.meant(ctx.segment, ctx.raw) == "":
            new = things.fixed(ctx.raw, focus.relation, focus.value) or things.fixed(ctx.segment, focus.relation, focus.value)
            known = {k for k, _, _ in ctx.extra["facts"]}
            if new and (not known or known == {"name"} and focus.relation != "name"):
                kind = "pet:" + focus.value if focus.relation == "has_pet" else focus.relation      # «یه گربه دارم», «اسمش ملوسه»
                ctx.extra["facts"] = [(kind, new, 0.9)]
                return 0.97
        if not ctx.extra["facts"] and doubted(ctx.segment, ctx.raw):
            ctx.extra["unsure"] = True                      # it is acknowledged and not kept
            return 0.93
        return (0.96 if ":" in ctx.extra["facts"][0][0] else 0.9) if ctx.extra["facts"] else 0.0

    @staticmethod
    def _to_drop(ctx):
        """Kinds somebody wants forgotten; [] when that is asked but nothing is known; None when the message is about something else."""
        rest = things.dropped(ctx.plain)
        if rest is None:
            return None
        memory, focus = ctx.chat.memory, ctx.chat.focus
        if rest in ("", "اینو", "اونو", "این رو", "همینو", "اینی گفتم", "چیزی گفتم", "حرفم", "آخری", "اون", "همین") and focus.kind == "fact":
            return [focus.relation]
        kinds = things.drop_kinds(rest)
        if kinds:
            return [k for k in kinds if memory.recall(k, 1)]
        found = memory.search(rest, 1) if rest and re.search(r"م(?: |$)", rest) else []
        return [found[0].kind] if found else None

    @staticmethod
    def _stored(chat, noun):
        """Kinds stored about a noun: «سگ» -> pet:سگ, pet_age:سگ; «رنگ» -> favorite:رنگ."""
        return [k for k in dict.fromkeys((*things.kinds_for(noun), "pet_age:" + noun, "favorite:" + noun)) if chat.memory.recall(k, 1)]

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
        if _FORGET.search(ctx.plain) or deletes_own_data(ctx.plain):
            return Result(chat.say("forget_confirm"), data={"pending": "forget"})
        if chat.focus.kind == "fact" and ctx.raw_is_segment and _TAKE_BACK.search(ctx.plain) and chat.memory.forget(chat.focus.relation):
            return Result(chat.say("taken_back"), data={"deleted": True, "focus": {"kind": "", "subject": "", "relation": "", "value": ""}})
        if ctx.extra.get("drop") is not None:
            n = chat.memory.forget(*ctx.extra["drop"])
            if n and "name" in ctx.extra["drop"]:
                chat.set_name("")
            return Result(chat.say("forgotten_one" if n else "dont_remember"), data={"deleted": bool(n), "focus": {"kind": "", "subject": "", "relation": "", "value": ""}})
        if ctx.extra.get("unsure"):
            return Result(chat.say("unsure_fact"), data={"stored": False, "unsure": True})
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
            if kind.partition(":")[0] in ("pet", "relative", "own", "thing"):       # «داداشم» replaces what was told about «برادرم»
                kind = next((k for k in things.kinds_for(kind.partition(":")[2]) if chat.memory.recall(k, 1)), kind)
            state = chat.memory.remember(kind, value, "explicit" if kind == "note" else "statement", conf)
            if state:
                kept.append((kind, value, state))
                if kind == "name":
                    chat.set_name(value)
        if not kept:
            return Result(chat.say("not_storable"), data={"stored": False})
        kind, value, state = kept[0]
        if len(kept) > 1 and not any(k in ("style", "humor") for k, _, _ in kept):       # several facts at once: say which ones arrived
            told = [phrase(f) for k, _, _ in kept for f in chat.memory.recall(k, 1)]
            return Result(chat.say("noted_many", x=chat.join(list(dict.fromkeys(told)))),
                          data={"stored": True, "kind": kind, "facts": len(kept), "focus": {"kind": "fact", "subject": "", "relation": kept[-1][0], "value": kept[-1][1]}})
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
