# -*- coding: utf-8 -*-
"""Algorithm(17): شناختِ گروه فعلی از روی پیام‌های خودش: موضوع‌ها، جو، آدم‌ها، ریپلای‌ها

هر جواب یک برآوردِ شمارشی با میزان اطمینان است. نظر درباره‌ی رفتارِ آدم‌ها در الگوریتم ۲۳ است.
"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import L
from rcb.insight import match_topic

_ABOUT = r"(?:درباره(?: ی)?|راجع به|در مورد|راجبه?|سر)"
_TALK = r"(?:حرف|صحبت|بحث|پیام|گپ|چت)"
_HERE = r"(?:گروه|گپ|اینجا|بچه ?ها)"
_RULES = [
    ("helpers", r"کی به کی[^؟]{0,12}کمک"),
    ("partners", rf"^(?:کی|کیا) (?:با|جواب) (?P<w>من|[{L}]{{2,15}}) (?:بیشتر|زیاد|خیلی)[^؟]{{0,12}}(?:حرف|جواب|شوخی|چت|گپ)|^(?P<w2>[{L}]{{2,15}}) (?:بیشتر |زیاد )?با (?:کی|کیا) (?:بیشتر |زیاد )?(?:حرف|شوخی|چت|گپ|رفیق)"),
    ("disagree", r"(?:کی با کی|کیا با هم|کدوما با هم|کیا)[^؟]{0,15}(?:دعوا|اختلاف|مخالف|مشکل دار|قهر|کل ?کل)"),
    ("collab", r"(?:کیا|کی با کی)[^؟]{0,15}(?:همکار|کار میکنن|کار میکنه|تیم|همکاری)"),
    ("pairs", r"(?:کیا|کی با کی|کدوما)[^؟]{0,25}با هم[^؟]{0,15}(?:حرف|صحبت|چت|گپ|رفیق|صمیمی)"),
    ("projects", rf"پروژه(?: ?های?)?[^؟]{{0,12}}{_HERE}|{_HERE}[^؟]{{0,25}}(?:پروژه|رو چی کار)"),
    ("mood", rf"(?:جو|فضا|حال ?و ?هوا)(?:ی|ش)? (?:این )?{_HERE}|{_HERE} (?:چجوریه|چطوریه|چه جوریه|چطور جاییه|چجور جاییه)"),
    ("terms", r"(?:تکیه ?کلام|تیکه ?کلام|شوخی(?: ?های?)? (?:داخلی|همیشگی|تکراری|معروف))|چی (?:مدام|زیاد|همش) تکرار"),
    ("who", rf"(?<![{L}])(?:کیا|کی|چه کسی)(?: ?ها)?(?![{L}])[^؟]{{0,20}}{_ABOUT} (?P<t>[^؟]{{2,30}}?) (?:بیشتر |زیاد )?(?:{_TALK}|میدونه|میدونن|بلده|بلدن|میگه|میگن|میپرسه)|"
            rf"(?<![{L}])(?:کی|کیا)(?: اینجا)? (?:بیشتر )?(?:از )?(?P<t2>[^؟]{{2,25}}?) (?:بلده|بلدن|سردرمیاره|سر در میاره|کار میکنه|کاره|حرف میزنه|حرف میزنن)"),
    ("said", r"^(?:کی|چه کسی) (?:بود (?:که )?)?(?:میگفت|گفت|گفته بود|گفته|نوشت|نوشته) (?:که )?(?P<s>.{3,80})$"),
    ("recent", rf"خلاصه[^؟]{{0,12}}(?:بحث|حرف|{_HERE}|چی)|(?:قبل از من|الان|امروز|دیشب|نبودم)[^؟]{{0,20}}چی (?:گفتید|گفتن|میگفتن|میگفتید|شد|بحث)|"
               rf"{_HERE} چه خبر(?:ه|ا)?$|(?:بحث|موضوع)(?: ?ی)? (?:الان|فعلی|امروز)"),
    ("topics", rf"(?:{_HERE}|ما)[^؟]{{0,30}}{_ABOUT} چی|{_ABOUT} چی (?:بیشتر |اینجا |معمولا )*{_TALK} (?:میزنیم|میزنید|میزنن|میکنیم|میکنید|میکنن|میشه)|"
               rf"(?:موضوع|تاپیک|بحث)[^؟]{{0,15}}{_HERE}|{_HERE}[^؟]{{0,15}}(?:موضوع|تاپیک)|(?:چه|چجور|چه جور|چه نوع) گروهی|{_HERE} (?:واسه|برای) چیه|{_HERE} چیه موضوع"),
    ("member", rf"^(?P<m>[{L}]{{2,15}}) [^؟]{{0,15}}{_ABOUT} چی[^؟]{{0,15}}(?:{_TALK}|میگه)|^(?P<m2>[{L}]{{2,15}}) (?:بیشتر )?چی (?:میگه|دوست داره|کار میکنه)$|"
               rf"^(?P<m3>[{L}]{{2,15}}) (?:کیه|رو میشناسی)$"),
]
_RULES = [(k, re.compile(p)) for k, p in _RULES]
_NOT_MEMBER = {"تو", "من", "ما", "شما", "این", "اون", "اینجا", "گروه", "گپ", "کی", "کیا", "فالیتم", "ربات", "قبلا", "الان", "بیشتر", "بگو", "راستی"}


class GroupInsightAlgo(BaseAlgorithm):
    number = 17
    name = "group_insight"
    intent = "group_insight"
    ceiling = 0.94
    description = "موضوع‌ها، جو و تعامل‌های دیدنیِ همان گروه"
    priority = 24

    def _find(self, ctx):
        for key, rx in _RULES:
            m = rx.search(ctx.plain)
            if not m:
                continue
            if key == "member":
                name = next(g for g in m.groupdict().values() if g)
                # «X کیه» فقط وقتی مربوط به گروه است که X واقعاً عضوِ شناخته‌شده باشد
                if name in _NOT_MEMBER or (m.group("m3") and not ctx.chat.find_member(name)):
                    continue
                return key, name
            if key == "said":
                return key, m.group("s").strip(" ؟!.")
            if key == "partners":
                name = m.group("w") or m.group("w2")
                if name != "من" and not ctx.chat.find_member(name):
                    continue
                return key, name
            if key == "who":
                return key, next(g for g in m.groupdict().values() if g).strip()
            return key, ""
        return "", ""

    def match(self, ctx):
        if not ctx.chat or not ctx.plain or ctx.kind == "statement":
            return 0.0
        key, arg = self._find(ctx)
        ctx.extra["group"] = (key, arg)
        if not key or (not ctx.chat.is_group and key in ("helpers", "partners", "who", "member", "said")):
            return 0.0
        return 0.94

    def run(self, ctx):
        chat = ctx.chat
        key, arg = ctx.extra["group"]
        if not chat.is_group:
            return Result(chat.say("not_in_group"))
        return getattr(self, "_" + key)(chat, arg)

    # ---- هر پرسش یک متد
    @staticmethod
    def _names(chat, ids):
        out = []
        for i in ids:
            n = "خودت" if chat.is_me(i) else chat.alias(i)
            out.append(n or "یکی از بچه‌ها که اسمش رو نمی‌دونم")
        return out

    @staticmethod
    def _hedge(conf):
        return " (نمونه‌م کمه، خیلی قطعی نگیرش)" if conf < 0.5 else ""

    def _est(self, chat, key, conf, **slots):
        return Result(chat.say(key, h=self._hedge(conf), **slots), conf, data={"estimate": True})

    def _helpers(self, chat, _):
        found = [e for e in chat.group("helpers") if all(chat.is_me(m) or chat.alias(m) for m in e.value)]
        if not found:
            return Result(chat.say("too_early"), 0.3)
        text = "؛ ".join(f"{a} جواب سؤالای {b} رو داده" for a, b in (self._names(chat, e.value) for e in found))
        return Result(chat.say("member_fact", x=text), found[0].confidence, data={"estimate": True})

    def _partners(self, chat, name):
        member = chat.my_id if name == "من" else chat.find_member(name)
        found = [e for e in chat.group("partners", member) if chat.is_me(e.value[0]) or chat.alias(e.value[0])]
        if not found:
            return Result(chat.say("too_early"), 0.3)
        parts = []
        for e in found[:2]:
            _, helps, jokes, heated = e.value
            how = " (بیشتر شوخی)" if jokes >= 2 and jokes >= helps else " (بیشتر کمک و سؤال)" if helps >= 2 else " (گاهی بحثشون می‌شه)" if heated >= 2.5 else ""
            parts.append(self._names(chat, [e.value[0]])[0] + how)
        return Result(chat.say("partners", x=chat.join(parts)), found[0].confidence, data={"estimate": True})

    def _topics(self, chat, _):
        top = chat.group("topics")
        if not top:
            return Result(chat.say("too_early"), 0.2)
        r = self._est(chat, "group_topics", top[0].confidence, x=chat.join([t.value for t in top]))
        kind = chat.group("kind")
        if kind and kind.value != "دورهمی" and kind.confidence >= 0.55 and not chat.brief:
            r.response += " " + chat.say("group_kind", x=kind.value)
        return r

    def _recent(self, chat, _):
        top = chat.recent_topics()
        if not top:
            return self._topics(chat, "")
        return Result(chat.say("group_recent", x=chat.join(top)), 0.6, data={"estimate": True})

    def _mood(self, chat, _):
        m = chat.group("mood")
        return Result(chat.say("mood_" + m.value), m.confidence, data={"estimate": True}) if m else Result(chat.say("too_early"), 0.2)

    def _projects(self, chat, _):
        ps = chat.group("topics", kind="project")
        return self._est(chat, "group_projects", ps[0].confidence, x=chat.join([p.value for p in ps])) if ps else Result(chat.say("too_early"), 0.2)

    def _terms(self, chat, _):
        ts = chat.group("topics", kind="joke") or chat.group("topics", kind="term")
        return self._est(chat, "group_terms", ts[0].confidence, x=chat.join([f"«{t.value}»" for t in ts[:3]])) if ts else Result(chat.say("too_early"), 0.2)

    def _who(self, chat, name):
        name = re.sub(r"^(?:رو|روی|با|از|سر) ", "", name)
        topic = match_topic(name)
        people = chat.group("talkers", topic) if topic else []
        if not people:                                    # not a known topic, or too few messages: look at the wording itself
            said = chat.who_said(name)
            if said:
                return self._est(chat, "topic_people", 0.3, t=topic or name, x=chat.join(list(dict.fromkeys(self._names(chat, said)))[:3]))
            return Result(chat.say("topic_people_none", t=topic or name), 0.3)
        names = list(dict.fromkeys(self._names(chat, [p.value for p in people])))
        return self._est(chat, "topic_people", people[0].confidence, t=topic, x=chat.join(names[:3]))

    def _said(self, chat, words):
        found = chat.who_wrote(words)
        if not found:
            return Result(chat.say("said_by_none"), 0.3)
        return Result(chat.say("said_by", x=self._names(chat, [found[0]])[0], q=found[1]), 0.8)

    def _member(self, chat, name):
        member = chat.find_member(name)
        if not member:
            return Result(chat.say("member_unknown", n=name), 0.3)
        top = chat.group("topics", member)
        if not top:
            return Result(chat.say("member_little", n=name), 0.3)
        return self._est(chat, "member_topics", top[0].confidence, n=name, x=chat.join([t.value for t in top[:3]]))

    def _people(self, chat, what, key, none):
        found = [e for e in chat.group(what) if all(chat.is_me(m) or chat.alias(m) for m in e.value[:2])]
        if not found:
            return Result(chat.say(none), 0.3)
        text = "؛ ".join(" و ".join(self._names(chat, e.value[:2])) for e in found)
        return Result(chat.say(key, x=text), found[0].confidence, data={"estimate": True})

    def _pairs(self, chat, _):
        return self._people(chat, "pairs", "pairs", "too_early")

    def _collab(self, chat, _):
        return self._people(chat, "collaborators", "collab", "too_early")

    def _disagree(self, chat, _):
        return self._people(chat, "disagreements", "disagree", "no_disagree")
