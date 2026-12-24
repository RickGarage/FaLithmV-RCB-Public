# -*- coding: utf-8 -*-
"""Member behavior profiles: how somebody behaves in ONE group, counted from what they wrote there.

    message -> signals (help, thanks, laugh, tease, insult, ...)      signals()       no database, no history
            -> daily counters + one evidence row per signal           BehaviorProfiler.observe
            -> a Profile over a rolling window, newer days weigh more  BehaviorProfiler.profile, cached until the member writes again

What counts is only what the person wrote themselves; «علی بی‌ادبه» changes the profile of whoever said it, if anything, never Ali's.
Nothing about health, religion, politics, origin or sexuality is read or concluded, and messages about those subjects are skipped.

Scales. A dimension runs from 0 to 100 with 50 = nothing noticeable. It is 50 + 50·x/(1+|x|) with x = Σ weight · rate, and rate =
decayed events per decayed message, ten imaginary quiet messages added so that a few messages cannot reach an extreme.
Frequencies are plain counts per 100 messages. Judgements need repeated behavior: REPEATED independent occurrences, where
events of one kind within OCCURRENCE_GAP seconds are one occurrence. One bad evening is therefore not a character.
"""
import re
import threading
from collections import OrderedDict
from dataclasses import dataclass, field

from falithmv.fa_text import L, plain
from falithmv.segmenter import classify

from .insight import _AGREE, _DISAGREE, _LAUGH, _THANKS, SENSITIVE

SESSION_GAP = 1800
OCCURRENCE_GAP = 300
REPEATED = 3
PRELIMINARY = (10, 2, 1)             # substantive messages, sessions, days
STABLE = (30, 5, 3)

_W = lambda words: rf"(?<![{L}])(?:{words})(?![{L}])"                                                # noqa: E731
_BAD = (r"کیر\w{0,4}|کس|کسکش\w{0,2}|کس ?کش\w{0,2}|کسخل\w{0,2}|کس ?خل\w{0,2}|کصخل\w{0,2}|کص|کون\w{0,3}|کونی|جنده\w{0,2}|گاییدم\w{0,2}|گاییدی|گایید\w{0,2}|لاشی|حروم ?زاده\w{0,2}|حرومی|"
        r"مادر ?جنده\w{0,2}|دیوث\w{0,2}|گوه|گه|گوز\w{0,2}|بی ?ناموس\w{0,2}|پدر ?سگ|سگ ?پدر|تخمی|خایه\w{0,2}|بی ?خایه|کونده|عن|fuck\w*|shit|bitch|wtf")
_ABUSE = r"احمق|بی ?شعور|نفهم|عوضی|آشغال|کثافت|الاغ|گاو|خر|خنگ|اسکل|ابله|پست ?فطرت|بی ?ادب|بی ?عرضه|حیوون|میمون|انگل|بدبخت|دیوونه|روانی|لاشی|دیوث|کس ?کش|کسخل|کصخل|کونی|حروم ?زاده|بی ?ناموس|مادر ?جنده|پدر ?سگ|بی ?همه ?چیز|دلقک|مزخرف|چرت ?گو|دروغگو"
_PROFANE = re.compile(_W(_BAD))
_AT_YOU = re.compile(rf"{_W(r'(?:خفه|گم|گور ?به ?گور|لال)(?:خون)? ?(?:شو|بمیر|بگیر)|خفه خون|گمشو|برو بمیر|بمیر|گوه نخور|گه نخور|گه خوردی|گوه خوردی|زر نزن|حرف مفت نزن|دهنتو ببند|ببند دهنتو|ببند گاله رو')}|"
                     rf"(?<![{L}])(?:{_ABUSE})(?:ی|ه)? ?(?:هستی|ای|ایی|تویی|بودی)(?![{L}])|(?<![{L}])(?:{_ABUSE})ی(?![{L}])|(?<![{L}])(?:تو|شما|توی|توئه)(?: \S+){{0,3}} (?:{_ABUSE})(?:ی|تر|ترین)?(?![{L}])|"
                     rf"(?<![{L}])(?:مرتیکه|زنیکه|پسره|دختره|یارو)(?:ی)? (?:{_ABUSE})")
