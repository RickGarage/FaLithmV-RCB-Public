# -*- coding: utf-8 -*-
"""Algorithm(18): یادآوریِ همین گفتگو — آخرین بحث، آخرین سؤال، منبعِ جواب قبلی"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.segmenter import classify

_LAST_Q = re.compile(r"(?:چی|چه سوالی|سوال ?(?:قبلی|آخر)(?:م|ی|یم)?)[^؟]{0,12}(?:پرسیدم|پرسیده بودم|چی بود)|آخرین سوالم")
_LAST_TOPIC = re.compile(r"(?:قبلا|آخرین بار|دفعه (?:قبل|پیش)|دیروز|دیشب|داشتیم|قبلی|قبل)[^؟]{0,20}(?:درباره چی|راجع به چی|در مورد چی|چی (?:میگفتیم|گفتیم|بود))|"
                         r"(?:(?:بحث|حرف|صحبت) (?:قبلی|آخر)(?:مون|یمون|ی)?|(?:آخرین|اخرین) (?:بحث|حرف|صحبت)(?:مون|امون|ی)?)[^؟]{0,10}(?:چی|چیه|یادته)|چی میگفتیم")
_SAID = re.compile(r"(?:یادته|یادت هست|یادت میاد)[^؟]{0,12}(?:چی|چیا) (?:گفتم|گفته بودم|میگفتم)|من چی (?:گفتم|گفته بودم)$")
_SOURCE = re.compile(r"منبع(?:ت|ش|تون)? ?(?:چیه|چی بود|کجاست|داری|بده|رو بده|رو بگو)|از کجا (?:میگی|میدونی|فهمیدی|آوردی)|^(?:مطمئنی|مطمئن هستی|واقعا مطمئنی)$")


class Conversation(BaseAlgorithm):
    number = 18
    name = "conversation"
    intent = "conversation"
    description = "یادآوری بحث قبلی و منبع جواب"
    priority = 26

    def match(self, ctx):
        t = ctx.plain
        return 0.96 if ctx.chat and (_SOURCE.search(t) or _LAST_Q.search(t) or _LAST_TOPIC.search(t) or _SAID.search(t)) else 0.0

    def run(self, ctx):
        chat, t = ctx.chat, ctx.plain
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
    def match_text(text):
        return bool(_LAST_Q.search(text) or _LAST_TOPIC.search(text) or _SOURCE.search(text) or _SAID.search(text))
