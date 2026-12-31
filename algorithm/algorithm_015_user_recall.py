# -*- coding: utf-8 -*-
"""Algorithm(15): جواب از حافظه‌ی شخصی: «اسمم چیه؟»، «اسم سگم چی بود؟»، «چی ازم یادته؟»

ترتیبِ جستجو: کلیدِ دقیق ← ضمیر (چیزی که همین الان حرفش بود) ← واژه‌های مشترک. پرسشِ آدم درباره‌ی خودش هیچ‌وقت به وب نمی‌رود.
درباره‌ی عضوِ دیگر فقط چیزی گفته می‌شود که خودش در همین گروه گفته باشد.
"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import L, plain, stem, terms
from falithmv.need import is_yours
from rcb.facts import base
from rcb.phrases import THIRD, phrase, yours
from rcb.profile import VULGAR
from rcb.selftalk import wanted
from rcb.things import asked, kind_of, kinds_for
from rcb.words import FAMILY, FRIENDS, NAMES, PETS

_WHAT = r"(?:چی|چیه|چیا|چه|کجا|کجاست|یادته|یادت|میدونی|بلدی|بود|کدوم)"
_RULES = [
    ("name", rf"(?:اسمم|اسم من) (?:رو )?{_WHAT}|^اسم(?:م| من|منو| منو) (?:رو )?بگو|^اسممو بگو|^من کی(?:م|ام| هستم)$|(?:منو|من رو) (?:چی|به چه اسمی) صدا |منو میشناسی|میدونی من کیم"),
    ("thing:لقب", rf"(?:بهم|به من|منو) (?:چی|چه|به چی) (?:میگ(?:ن|ه)|صدا میکنن)|لقبم {_WHAT}"),
    ("city", rf"خونه ?(?:م|مون|ی ?ما) کجا(?:ست|س| بود)?|^(?:من )?کجا (?:زندگی میکنم|میشینم)|شهر(?:م| من) {_WHAT}|اهل کجام"),
    ("workplace", r"کجا (?:کار (?:میکنم|میکردم)|شاغلم|استخدامم)$|محل کارم (?:کجاست|چی|کجا)"),
    ("job", rf"(?:شغلم|شغل من|کارم) {_WHAT}|(?:من )?چی ?کاره ?(?:م|ام|هم|هام|بودم)(?![آ-ی])"),
    ("age", rf"^(?:من )?(?:یادته |میدونی )?(?:من )?چند سالم(?:ه|ه الان| بود)?$|سنم {_WHAT}"),
    ("birthday", rf"(?:تولدم|تولد من) (?:کی|{_WHAT}|چندم)|کی به دنیا اومدم"),
    ("skill", r"(?:من )?(?:چی|چیا|چه (?:کاری|زبونی|مهارتی)) (?:رو )?بلد(?:م| بودم)|مهارت(?:م|ام|هام) (?:چی|چیه|چیا)"),
    ("game", r"(?:من )?(?:چی|چه بازی ?(?:ای|هایی|یی)?) (?:رو )?(?:بیشتر |معمولا )?بازی می ?(?:کنم|کردم)|چه بازی ?(?:ای|هایی|یی)? (?:رو )?می ?کنم|چه گیمی میزنم"),
    ("goal", rf"(?:هدفم|هدف من|آرزوم) {_WHAT}|میخواستم چی ?کار کنم|میخواستم چی (?:بشم|بخرم|بسازم|یاد بگیرم)|میخواستم چیکاره بشم"),
    ("hobby", rf"(?:سرگرمیم|تفریحم) {_WHAT}|(?:تو )?وقت (?:آزاد|بیکاری)م (?:چیکار|چی کار)"),
    ("habit", r"(?:هر روز|هر هفته|هر شب|معمولا) (?:چیکار|چی کار|چی) (?:میکنم|میکردم)|عادت(?:م|ام|هام) (?:چی|چیه)"),
    ("friend", r"(?:دوستم|رفیقم|دوستام|رفیقام|بهترین دوستم) (?:کیه|کیا|کی بود|کین|کی)|اسم دوست(?:م|ام|هام) (?:چی|چیه)|با کی (?:دوستم|رفیقم)"),
    ("collaborator", r"(?:همکارم|هم ?تیمیم|شریکم) (?:کیه|کی بود)|با کی (?:همکاری|کار) می ?(?:کنم|کردم)"),
    ("helper", r"(?<![آ-ی])(?:کی|کیا)[^؟]{0,12}(?:کمکم|بهم کمک|به من کمک) (?:میکنه|میکرد|میکنن)"),
    ("trait", r"(?:من )?چه ?جور آدمی(?:م| بودم|ام) (?:گفته بودم|گفتم)|خودمو چی معرفی"),
    ("has_pet", r"(?:من )?چه (?:حیوونی|حیوون ?خونگی(?: ?ای)?|پتی) (?:دارم|داشتم)"),
    ("like", r"^(?:من )?(?:به |از )?(?:چی|چیا|چه ?چیز(?:ی|ایی|هایی)?) (?:رو )?(?:دوست داشتم|علاقه داشتم|خوشم میومد)|^(?:من )?(?:به |از )?(?:چی|چیا) (?:رو )?(?:دوست دارم|علاقه دارم|خوشم میاد)|(?:علاقه ?ها?م|علایقم) (?:چی|چیه|چیا|یادته)|به چی علاقه دارم"),
    ("dislike", r"^(?:من )?از (?:چی|چیا) (?:بدم میاد|متنفرم|خوشم نمیاد)"),
    ("all", r"(?:چی|چیا|چه چیزی)[^؟]{0,20}(?:ازم|از من|درباره ?(?:ی )?من|راجع به من|در مورد من)|(?:ازم|از من|درباره ?(?:ی )?من|راجع به من|در مورد من)[^؟]{0,15}(?:چی|چیا)|"
            r"گفته بودم یادت|یادداشتام"),
    ("talk", r"من[^؟]{0,20}(?:درباره|راجع به|در مورد) چی[^؟]{0,10}(?:حرف|صحبت|پیام)"),
]
# «اسم سگم چی بود؟»، «سگم اسمش چیه؟»، «سگم چند سالشه؟»، «رنگ مورد علاقه‌م چیه؟»
_ASKED = r"(?:رو )?(?:چی|چیه|چی بود|چی هست|یادته|یادت هست|یادت میاد|میدونی|بلدی|بگو|رو بگو|چی گذاشتم)(?: چی بود| چیه| بود)?(?: دیگه)?"
_POSS = r"(?:م|مون| من| ما)"
_KEYED = [(k, re.compile(p)) for k, p in (
    ("age", rf"^(?:راستی )?(?P<k>{PETS}){_POSS} چند (?:سال|ماه)(?:شه|ه|ش بود|شه الان)?$|^سن (?P<k2>{PETS}){_POSS} {_ASKED}$"),
    ("favorite", rf"^(?:راستی )?(?P<k>[{L}]{{2,12}}) (?:(?:مورد علاقه|محبوب)(?:ی من| ?ی ?م| ?ام|م| من)|مورد علاقم) {_ASKED}$|^چه (?P<k2>[{L}]{{2,12}}?)(?:ی|ی رو) (?:رو )?(?:دوست داشتم|دوست دارم|طرفدارم)$"),
    ("name", rf"^(?:راستی )?اسم (?P<k>حیوون(?: خونگی)?|پت|بهترین دوست){_POSS} {_ASKED}$"))]
_NOT_THING = {"من", "تو", "خود", "کاربری", "گروه", "پروژه", "کانال", "ربات"}
# «اسم سگ علی چیه؟»، «علی چی دوست داره؟»، «تولد سارا کیه؟»
_OTHERS = [(k, re.compile(p)) for k, p in (
    ("name", rf"^(?:راستی )?اسم (?P<k>{PETS}|{FAMILY}|{FRIENDS}|[{L}]{{2,12}}) ?(?:ی )?(?P<n>[{L}]{{2,15}}) (?:چی|چیه|چی بود|چی هست)$|^(?P<n2>[{L}]{{2,15}}) اسم (?P<k2>{PETS}|[{L}]{{2,12}}?)ش (?:چی|چیه|چی بود)$"),
    ("has_pet", rf"^(?P<n>[{L}]{{2,15}}) (?:چه (?:حیوونی|حیوون ?خونگی(?: ?ای)?|پتی)) (?:داره|داشت)$"),
    ("game", rf"^(?P<n>[{L}]{{2,15}}) (?:چی|چه بازی ?(?:ای|یی|هایی)?) (?:بیشتر )?بازی میکنه$"),
    ("like", rf"^(?P<n>[{L}]{{2,15}}) (?:چی|چیا|به چی|از چی|چه چیزی) (?:رو )?(?:دوست داره|علاقه داره|خوشش میاد|دوست داشت)$"),
    ("job", rf"^(?P<n>[{L}]{{2,15}}) (?:چیکارهست|چیکاره ?ست|شغلش (?:چی|چیه))$"),
    ("city", rf"^(?P<n>[{L}]{{2,15}}) (?:اهل کجاست|بچه کجاست|کجا زندگی میکنه)$"),
    ("skill", rf"^(?P<n>[{L}]{{2,15}}) (?:چی|چیا) بلده$"))]
_IT = re.compile(rf"^(?:راستی |خب )?(?:اسمش|اسم اون|چی بود اسمش|اسمشو|چی بود) ?(?:{_ASKED})?$|^چند سالش(?:ه|ه الان| بود)$")
_ME = re.compile(r"(?<![آ-ی])(?:من|منو|برام|واسم|خودم)(?![آ-ی])|[آ-ی]{2,}(?:دارم|بودم|هستم|دم|تم)(?![آ-ی])")
_SELF = re.compile(rf"(?<![{L}])(?:من|منو|برام|خودم|دارم|داشتم|بودم|میکنم|میرم)(?![{L}])|[{L}]{{2,}}(?:داشتم|دارم|بودم|میکردم|میکنم)(?![{L}])|[{L}]{{2,}}م (?:چی|چیه|کی|کیه|کجا|کجاست|چند)")
_ASKED_WORD = re.compile(r"(?<![آ-ی])(?:چی|چیه|چه|چند|کی|کیه|کجا|کجاست|کدوم|یادته|چیکارهم?)(?![آ-ی])")
# «دیروز ناهار چی خوردم», «کلیدمو کجا گذاشتم»: only they can know, unless they said it here
_OWN_PAST = re.compile(r"^(?!.*(?<![آ-ی])(?:چرا|چطور|چطوری|چجوری|چه|مگه|تو|اگه)(?![آ-ی])).*(?<![آ-ی])(?:چی|چیا|کجا|کی|کیو|چند تا|چندتا|چقدر|کدوم)(?![آ-ی]).* ?(?:خورد|رفت|گذاشت|خرید|دید|خوابید|پوشید|زد|گرفت|داد|برد|آورد|اومد|برگشت|نوشت|خوند|پخت|انداخت|پارک کرد|قایم کرد|خرج کرد|گم کرد|بیدار شد)(?:م|ه بودم|یم)$")
_VAGUE = {"دارم", "داشتم", "بودم", "هستم", "گفتم", "کردم", "یادته", "یادت", "میدونی"}
_RULES = [(k, re.compile(p)) for k, p in _RULES]


class UserRecall(BaseAlgorithm):
    number = 15
    name = "user_recall"
    intent = "user_recall"
    ceiling = 0.97
    description = "بازیابیِ امنِ حافظه‌ی همان کاربر در همان گفتگو"
    priority = 21

    @staticmethod
    def _key(ctx):
        return next((k for k, rx in _RULES if rx.search(ctx.plain)), "")

    @staticmethod
    def _noted(ctx):
        """Things the person asked to remember that share a content word with a question about themselves."""
        if ctx.kind == "statement" or not _ME.search(ctx.plain):
            return []
        asked = {stem(plain(w)) for w in terms(ctx.plain)} - _VAGUE
        return [f for f in ctx.chat.memory.recall("note", 12) if asked & {stem(plain(w)) for w in terms(f.value)}]

    @staticmethod
    def _keyed(ctx):
        """(way, stored kinds to look at, noun) of a question about something the person has."""
        if ctx.kind == "statement" and not re.search(r"(?:چی|یادته|بگو)", ctx.plain):
            return None
        for way, rx in _KEYED:
            m = rx.match(ctx.plain)
            noun = m and next(g for g in m.groups() if g)
            if not noun or noun in _NOT_THING:
                continue
            if way == "age":
                return way, ["pet_age:" + noun], noun
            if way == "favorite":
                return way, ["favorite:" + noun], noun
            return way, ["pet:"] if noun in ("حیوون", "پت", "حیوون خونگی") else [kind_of(noun)], noun
        noun = asked(ctx.plain, ctx.kind == "question")
        return ("name", kinds_for(noun), noun) if noun and noun not in _NOT_THING else None

    @staticmethod
    def _other(ctx):
        """(member or "", name, kind) of a question about what another member told this group."""
        for kind, rx in _OTHERS:
            m = rx.match(ctx.plain)
            if m:
                g = m.groupdict()
                name = g.get("n") or g.get("n2")
                member = ctx.chat.find_member(name)
                if not member and kind == "name" and name in NAMES:       # nobody here is known by that name; the web does not know either
                    return "", name, kind
                if member and not ctx.chat.is_me(member):
                    noun = g.get("k") or g.get("k2")
                    return member, name, kind_of(noun) if kind == "name" else kind
        return None

    def match(self, ctx):
        if not ctx.chat or not ctx.plain:
            return 0.0
        x = ctx.extra
        x["keyed"], x["other"] = self._keyed(ctx), self._other(ctx)
        x["wanted"] = []
        x["it"] = ctx.chat.focus.kind == "fact" and bool(_IT.match(ctx.plain))
        if x["keyed"] or x["other"] or x["it"]:
            return 0.97
        x["wanted"] = [] if is_yours(ctx.plain) and "یاد" not in ctx.plain and "میدونی" not in ctx.plain else wanted(ctx.plain)
        if x["wanted"] and not (re.search(r"چند(?: ?تا)? .*داریم", ctx.plain) and ctx.evidence.of("knowledge") >= 0.6) and (ctx.kind != "statement" or _ASKED_WORD.search(ctx.plain)):
            return 0.965
        if not self._key(ctx) and self._noted(ctx):
            return 0.93
        if ctx.kind != "statement" and self._key(ctx):
            return 0.94
        # «من چه غذایی دوست داشتم؟»: about the person, and something they said shares a word with it
        x["found"] = ctx.chat.memory.search(ctx.plain, 2) if ctx.kind == "question" and _SELF.search(ctx.plain) else []
        x["past"] = ctx.kind == "question" and bool(_OWN_PAST.match(ctx.plain))
        return 0.9 if x["found"] else 0.92 if x["past"] else 0.0

    def run(self, ctx):
        r = self._recall(ctx)
        if r and r.confidence <= 0.5 and not ctx.extra["other"]:                 # not among the facts: perhaps in what they wrote
            query, found = ctx.chat.recollect(ctx.segment, ctx.kind)
            if found and not query.vague and (query.said or query.wants != "what" or sum(w >= 1 for _, w in query.words) > 1):
                return Result(ctx.chat.say("you_wrote", x=found[0][:160]), 0.8, data={"recollected": 1})
        return r

    def _recall(self, ctx):
        chat, key, x = ctx.chat, self._key(ctx), ctx.extra
        if x["other"]:
            member, name, kind = x["other"]
            if not member:
                return Result(chat.say("member_unknown", n=name) if chat.is_group else chat.say("refuse_private"), 0.4)
            facts = chat.memory.of_member(member, kind)
            if not facts:
                return Result(chat.say("member_fact_none", n=name), 0.4)
            if ":" in kind:
                return Result(chat.say("member_fact", x=facts[0].value), facts[0].confidence)
            return Result(chat.say("member_fact", x=f"{name} " + chat.join([phrase(f, THIRD) for f in facts])), facts[0].confidence)
        if x["keyed"] or x["it"]:
            way, kinds, noun = x["keyed"] or ("name", [chat.focus.relation], "")
            facts = next((f for f in (chat.memory.recall(k, 3) for k in kinds) if f), [])
            if noun and ":" in kinds[0] and " " not in noun:    # «اسم سگم»: there may be a second one, or only «سگ کوچیکم» is known
                facts += [f for f in chat.memory.recall(kinds[0] + " ", 3, prefix=True) if f not in facts]
            if not facts:
                facts = chat.memory.among(wanted(ctx.plain)) if x["keyed"] else []
                if facts:
                    return Result(chat.say("you_said", x=chat.join([phrase(f) for f in facts])), facts[0].confidence)
                return Result(chat.say("recall_vulgar" if VULGAR.search(plain(noun) + " ") else "recall_missing"), 0.5, data={"missing": kinds[0]})
            focus = {"kind": "fact", "subject": "", "relation": facts[0].kind, "value": facts[0].value}
            text = chat.join([f.value + ("شه" if base(f.kind) == "pet_age" else "") for f in facts])
            thing = facts[0].thing if len(facts) == 1 else ""
            if way == "name" and thing and base(facts[0].kind) != "own":                         # «اسم سگت اپکسه.»: whose name it is stays clear
                return Result(chat.say("recall_name", x=text, k=yours(thing)), facts[0].confidence, data={"focus": focus})
            return Result(chat.say("recall_value", x=text), facts[0].confidence, data={"focus": focus})
        if x.get("wanted"):
            facts = chat.memory.among(x["wanted"])
            if facts:
                f = facts[0]
                focus = {"kind": "fact", "subject": "", "relation": f.kind, "value": f.value}
                return Result(chat.say("you_said", x=chat.join([phrase(f) for f in facts])), f.confidence, data={"focus": focus})
            facts = chat.memory.search(ctx.plain, 1)
            return Result(chat.say("you_said", x=phrase(facts[0])) if facts else chat.say("recall_missing"), 0.5, data={"missing": x["wanted"][0]})
        if x.get("found"):
            return Result(chat.say("you_said", x=chat.join([phrase(f) for f in x["found"]])))
        if not key:
            noted = self._noted(ctx)[:3]
            return Result(chat.say("you_said", x=chat.join([phrase(f) for f in noted])) if noted else chat.say("recall_missing"), 0.5)
        if key == "talk":
            mine = chat.my_topics()
            if not mine:
                return Result(chat.say("too_early"), 0.3)
            return Result(chat.say("your_topics", x=chat.join([t.value for t in mine])), mine[0].confidence, data={"estimate": True})
        if key == "name":
            # in a group: the name they introduced themselves with here
            name = chat.first_name() or chat.my_alias()
            if name:
                return Result(chat.say("my_name", x=name))
            return Result(chat.say("name_unknown"), 0.5, data={"needs_profile": True})
        if key == "all":
            facts, projects = chat.memory.recall(limit=8), [p for p in chat.projects.all(3) if p.open]
            if not facts and not projects:
                return Result(chat.say("about_you_none"), data={"needs_profile": True})
            return Result(chat.say("about_you", x=chat.join([phrase(f) for f in facts] + [f"روی {p.title} کار می‌کنی" for p in projects])), data={"facts": len(facts)})
        facts = chat.memory.recall(key, 4)
        if key == "like":
            facts += chat.memory.recall("favorite:", 3)
        if not facts and key == "friend":
            facts = chat.memory.recall("collaborator", 2) + chat.memory.recall("helper", 2)
        if not facts:
            return Result(chat.say("dont_remember"), 0.4)
        return Result(chat.say("you_said", x=chat.join([phrase(f) for f in facts])))