_ANIMAL = re.compile(_W(r"(?:خر|گاو|الاغ|میمون|انگل|حیوون)(?:ی|ا|ها|ه)?"))
_ABUSIVE = re.compile(_W(rf"(?:{_ABUSE})(?:ی|ا|ها|ه)?"))
_AT_SELF = re.compile(rf"(?<![{L}])(?:من|خودم|خودمو|منم)(?: \S+){{0,4}} (?:{_ABUSE}|{_BAD})|(?<![{L}])(?:{_ABUSE})م(?![{L}])|چقدر (?:{_ABUSE})م")
_QUOTED = re.compile(r"«[^»]*»|\"[^\"]*\"|(?:بهم|به من|میگه|میگفت|گفت|گفته|میگن)[: ].*")
_FRIENDLY = re.compile(rf"{_W('داداش|داش|عشقم|عزیزم|جیگر|رفیق|دیوونه|نفسم|قربونت|فدات|دمت گرم|ناقلا|شیطون|لعنتی')}|[😂🤣😆😹😜😝😉😁😅❤😘]|خخ|ههه")
_THREAT = re.compile(r"(?:میزنمت|میکشمت|لهت میکنم|دهنتو? (?:سرویس|صاف)|میام در ?خونتون|پدرتو در میارم|حالیت میکنم|بلاکت میکنم بیرونت|نشونت میدم|جرت میدم|حسابتو میرسم)")
_POLITE = re.compile(_W(r"لطفا|ببخشید|معذرت|شرمنده|بی ?زحمت|اگه میشه|با اجازه|قربونت|خواهش میکنم|زحمت"))
_KIND = re.compile(_W(r"دمت گرم|دمت ?گرم|آفرین|ایول|عالی بود|عالیه|کارت درسته|تبریک|مبارک(?:ه|ت)?|موفق باشی|خسته نباشی(?:د)?|عزیزم|قربونت|فدات|دلم (?:برات|براتون) تنگ|خوش اومدی(?:د)?|چه خوب"))
_OFFER = re.compile(r"کمکت (?:میکنم|کنم)|بهت (?:میگم|توضیح میدم|یاد میدم|کمک)|برات (?:میفرستم|درست میکنم|پیدا میکنم|توضیح|بفرستم|درستش)|بفرست (?:ببینم|برات)|بیا (?:باهم|با هم|پی ?وی|کمکت|بهت|تا)|حلش میکنیم|درستش میکنیم")
_ADVICE = re.compile(rf"{_W('باید|کافیه|اول|بعدش|امتحان کن|نصب کن|بزن|چک کن|استفاده کن|برو|ببین|عوض کن|اضافه کن|پاک کن|بخون|ریستارت|آپدیت|بنویس|تنظیمات|راهش|چون|یعنی|میتونی')}")
_COLLAB = re.compile(r"(?:بیاید|بیاین|بیا) (?:با ?هم|یه تیم|همه)|با ?هم (?:درست|بسازیم|انجام|پیش|بریم|کار)|من (?:این|اون) (?:قسمت|بخش)(?:ش)? ?(?:رو|و)? ?(?:انجام|میزنم|مینویسم|برمیدارم)|تقسیم کنیم|کار تیمی|هماهنگ کنیم|پایه ?(?:ام|م)")
_CALM = re.compile(r"دعوا نکن|آروم باش|بیخیال (?:بچه|شید|دعوا)|کوتاه بیا|آشتی|صلوات بفرست|جو رو خراب نکن|با هم خوب باش|حرفای همو")
_SARCASM = re.compile(r"(?:آره|بله|حتما|عجب|چه|واقعا|نه بابا)[^؟]{0,25}(?:🙄|😏|🙃)|نه بابا نابغه|چه کشف بزرگی|زحمت کشیدی واقعا|خسته نشی یه وقت")
_ENTHUSIASM = re.compile(r"!{2,}|عالی+ه|وا+ی+ |هورا|چه باحال|عاشقشم|ایو+ل|🔥|🎉|🤩|😍")
_JOKE = re.compile(r"جوک|شوخی (?:کردم|میکنم|بود)|بخندیم|یه روز یه|میگن یارو")

