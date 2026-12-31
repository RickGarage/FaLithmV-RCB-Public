# -*- coding: utf-8 -*-
"""Algorithm(25): جمله‌هایی که فقط با حرفِ قبلی معنا دارند

«چرا؟»، «منظورت چیه؟»، «چطور حلش کنم؟»، «خب بعدش چی؟» به آخرین حرفِ خودِ ربات یا کاربر برمی‌گردند؛ «چرا رضا نمیاد؟» به
حرفِ رضا در همین گروه. اگر چیزی برای برگشتن نباشد کنار می‌رود تا الگوریتم ۱۲ بپرسد. هیچ‌وقت وب را نمی‌گردد.
"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import L, plain
from falithmv.followup import bare_act
from falithmv.situations import situation, valence
from falithmv.segmenter import classify
from rcb.profile import NAMES

# «چی بپوشم؟»، «چند ساعت بخونم؟»: advice about something the person will do
_ADVICE = re.compile(rf"(?<![{L}])(?:چی|چطور|چطوری|چجوری|چند|چقدر|کجا|کی|چه)(?![{L}]).*(?<![{L}])ن?ب[{L}]{{2,}}م(?![{L}])|(?<![{L}])(?:بهش|باهاش|ازش)(?![{L}]).*(?:ندم|بدم|نزنم|بزنم|نکنم|بکنم)|دیگه .*ن(?:دم|رم|کنم|زنم)$")
_THIRD = re.compile(rf"(?<![{L}])(?:کنه|بکنه|کنن|باید بکنه)(?![{L}])")
_ABOUT = re.compile(rf"(?<![{L}])(?:چرا|چشه|چی ?شده|چی شد|کجاست|کجا رفت|چی گفت|چی میگه|کجا|کی|ساعت چند|چی|قبول میشه|میاد|نمیاد)(?![{L}])")
_SCENE = re.compile(rf"(?<![{L}])(?:قراره|قرار شد|قرار بود|بریم|میریم|برنامه چیه)(?![{L}])")
_LOST = re.compile(r"(?:رد|مردود) شد(?:م|یم)|افتادم|قبول نشد(?:م|یم)|مشروط شدم")
_JOKES = {"joke", "laugh", "joke_bad"}


def direct(text):
    """Advice for somebody else: «بهش بگو: ...»."""
    return "بهش بگو: " + text


class ContextFollowUp(BaseAlgorithm):
    number = 25
    name = "context"
    intent = "conversation"
    ceiling = 0.96
    description = "ادامه‌ی گفتگو: چرا، منظورت چیه، بعدش چی، چیکار کنم؛ از روی حرف‌های همین گفتگو"
    priority = 27

    # ------------------------------------------------------------ what the sentence points at
    @staticmethod
    def _told(ctx):
        """The statements before this one, newest first: earlier in the same message, then earlier messages."""
        chat, raw = ctx.chat, plain(ctx.raw)
        before = [ctx.raw[:200]] if len(raw.split()) > len(ctx.plain.split()) + 1 else []
        return before + [t for t in chat.said_before() if not bare_act(t)]

    @staticmethod
    def _member(ctx):
        """(id, name) of another member the question names."""
        for w in ctx.plain.split() if ctx.chat.is_group else ():
            member = ctx.chat.find_member(w) if len(w) >= 2 and (w in NAMES or len(w) >= 3) else None
            if member and not ctx.chat.is_me(member):
                return member, w
        return None

    def _find(self, ctx):
        """(way, payload) or None."""
        chat, act = ctx.chat, ctx.extra["act"]
        if not act:
            if ctx.kind == "statement":
                return None
            who = self._member(ctx) if _ABOUT.search(ctx.plain) else None
            if who:
                said = chat.heard(ctx.plain, member=who[0])
                return ("quote", (who[1], said[1])) if said else None
            if chat.is_group and _SCENE.search(ctx.plain):
                said = chat.heard(ctx.plain, least=1)
                return ("quote", (chat.alias(said[0]) or "یکی از بچه‌ها", said[1])) if said and not chat.is_me(said[0]) else None
            if _ADVICE.search(ctx.plain):
                # the topic is in the question itself («چی بخورم خوابم ببره»), or in what was told before
                s = situation(ctx.plain) or (next(filter(None, map(situation, self._told(ctx)[:3])), None) if ctx.extra.get("original", ctx.segment) == ctx.segment else None)
                return ("situation", (s, "fix", False)) if s else None
            return None
        reply = chat.last_reply()
        if act == "mean":
            return ("mean", reply) if reply else ("silent", None)
        told = self._told(ctx)
        said = (reply or {}).get("said", {})
        if act == "why" and said.get("because") and not re.search(r"(?:شد|شده|میشه|بود)$", ctx.plain):
            return "because", said["because"]
        if act == "over":
            return ("over", told[0]) if told and classify(told[0]) == "statement" else None
        s = next(filter(None, map(situation, told[:3])), None)
        if not s and _THIRD.search(ctx.plain):
            s = next(filter(None, map(situation, chat.others_said())), None)
            return ("situation", (s, act, True)) if s else None
        if s:
            return "situation", (s, act, False)
        if act == "why" and reply:
            return "why_reply", reply
        if act == "why" and told and classify(told[0]) == "statement":
            return "why_told", told[0]
        return ("advice", told[0]) if act in ("fix", "next", "if", "say", "right") and told and classify(told[0]) == "statement" else None

    def match(self, ctx):
        if not ctx.chat or not ctx.plain or ctx.greeting_only:
            return 0.0
        found = ctx.extra["follow"] = self._find(ctx)
        return 0.0 if not found else 0.96 if ctx.extra["act"] else 0.92

    # ------------------------------------------------------------ the answer
    def run(self, ctx):
        chat = ctx.chat
        way, x = ctx.extra["follow"]
        data = {"key": "context:" + way}
        if way == "quote":
            return Result(chat.say("quoted", n=x[0], x=x[1].strip()[:160]), 0.8, data=data)
        if way == "situation":
            s, act, other = x
            text = self._advice(ctx, s, act)
            return Result(direct(text) if other else text, 0.75, data={**data, "topic": s["id"], "because": s["why"][0]})
        if way == "because":
            return Result(x, 0.8, data=data)
        if way == "mean":
            return Result(self._explain(ctx, x), 0.8, data=data)
        if way == "why_reply":
            return Result(self._reason(ctx, x), 0.7, data=data)
        if way == "silent":
            return Result(chat.say("mean_nothing"), 0.4, data=data)
        if way == "over":
            return Result(chat.say("over", x=x.strip(" .!؟")[:80]), 0.5, data=data)
        # the topic is unknown: name it instead of pretending to know the answer
        return Result(chat.say("why_unknown" if way == "why_told" else "advice_unknown", x=x.strip(" .!؟")[:80]), 0.4, data=data)

    @staticmethod
    def _advice(ctx, s, act):
        told = ctx.plain
        if s.get("lost") and act in ("fix", "next") and any(_LOST.search(plain(m)) for m in ContextFollowUp._told(ctx)[:2]):
            act = "lost"                                       # it is over: «بیشتر بخون» would be advice for the day before
        tip = next((t for rx, t in s.get("tips", ()) if re.search(rx, told)), "") or \
            (next((t for rx, t in s.get("tips", ()) if any(re.search(rx, plain(m)) for m in ContextFollowUp._told(ctx)[:2])), "") if act == "fix" else "")
        if tip and act != "lost":
            return tip
        if act == "why" and s.get("broke") and re.search(r"شد|شده|میشه", told):
            act = "broke"
        options = s.get(act) or s.get({"next": "fix", "if": "fix", "say": "fix", "right": "why", "broke": "why"}.get(act, "fix")) or s["fix"]
        return options[ctx.chat.pick(f"{s['id']}:{act}", options)]

    @staticmethod
    def _explain(ctx, reply):
        """«منظورت چیه؟» about the bot's last message."""
        chat, said, text = ctx.chat, reply["said"], reply["text"].strip()
        short = text if len(text) <= 90 else text[:90].rsplit(" ", 1)[0] + "…"
        if said.get("key") in _JOKES:
            return chat.say("mean_joke")
        if said.get("mean"):
            return said["mean"]
        if said.get("intent") == "clarify" or said.get("key") == "clarify":
            return chat.say("mean_clarify")
        if said.get("key") == "cannot_tell":
            return chat.say("mean_cannot")
        if said.get("intent") == "servers":
            return chat.say("mean_server", x=short)
        s = next(filter(None, map(situation, chat.said_before(4))), None)
        if s and s["label"]:
            return chat.say("mean_topic", t=s["label"], x=short)
        told = next((t for t in chat.said_before(4) if not bare_act(t) and classify(t) == "statement"), "")
        return chat.say("mean_told", t=told.strip(" .!")[:70], x=short) if told else chat.say("mean_plain", x=short)

    @staticmethod
    def _reason(ctx, reply):
        chat, said = ctx.chat, reply["said"]
        if said.get("key") in _JOKES:
            return chat.say("mean_joke")
        source = chat.focus.source
        if said.get("intent") == "knowledge":
            return chat.say("why_source", d=source) if source else chat.say("why_not_known")
        if said.get("intent") in ("user_recall", "user_memory"):
            return chat.say("why_told_me")
        if said.get("intent") in ("privacy", "security", "limits"):
            return chat.say("why_limits")
        told = next((t for t in chat.said_before(4) if not bare_act(t)), "")
        if told and valence(told) and classify(told) == "statement":
            return chat.say("why_unknown", x=told.strip(" .!؟")[:80])
        return chat.say("why_said", t=told.strip(" .!؟")[:70]) if told else chat.say("why_plain")
