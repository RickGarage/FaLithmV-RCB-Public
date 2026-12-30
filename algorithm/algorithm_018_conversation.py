# -*- coding: utf-8 -*-
"""Algorithm(18): یادآوریِ همین گفتگو — آخرین بحث، آخرین سؤال، منبعِ جواب قبلی"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.segmenter import classify

_LAST_Q = re.compile(r"(?:چی|چه سوالی|سوال ?(?:قبلی|آخر)(?:م|ی|یم)?)[^؟]{0,12}(?:پرسیدم|پرسیده بودم|چی بود)|آخرین سوالم")
_LAST_TOPIC = re.compile(r"(?:قبلا|آخرین بار|دفعه (?:قبل|پیش)|دیروز|دیشب|داشتیم|قبلی|قبل)[^؟]{0,20}(?:درباره چی|راجع به چی|در مورد چی|چی (?:میگفتیم|گفتیم|بود))|"
                         r"(?:(?:بحث|حرف|صحبت) (?:قبلی|آخر)(?:مون|یمون|ی)?|(?:آخرین|اخرین) (?:بحث|حرف|صحبت)(?:مون|امون|ی)?)[^؟]{0,10}(?:چی|چیه|یادته)|چی میگفتیم")
_WHEN = [(w, re.compile(rf"(?<![آ-ی]){w}(?![آ-ی])"), a, b) for w, a, b in (("پریروز", 2, 1), ("دیروز", 1, 0), ("دیشب", 1, 0), ("امروز", 0, -1), ("هفته ?(?:ی)? (?:پیش|قبل|گذشته)", 13, 6), ("چند روز پیش", 5, 1))]
_TALKED = re.compile(r"(?:درباره|راجع به|در مورد|راجب|از|سر)(?: ?ی)? (?:چی|چیا)[^؟]{0,20}(?:حرف|صحبت|بحث|گفتیم|میگفتیم|گفتم)|(?:چی|چیا) (?:میگفتیم|گفتیم|گفتم|گفته بودم|میگفتم)|(?:حرف|بحث|صحبت)(?:مون|امون)? (?:درباره ?(?:ی)? )?چی بود")
_TEHRAN = 12600
_SAID = re.compile(r"(?:یادته|یادت هست|یادت میاد)[^؟]{0,12}(?:چی|چیا) (?:گفتم|گفته بودم|میگفتم)|من چی (?:گفتم|گفته بودم)$")
_SOURCE = re.compile(r"منبع(?:ت|ش|تون)? ?(?:چیه|چی بود|کجاست|داری|بده|رو بده|رو بگو)|از کجا (?:میگی|میدونی|فهمیدی|آوردی)|^(?:مطمئنی|مطمئن هستی|واقعا مطمئنی)$")


class Conversation(BaseAlgorithm):
    number = 18
    name = "conversation"
    intent = "conversation"
    ceiling = 0.96
    description = "یادآوری بحث قبلی و منبع جواب"
    priority = 26

    def match(self, ctx):
        t = ctx.plain
        return 0.96 if ctx.chat and (self._when(t) or _SOURCE.search(t) or _LAST_Q.search(t) or _LAST_TOPIC.search(t) or _SAID.search(t)) else 0.0

    def run(self, ctx):
        chat, t = ctx.chat, ctx.plain
        when = self._when(t)
        if when:
            return self._at(chat, t, *when)
        if _SOURCE.search(t):
            f = chat.focus
            return Result(chat.say("source", d=f.source)) if f.source else Result(chat.say("no_source"), 0.4)
        if _LAST_Q.search(t):
            for m in chat.history(40, mine=True):
                if classify(m["text"]) in ("question", "request") and not self.match_text(m["text"]):
                    return Result(chat.say("last_question", x=m["text"][:120]))
            return Result(chat.say("dont_remember"), 0.4)
        if _SAID.search(t):
            said = next((m["text"] for m in chat.history(12, mine=True) if not self.match_text(m["text"]) and len(m["text"].split()) > 1), "")
            return Result(chat.say("last_said", x=said[:120])) if said else Result(chat.say("dont_remember"), 0.4)
        topics = [chat.focus.subject] if chat.focus.subject else chat.recent_topics(mine=not chat.is_group)
        return Result(chat.say("last_topic", x=chat.join(topics))) if topics else Result(chat.say("dont_remember"), 0.4)

    @staticmethod
    def _when(t):
        """(word, days back from, days back to) for «دیروز درباره چی حرف زدیم؟»."""
        if not _TALKED.search(t):
            return None
        return next(((m.group(), a, b) for _, rx, a, b in _WHEN for m in [rx.search(t)] if m), None)

    @staticmethod
    def _at(chat, t, word, start, end):
        midnight = (chat.now + _TEHRAN) // 86400 * 86400 - _TEHRAN
        since, until = midnight - start * 86400, midnight - end * 86400
        mine = bool(re.search(r"گفتم|گفته بودم|میگفتم|(?<![آ-ی])من(?![آ-ی])", t)) or not chat.is_group
        topics, said = chat.topics_between(since, until, mine), chat.said_between(since, until)
        if topics and not re.search(r"گفتم|گفته بودم|میگفتم", t):
            return Result(chat.say("talk_when", w=word, x=chat.join(topics)))
        if said and mine:
            return Result(chat.say("talk_said", w=word, x=said[0][:120]))
        return Result(chat.say("talk_when", w=word, x=chat.join(topics)) if topics else chat.say("talk_when_none", w=word), 0.4)

    @staticmethod
    def match_text(text):
        return bool(_LAST_Q.search(text) or _LAST_TOPIC.search(text) or _SOURCE.search(text) or _SAID.search(text))