CATEGORIES = ("help", "offer", "thanks", "kind", "polite", "calm", "collab", "laugh", "joke", "tease", "sarcasm", "question", "enthusiasm", "agree", "disagree",
              "profanity", "self", "insult", "threat")
POSITIVE = ("help", "offer", "thanks", "kind", "polite", "calm", "collab")
HOSTILE = ("insult", "threat")
DIMENSIONS = {
    "friendliness": {"kind": 5, "thanks": 3, "laugh": 1.5, "tease": 0.5, "help": 2, "agree": 1, "calm": 3, "insult": -8, "threat": -12},
    "respectfulness": {"polite": 4, "thanks": 3, "kind": 2, "calm": 3, "insult": -12, "threat": -15, "disagree": -0.3, "profanity": -0.5},
    "helpfulness": {"help": 7, "offer": 7, "collab": 2},
    "humor": {"joke": 6, "laugh": 3, "tease": 4, "sarcasm": 2},
    "collaboration": {"collab": 9, "offer": 4, "help": 3, "agree": 1, "insult": -5, "threat": -6},
    "aggression": {"insult": 12, "threat": 18, "disagree": 0.8},
}


def parse_weights(text: str) -> dict:
    """«respectfulness.insult=-15, humor.joke=8» -> the default table with these values changed."""
    table = {d: dict(w) for d, w in DIMENSIONS.items()}
    for item in filter(None, (i.strip() for i in text.split(","))):
        m = re.fullmatch(r"(\w+)\.(\w+)\s*=\s*(-?\d+(?:\.\d+)?)", item)
        if not m or m.group(1) not in table or m.group(2) not in CATEGORIES:
            raise ValueError(f"unknown behavior weight: {item[:40]}")
        table[m.group(1)][m.group(2)] = float(m.group(3))
    return table


def signals(text: str, reply_to_other=False, replied_text="") -> frozenset:
    """Categories one message shows about its author. ``replied_text``: the other member's message it answers."""
    p = plain(text)
    own = _QUOTED.sub(" ", p)                                  # words of others are not the author's behavior
    out = {name for name, rx in (("thanks", _THANKS), ("kind", _KIND), ("polite", _POLITE), ("offer", _OFFER), ("collab", _COLLAB), ("calm", _CALM), ("sarcasm", _SARCASM),
                                 ("enthusiasm", _ENTHUSIASM), ("joke", _JOKE), ("laugh", _LAUGH), ("agree", _AGREE), ("disagree", _DISAGREE)) if rx.search(own)}
    words = own.split()
    if classify(text) == "question":
        out.add("question")
    friendly = bool(_FRIENDLY.search(own))
    aimed = bool(_AT_YOU.search(own)) or reply_to_other and len(words) <= 5 and bool(_ABUSIVE.search(own if len(words) <= 2 else _ANIMAL.sub(" ", own)))      # «گاو داریم تو روستا» is about a cow
    if _PROFANE.search(own):
        out.add("profanity")
    if _AT_SELF.search(own):
        out.add("self")
    elif aimed:
        out.add("tease" if friendly else "insult")
    if _THREAT.search(own):
        out.add("tease" if friendly else "threat")
    if "insult" in out or "threat" in out:
        out -= {"help", "kind", "polite", "calm", "collab", "agree"}
    elif reply_to_other and replied_text and "question" not in out and len(words) >= 4 and classify(replied_text) in ("question", "request") and _ADVICE.search(own):
        out.add("help")
    return frozenset(out)


def substantive(text: str) -> bool:
    return len(re.findall(rf"[{L}a-z]{{2,}}", plain(text))) >= 3


