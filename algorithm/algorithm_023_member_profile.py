# -*- coding: utf-8 -*-
"""Algorithm(23): «فلانی چه جور آدمیه؟» — نظرِ واقعی از روی رفتارِ دیده‌شده در همین گروه (rcb/behavior.py)

هر جمله از یک شمارشِ ذخیره‌شده می‌آید؛ رفتارِ تکرارنشده گفته نمی‌شود و حرفِ دیگران درباره‌ی کسی شاهد نیست.
"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import L

_KIND = r"(?:آدم|شخصیت|اخلاق|رفتار)(?:ی|ش|یه|ای)?"
_GOOD = r"(?:خوش ?برخورد|مودب|مهربون|با ?ادب|با ?حال|با ?شعور|خوش ?اخلاق|محترم)"
_BAD = r"(?:بی ?ادب|بد ?دهن|بد ?اخلاق|بی ?شعور|سمی|رو ?اعصاب|پرخاشگر|عصبی|بد ?رفتار|دعوایی|فحاش|عوضی)"
_ASPECTS = [(k, re.compile(p)) for k, p in (
    ("swears", r"فحش|بد ?دهن|حرف (?:زشت|بد)|فحاش"),
    ("work", r"(?:همکاری|کار) (?:کرد|میشه|کنم)|(?:میشه|میتونم|خوبه) (?:باهاش|با \S+) (?:کار|همکاری)|هم ?تیمی|تیمی"),
    ("helps", r"کمک"), ("funny", r"شوخ|بامزه|با ?نمک|خنده ?دار|طنز"), ("fights", r"دعوا|بحث راه|کل ?کل|جر ?و ?بحث"),
    ("active", r"فعال|زیاد حرف|پرحرف|کم حرف|ساکت"))]
_WHO = r"(?<![{L}])(?:کی|کیا|کدوم(?:تون|شون|یکی)?|چه کسی)(?![{L}])".replace("{L}", L)
_GROUP = [(k, re.compile(p)) for k, p in (
    ("iq", rf"{_WHO}[^؟]{{0,20}}(?:احمق|خنگ|دروغگو|باهوش)"),
    ("helps", rf"{_WHO}[^؟]{{0,30}}(?:کمک|به درد بخور)"),
    ("fights", rf"{_WHO}[^؟]{{0,30}}(?:(?:بحث|دعوا) (?:راه|درست|شروع)|دعوا ?(?:میکنه|ییه|ییتر)|شر)"),
    ("calms", rf"{_WHO}[^؟]{{0,20}}(?:جو|فضا|حال و هوا)[^؟]{{0,15}}(?:عوض|بهتر|خوب|شاد|آروم)|{_WHO}[^؟]{{0,20}}آروم میکنه"),
    ("swears", rf"{_WHO}[^؟]{{0,30}}(?:فحش|بد ?دهن)"), ("funny", rf"{_WHO}[^؟]{{0,30}}(?:شوخ|بامزه|با ?نمک|خنده ?دار|میخندون)"),
    ("rude", rf"{_WHO}[^؟]{{0,30}}(?:{_BAD}|بدترین)"), ("kind", rf"{_WHO}[^؟]{{0,30}}(?:{_GOOD}|بهترین(?: آدم| عضو| بچه)?(?:ه|ی)?(?: گروه| اینجا)?$)"),
    ("active", rf"{_WHO}[^؟]{{0,30}}(?:فعال|زیاد حرف|پرحرف|بیشتر (?:پیام|حرف))"))]
_NAME = rf"(?P<n>[{L}]{{2,15}}(?: [{L}]{{2,12}})?)"
_ONE = [re.compile(p) for p in (
    rf"^(?:به نظرت |راستی )?{_NAME} (?:چه ?جور|چجور|چه ?طور|چطور|چه|چگونه) ?(?:جور )?{_KIND}",
    rf"^(?:به نظرت |راستی )?{_NAME} (?:{_KIND} )?(?:خوب|بد|معمولی|{_GOOD}|{_BAD}|شوخ|بامزه|فعال|دعوایی|کمک ?کننده)(?:یه|ی|ه|ست| هست|ی هست|ایه)?(?: یا (?:خوب|بد)(?:ه)?| یا نه)?$",
    rf"^(?:به نظرت |راستی )?{_NAME} آدم [{L}ؤ]{{2,12}} ?(?:یه|ی هست|یه یا نه)$", rf"(?:رو|روی) (?:کمک |حرف |قول )?{_NAME} (?:میشه |میتونم )?حساب (?:کرد|کنم|باز کرد|باز کنم)",
    rf"^(?:به نظرت |راستی )?{_NAME} (?:چقدر|خیلی|زیاد|معمولا|اصلا)(?: خیلی| زیاد)? ?(?:فحش|بد ?دهن|دعوا|کمک|شوخی|فعال|حرف)",
    rf"(?:نظرت|نظر تو|نظرتو?)[^؟]{{0,6}}(?:درباره|راجع به|در مورد|راجب)(?: ?ی)? {_NAME} (?:چیه|چی|بگو|چیست)",
    rf"^(?:به نظرت )?(?:میشه |میتونم |میشه من )?(?:با|باهاش) {_NAME} (?:میشه |میتونم |خوبه )?(?:کار|همکاری|تیم|هم ?تیمی)",
    rf"^(?:از )?{_NAME} خوشت میاد", rf"^(?:رفتار|اخلاق) {_NAME} (?:چطوره|چجوریه|چه جوریه|خوبه|بده)")]
_THIS = {"این", "ایشون", "یارو", "این یارو", "این بابا", "طرف", "این بنده خدا", "اون", "این آدم", "این طرف"}
_ME = {"من", "خودم", "منم"}
_NOT = {"تو", "ما", "شما", "کی", "کیا", "اینجا", "گروه", "گپ", "ربات", "فالیتم", "همه", "بچه ها", "بچهها", "خودت", "کار", "حرف"}
_FOLLOW = re.compile(r"^(?:خب |پس |حالا )?(?:چقدر |خیلی |زیاد |اصلا )*(?:فحش ?(?:میده|زیاد میده)|خوش ?برخورده|کمک میکنه|شوخه|بامزهست|بامزه ?س|دعواییه|دعوا میکنه|بی ?ادبه|باهاش میشه (?:کار|همکاری) کرد|میشه باهاش (?:کار|همکاری) کرد|چه جور آدمیه|آدم خوبیه|آدم بدیه)$")
_STYLE_FA = {"funny": "شوخه", "teasing": "سربه‌سر بقیه می‌ذاره", "sarcastic": "تیکه می‌ندازه", "argumentative": "زیاد مخالفت می‌کنه", "curious": "زیاد سؤال می‌پرسه", "enthusiastic": "پرانرژیه",
             "talkative": "پرحرفه", "quiet": "کم‌حرفه", "serious": "جدیه", "playful": "اهل شوخیه"}
_CAT = {"helps": ("help", "offer"), "fights": ("insult", "threat"), "rude": ("insult", "threat"), "calms": ("calm", "laugh", "joke"), "swears": ("profanity",), "funny": ("joke", "laugh", "tease"),
        "kind": ("kind", "thanks", "polite", "help")}


class MemberProfile(BaseAlgorithm):
    number = 23
    name = "member_profile"
    intent = "member_profile"
    ceiling = 0.96
    description = "نظر درباره‌ی رفتارِ اعضا در همان گروه، با شواهد"
    priority = 25

    def _whom(self, ctx):
        """(member id or "", shown name) or None when the message is not about a person."""
        chat, t = ctx.chat, re.sub(r"^(?:خب|ببین|بگو ببینم|بگو) ", "", ctx.plain)
        for rx in _ONE:
            m = rx.search(t)
            if not m:
                continue
            name = m.group("n").strip()
            if name in _ME:
                return chat.my_id, "تو"
            if name in _THIS:
                who = chat.replied_member
                return (who, chat.alias(who) or "ایشون") if who else ("", "")
            words = name.split()
            if name in _NOT or words[0] in _NOT:
                continue
            for n in (name, words[0]):
                member = chat.find_member(n)
                if member:
                    return (member, "تو") if chat.is_me(member) else (member, n)
            if rx in (_ONE[0], _ONE[4]) or re.search(_KIND, t):
                return "", name
        if chat.replied_member and _FOLLOW.match(t):
            return chat.replied_member, chat.alias(chat.replied_member) or "ایشون"
        if chat.focus.kind == "member" and _FOLLOW.match(t):
            return chat.focus.value, chat.focus.relation
        return None

    def match(self, ctx):
        if not ctx.chat or not ctx.plain:
            return 0.0
        group = next((k for k, rx in _GROUP if rx.search(ctx.plain)), "")
        if group and ctx.chat.is_group and not re.search(r"(?:با|به) (?:کی|کیا)(?![آ-ی])|با ?هم(?:دیگه)?(?![آ-ی])", ctx.plain):
            ctx.extra["member"] = ("group", group)
            return 0.96
        whom = self._whom(ctx)
        if whom is None or not ctx.chat.is_group and not re.search(r"تو (?:گروه|گپ)|آدمی", ctx.plain):
            return 0.0
        if ctx.kind == "statement" and not whom[0]:
            return 0.0
        ctx.extra["member"] = ("one", whom)
        return 0.96

    def run(self, ctx):
        chat = ctx.chat
        if not chat.is_group:
            return Result(chat.say("profile_private"))
        if not chat.profiles:
            return Result(chat.say("profile_off"))
        what, arg = ctx.extra["member"]
        if what == "group":
            return self._standout(chat, arg)
        member, name = arg
        if not member:
            return Result(chat.say("member_unknown", n=name) if name else chat.say("profile_who"), 0.3)
        p = chat.behavior(member)
        me = chat.is_me(member)
        aspect = next((k for k, rx in _ASPECTS if rx.search(ctx.plain)), "")
        data = {"estimate": True, "label": p.label, "profile_status": p.status, "focus": {"kind": "member", "subject": "", "value": member, "relation": name}}
        if not p.messages:
            return Result(chat.say("profile_none", n=name), 0.2, data=data)
        if p.status == "incomplete":
            lean = self._lean(p)
            text = chat.say("profile_early_lean", n=name, m=p.messages, x=lean) if lean else chat.say("profile_early", n=name, m=p.messages)
            return Result(text, p.confidence, data=data)
        text = self._aspect(p, name, aspect) if aspect else ""
        if not text:
            text = chat.say("profile_" + p.label, n=name, e=self._because(p, 1 if chat.brief else 3 if chat.style.detailed else 2))
        if p.status == "preliminary":
            text += f" هنوز برداشت اولیه‌ست، از {p.messages} تا پیام."
        return Result(self._to_second(text) if me else text, p.confidence, data=data)

    # ---- evidence in words; everything below reads counters only
    @staticmethod
    def _lean(p):
        if p.negative_evidence:
            return ""                                                   # one bad moment is not mentioned before it repeats
        return "خوش‌برخورد بوده" if p.positive_evidence >= 2 else "شوخ بوده" if p.occurrences.get("laugh", 0) + p.occurrences.get("joke", 0) >= 2 else ""

    @staticmethod
    def _facts(p):
        """[(weight, sentence)] of repeated behavior."""
        out, n = [], p.occurrences
        if p.often("insult", "threat"):
            out.append((9, f"{n.get('insult', 0) + n.get('threat', 0)} بار به بقیه توهین یا تهدید کرده" if n.get("threat") else f"{n['insult']} بار به بقیه توهین کرده"))
        if p.often("help", "offer"):
            out.append((8, "جواب سؤالای بقیه رو می‌ده و کمک می‌کنه"))
        if p.often("collab"):
            out.append((6, "پایه‌ی کار گروهیه"))
        if p.often("calm"):
            out.append((6, "دعوا بشه آرومش می‌کنه"))
        if p.often("thanks", "kind", "polite"):
            out.append((5, "مؤدبه و از بقیه تشکر می‌کنه" if p.often("thanks") else "با بقیه گرم حرف می‌زنه"))
        if p.often("profanity"):
            out.append((4, "فحش زیاد می‌ده" + ("" if p.often("insult") else "، ولی به کسی نه") if p.rate("profanity") >= 10 else "گاهی فحش هم می‌ده" + ("" if p.often("insult") else "، ولی نه به کسی")))
        out += [(3, _STYLE_FA[s]) for s in (() if p.often("insult", "threat") else p.styles) if s not in ("playful",) or "funny" not in p.styles]
        return sorted(out, key=lambda x: -x[0])

    def _because(self, p, most):
        facts = self._facts(p)
        if p.label == "mixed":                                          # both sides have to be visible
            bad = [f for w, f in facts if w == 9]
            good = [f for w, f in facts if w in (8, 6, 5)]
            if bad and good:
                return f"؛ {good[0]}، ولی {bad[0]}"
        return "؛ " + " و ".join(f for _, f in facts[:most]) if facts else ""

    @staticmethod
    def _aspect(p, name, aspect):
        n = p.occurrences
        if aspect == "swears" and p.often("insult") and not p.often("profanity"):
            return f"{name} فحش رکیک کم می‌ده، ولی {n['insult']} بار به بقیه توهین کرده."
        if aspect == "swears":
            if not p.often("profanity"):
                return f"نه، {name} تقریباً فحش نمی‌ده." if not n.get("profanity") else f"{name} خیلی کم؛ یکی دو بار بیشتر ندیدم."
            rate = max(1, round(p.rate("profanity")))
            aim = "چند بارش هم مستقیم به بقیه بوده" if p.often("insult") else "بیشترش شوخی و حرف عادیه، نه به کسی"
            return f"{name} {'زیاد' if rate >= 10 else 'گاهی'}؛ از هر صد تا پیامش حدود {rate} تا. {aim}."
        if aspect == "work":
            if p.often("insult", "threat"):
                return f"با {name} سخته؛ چند بار به بقیه توهین کرده و زود داغ می‌کنه."
            if p.often("help", "offer", "collab"):
                return f"آره، به نظرم با {name} می‌شه کار کرد؛ کمک می‌کنه و همراهه."
            return f"بد نیست؛ از {name} رفتار بدی ندیدم، ولی کار گروهیش رو هم هنوز ندیدم."
        if aspect == "helps":
            return f"آره، {name} چند بار جواب سؤال بقیه رو داده." if p.often("help", "offer") else f"کمک‌کردن خاصی از {name} ندیدم."
        if aspect == "funny":
            return f"آره، {name} شوخه و زیاد می‌خنده." if p.often("joke", "laugh", "tease") else f"نه خیلی؛ {name} کم شوخی می‌کنه."
        if aspect == "fights":
            return f"آره، {name} {n.get('insult', 0) + n.get('threat', 0)} بار با بقیه تند شده." if p.often("insult", "threat") else f"نه، دعوای تکراری از {name} ندیدم."
        if aspect == "active":
            return f"{name} تو {p.days_observed} روزی که دیدم {p.messages} تا پیام داده؛ {'پرحرفه' if 'talkative' in p.styles else 'کم‌حرفه' if 'quiet' in p.styles else 'معمولیه'}."
        return ""

    def _standout(self, chat, key):
        if key == "iq":
            return Result(chat.say("profile_iq"))
        if key == "active":
            top = chat.active_members()
            return Result(chat.say("standout", n=self._name(chat, top[0]), e="، از همه بیشتر پیام می‌ده", e2=" از همه بیشتر پیام می‌ده")) if top else Result(chat.say("too_early"), 0.2)
        found = chat.standout(*_CAT[key])
        if not found:
            return Result(chat.say("standout_none"), 0.3, data={"estimate": True})
        member, p = found
        why = {"helps": "چند بار جواب سؤال بقیه رو داده", "fights": f"{p.negative_evidence} بار با بقیه تند شده", "rude": f"{p.negative_evidence} بار به بقیه توهین کرده", "calms": "با شوخی و آروم کردن بقیه حال جمع رو بهتر می‌کنه",
               "swears": "فحش زیاد می‌ده" + ("" if p.often("insult") else "، البته نه به کسی"), "funny": "زیاد شوخی می‌کنه", "kind": "با بقیه خوش‌برخورده"}[key]
        return Result(chat.say("standout", n=self._name(chat, member), e=f"، {why}", e2=f" {why}"), p.confidence, data={"estimate": True, "member": member})

    @staticmethod
    def _name(chat, member):
        return "خودت" if chat.is_me(member) else chat.alias(member) or "یکی از بچه‌ها که اسمش رو نمی‌دونم"

    @staticmethod
    def _to_second(text):
        """«تو خوش‌برخورده» -> «تو خوش‌برخوردی»."""
        for a, b in (("می‌کنه", "می‌کنی"), ("می‌ده", "می‌دی"), ("می‌پرسه", "می‌پرسی"), ("می‌ذاره", "می‌ذاری"), ("می‌ندازه", "می‌ندازی"), ("می‌زنه", "می‌زنی"), ("می‌خنده", "می‌خندی"), ("کرده", "کردی"),
                     ("خوش‌برخورده", "خوش‌برخوردی"), ("خوبیه", "خوبی هستی"), ("باحالیه", "باحالی هستی"), ("خوبه", "خوبی"), ("معمولیه", "معمولی‌ای"), ("خوباست", "خوبایی"), ("خوش‌برخورد نیست", "خوش‌برخورد نیستی"),
                     ("مؤدبه", "مؤدبی"), ("پایه‌ی کار گروهیه", "پایه‌ی کار گروهی‌ای"), ("شوخه", "شوخی"), ("پرحرفه", "پرحرفی"), ("کم‌حرفه", "کم‌حرفی"), ("جدیه", "جدی‌ای"), ("پرانرژیه", "پرانرژی‌ای"),
                     ("ازش", "ازت"), ("رفتارش", "رفتارت"), ("پیامش", "پیامت"), ("داره", "داری"), ("داده", "دادی"), ("تند شده", "تند شدی"), ("همراهه", "همراهی")):
            text = re.sub(rf"{a}(?![{L}])", b, text)
        return text
