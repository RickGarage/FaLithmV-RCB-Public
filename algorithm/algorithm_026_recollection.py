# -*- coding: utf-8 -*-
"""Algorithm(26): جوابِ سؤال‌هایی که جوابشان در حرف‌های قبلیِ خودِ همین شخص است؛ فقط نقل قول، نه برداشت"""
from falithmv.base import BaseAlgorithm, Result


class Recollection(BaseAlgorithm):
    number = 26
    name = "recollection"
    intent = "conversation"
    ceiling = 0.968
    description = "پیدا کردنِ حرفِ قبلیِ کاربر در همین گفتگو، از روی معنا و زمانِ سؤال"
    priority = 27

    def match(self, ctx):
        if not ctx.chat or not ctx.plain or ctx.greeting_only:
            return 0.0
        query, found = ctx.chat.recollect(ctx.segment, ctx.kind)
        ctx.extra["recollected"] = query, found
        if found:
            return 0.968 if query.said else 0.962       # a stored fact answers better than a quotation
        # nothing was found: only a question that itself says «I told you» is answered with «you did not»
        return 0.965 if query and query.said and (query.wants or not query.vague) else 0.0

    def run(self, ctx):
        chat, (query, found) = ctx.chat, ctx.extra["recollected"]
        if not found:
            facts = [] if query.vague else chat.memory.search(ctx.plain, 1)
            if facts:
                return None                              # something they told is stored: the algorithm for that answers
            return Result(chat.say("talk_when_none", w=query.word) if query.word else chat.say("recall_missing" if not query.vague else "dont_remember"), 0.4, data={"missing": "said"})
        if len(found) > 1:
            return Result(chat.say("you_wrote_many", x=chat.join([f"«{t[:120]}»" for t in found])), 0.8, data={"recollected": len(found)})
        text = found[0][:160]
        topics = chat.topics_since(*query.span) if query.talk and query.span else []
        if topics:                                       # the subject first, then what they said about it
            return Result(chat.say("talk_when", w=query.word, x=chat.join(topics)) + f" گفتی «{text}».", 0.8, data={"recollected": 1})
        key = "yes_you_wrote" if not query.wants and query.said else "you_wrote"
        return Result(chat.say(key, x=text) if not query.word or key != "you_wrote" else chat.say("talk_said", w=query.word, x=text), 0.8, data={"recollected": 1})