@dataclass(frozen=True)
class Profile:
    """Everything a judgement rests on. ``counts`` are messages with that signal, ``occurrences`` independent situations."""
    status: str = "incomplete"                          # incomplete | preliminary | stable
    label: str = "unknown"                              # very_positive | positive | neutral | mixed | disrespectful | conflict | unknown
    days_observed: int = 0
    first_day: float = 0.0
    last_update: float = 0.0
    messages: int = 0
    substantive: int = 0
    sessions: int = 0
    words_per_message: float = 0.0
    confidence: float = 0.0
    scores: dict = field(default_factory=dict)
    counts: dict = field(default_factory=dict)
    occurrences: dict = field(default_factory=dict)
    styles: tuple = ()

    def often(self, *categories) -> bool:
        """Seen in at least REPEATED independent situations: the minimum for calling something a habit."""
        return sum(self.occurrences.get(c, 0) for c in categories) >= REPEATED

    def rate(self, *categories) -> float:
        """Messages per 100 that show one of these signals."""
        return 100 * sum(self.counts.get(c, 0) for c in categories) / max(1, self.messages)

    @property
    def positive_evidence(self) -> int:
        return sum(self.occurrences.get(c, 0) for c in POSITIVE)

    @property
    def negative_evidence(self) -> int:
        return sum(self.occurrences.get(c, 0) for c in HOSTILE)


def _reached(limits, p) -> bool:
    return p["substantive"] >= limits[0] and p["sessions"] >= limits[1] and p["days"] >= limits[2]


def _label(p: Profile) -> str:
    good, bad = p.positive_evidence, p.negative_evidence
    if p.status == "incomplete":
        return "unknown"
    if bad >= REPEATED:
        rate = p.rate(*HOSTILE)
        if p.occurrences.get("threat", 0) >= REPEATED or rate >= 15 or rate >= 8 and p.rate("disagree") >= 8:
            return "conflict"
        if rate >= 5:
            return "mixed" if good >= 2 * bad and p.scores["friendliness"] >= 50 else "disrespectful"
        return "mixed"
    warm = (p.scores["friendliness"] + p.scores["respectfulness"] + p.scores["helpfulness"]) / 3
    if good >= REPEATED and not bad and warm >= 66 and p.status == "stable":
        return "very_positive"
    if good >= REPEATED and warm >= 55:
        return "positive"
    return "neutral"


def _styles(p: Profile, active_days) -> tuple:
    per_day = p.messages / max(1, active_days)
    found = [("funny", p.often("joke", "laugh") and p.rate("joke", "laugh") >= 15), ("teasing", p.often("tease")), ("sarcastic", p.often("sarcasm")),
             ("playful", p.often("tease", "joke") and p.rate("tease", "joke") >= 10), ("argumentative", p.often("disagree") and p.rate("disagree") >= 12),
             ("curious", p.often("question") and p.rate("question") >= 25), ("enthusiastic", p.often("enthusiasm") and p.rate("enthusiasm") >= 12),
             ("talkative", per_day >= 25 or p.words_per_message >= 18), ("quiet", per_day <= 3 and p.words_per_message <= 8),
             ("serious", p.messages >= 30 and p.rate("laugh", "joke", "tease") <= 2)]
    return tuple(name for name, yes in found if yes)


class BehaviorProfiler:
    """``db`` is the store (for writing) or the scoped view of one chat (for reading)."""

    CACHED = 2000

    def __init__(self, db, days=30, half_life=14.0, preliminary=PRELIMINARY, stable=STABLE, weights=None, cache=None):
        self.db, self.days, self.half_life, self.preliminary, self.stable = db, days, half_life, preliminary, stable
        self.weights = weights or DIMENSIONS
        self._cache, self._lock = cache if cache is not None else (OrderedDict(), threading.Lock())

    def bound(self, db):
        """The same profiler reading through another (scoped) connection; the cache is keyed by group and shared."""
        return BehaviorProfiler(db, self.days, self.half_life, self.preliminary, self.stable, self.weights, (self._cache, self._lock))

    def _drop(self, group_id, member):
        with self._lock:
            self._cache.pop((group_id, member), None)

    # ---- learning
    def observe(self, group_id, sender_id, message_id, text, ts, found):
        """Adds one group-visible message. ``found`` comes from signals()."""
        if SENSITIVE.search(plain(text)) or self.db.user(sender_id).get("no_profile"):
            return
        with self.db.tx() as c:
            last = c.execute("SELECT MAX(last_ts) t FROM behavior_days WHERE group_id=? AND sender_id=?", (group_id, sender_id)).fetchone()["t"]
            c.execute("INSERT INTO behavior_days(group_id,sender_id,day,messages,substantive,sessions,words,last_ts) VALUES(?,?,?,1,?,?,?,?) ON CONFLICT DO UPDATE SET "
                      "messages=messages+1, substantive=substantive+excluded.substantive, sessions=sessions+excluded.sessions, words=words+excluded.words, "
                      "last_ts=max(last_ts,excluded.last_ts)", (group_id, sender_id, int(ts // 86400), int(substantive(text)), int(last is None or ts - last > SESSION_GAP), len(text.split()), ts))
            c.executemany("INSERT OR IGNORE INTO behavior_evidence VALUES(?,?,?,?,?)", [(group_id, sender_id, s, message_id, ts) for s in found])
        self._drop(group_id, sender_id)

    def amend(self, group_id, message_id, text=None):
        """The message was edited (``text``) or removed (None): what it used to show no longer counts."""
        with self.db.tx() as c:
            old = c.execute("SELECT sender_id, category, ts FROM behavior_evidence WHERE group_id=? AND message_id=?", (group_id, message_id)).fetchall()
            c.execute("DELETE FROM behavior_evidence WHERE group_id=? AND message_id=?", (group_id, message_id))
            if text and old:
                keep = signals(text) | ({"help"} & {r["category"] for r in old})
                c.executemany("INSERT INTO behavior_evidence VALUES(?,?,?,?,?)", [(group_id, old[0]["sender_id"], s, message_id, old[0]["ts"]) for s in keep])
        if old:
            self._drop(group_id, old[0]["sender_id"])

    def forget(self, member):
        with self._lock:
            for key in [k for k in self._cache if k[1] == member]:
                del self._cache[key]

    # ---- reading
    def profile(self, group_id, member, now) -> Profile:
        key, day = (group_id, member), int(now // 86400)
        with self._lock:
            hit = self._cache.get(key)
            if hit and hit[0] == day:
                self._cache.move_to_end(key)
                return hit[1]
        p = self._compute(group_id, member, now)
        with self._lock:
            self._cache[key] = (day, p)
            while len(self._cache) > self.CACHED:
                self._cache.popitem(last=False)
        return p

    def _compute(self, group_id, member, now) -> Profile:
        today, since = int(now // 86400), int(now // 86400) - self.days + 1
        rows = self.db.q("SELECT day, messages, substantive, sessions, words, last_ts FROM behavior_days WHERE group_id=? AND sender_id=? AND day>=? ORDER BY day", (group_id, member, since))
        if not rows:
            return Profile()
        weight = lambda d: 0.5 ** (max(0, today - d) / self.half_life)                               # noqa: E731
        total = sum(r["messages"] * weight(r["day"]) for r in rows)
        decayed, counts, occurrences, last = {}, {}, {}, {}
        for e in self.db.q("SELECT category, ts FROM behavior_evidence WHERE group_id=? AND sender_id=? AND ts>=? ORDER BY ts", (group_id, member, since * 86400)):
            c, ts = e["category"], e["ts"]
            counts[c] = counts.get(c, 0) + 1
            decayed[c] = decayed.get(c, 0) + weight(int(ts // 86400))
            if ts - last.get(c, -1e12) > OCCURRENCE_GAP:
                occurrences[c] = occurrences.get(c, 0) + 1
            last[c] = ts
        scores = {}
        for name, table in self.weights.items():
            x = sum(w * decayed.get(c, 0) / (total + 10) for c, w in table.items())
            scores[name] = round((50 if name != "aggression" else 0) + (50 if name != "aggression" else 100) * x / (1 + abs(x)))
        scores["aggression"] = max(0, scores["aggression"])
        have = {k: sum(r[k] for r in rows) for k in ("messages", "substantive", "sessions", "words")} | {"days": len(rows)}
        status = "stable" if _reached(self.stable, have) else "preliminary" if _reached(self.preliminary, have) else "incomplete"
        scores["activity"] = min(100, round(100 * have["messages"] / (have["messages"] + 5 * self.days)))
        p = Profile(status, "unknown", len(rows), rows[0]["day"] * 86400.0, max(r["last_ts"] for r in rows), have["messages"], have["substantive"], have["sessions"],
                    round(have["words"] / have["messages"], 1), round(min(0.95, have["substantive"] / (have["substantive"] + 15)), 2), scores, counts, occurrences)
        styles = _styles(p, len(rows)) if status != "incomplete" else ()
        return Profile(**{**p.__dict__, "label": _label(p), "styles": styles})

    def members(self, group_id, now, limit=60):
        """Members with enough messages for a statement about them, most active first."""
        since = int(now // 86400) - self.days + 1
        return [r["sender_id"] for r in self.db.q("SELECT sender_id, SUM(substantive) n FROM behavior_days WHERE group_id=? AND day>=? GROUP BY sender_id HAVING n>=? "
                                                  "ORDER BY n DESC LIMIT ?", (group_id, since, self.preliminary[0], limit))]

    def standout(self, group_id, now, *categories):
        """The one member this behavior is most typical of, as (member, Profile); None without repeated evidence or without a clear lead."""
        found = []
        for m in self.members(group_id, now):
            p = self.profile(group_id, m, now)
            if p.status != "incomplete" and p.often(*categories):
                found.append((sum(p.occurrences.get(c, 0) for c in categories), p.rate(*categories), m, p))
        found.sort(key=lambda x: x[:2], reverse=True)
        if not found or len(found) > 1 and found[0][0] == found[1][0]:
            return None
        return found[0][2], found[0][3]


class StyleLearner:
    """How a person likes to be answered, from how they write to the bot: averages only, no text is kept."""

    def __init__(self, store):
        self.store = store

    def observe(self, chat_id, sender_id, text, ts):
        p = plain(text)
        row = (float(len(p.split())), float(bool(_LAUGH.search(text) or _JOKE.search(p))), float("؟" in text or classify(text) == "question"),
               float(bool(re.search(r"کامل|توضیح|چرا|چطور|چجوری|بیشتر|دقیق|جزئیات", p))))
        with self.store.tx() as c:
            c.execute("INSERT INTO styles VALUES(?,?,1,?,?,?,?,?) ON CONFLICT DO UPDATE SET messages=min(messages+1,200), words=words+(excluded.words-words)/min(messages+1,40), "
                      "laughs=laughs+(excluded.laughs-laughs)/min(messages+1,40), questions=questions+(excluded.questions-questions)/min(messages+1,40), "
                      "details=details+(excluded.details-details)/min(messages+1,40), last_ts=excluded.last_ts", (chat_id, sender_id, *row, ts))


@dataclass(frozen=True)
class Style:
    brief: bool = False              # writes very short messages and does not ask for details
    detailed: bool = False
    joking: bool = False


def learned_style(db, who) -> Style:
    r = db.q("SELECT messages, words, laughs, details FROM styles WHERE chat_id=? AND sender_id=?", (who.chat_id, who.sender_id))
    if not r or r[0]["messages"] < 12:
        return Style()
    r = r[0]
    return Style(r["words"] <= 4 and r["details"] < 0.08, r["details"] >= 0.3 or r["words"] >= 18, r["laughs"] >= 0.25)
