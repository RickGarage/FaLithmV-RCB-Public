# -*- coding: utf-8 -*-
"""Scoped memory: the only door from an algorithm to anything personal.

``Principal`` = who is asking and where. Every read is bound to it:

    chat          may read                                        writes go to
    group g1      member facts of the asker *in g1*, g1 insight   scope 'member' (g1, asker)
    private b1    the asker's private facts + own member facts    scope 'private' (asker)

Reads go through ``Store.scoped``: SQLite repeats the same check (rcb/scoped.py). Writes are small closures
whose chat and sender are fixed here, so no object an algorithm holds leads to the unrestricted store.
"""
import json
import re
import time
from dataclasses import dataclass, replace

from falithmv.fa_text import STOP, plain, stem, tokens
from falithmv.followup import Focus, bare_act
from falithmv.segmenter import classify

from . import recollect
from .behavior import BehaviorProfiler, Profile, learned_style, signals
from .facts import PersonalFactMemory
from .insight import SENSITIVE, GroupInsight, topics_of
from .profile import NAMES
from .projects import UserProjectTracker


_COMMON = {stem(plain(w)) for w in STOP} | {stem(w) for w in "قراره کجا کجاست میریم بریم برم داریم دارم میشه هستن گفته گفتن میگه الان امروز حالا فالیتم چطوره چرا".split()}


_DAYS = {"امروز": 0, "امشب": 0, "دیروز": 1, "دیشب": 1, "پریروز": 2, "پریشب": 2}
_ASKING = {stem(w) for w in "چی چیا کجا کیو چند چندتا چقدر کدوم راستی یادته".split()}


_INTRO = re.compile(r"^(?:سلام |من |اسمم |اسم من )+\S+(?: هستم| ام)?$")


@dataclass(frozen=True)
class Principal:
    chat_id: str
    sender_id: str
    is_group: bool


class ChatView:
    """What an algorithm sees of the conversation (``ctx.chat``). Holds no way to reach another chat."""

    def __init__(self, store, insight: GroupInsight, voice, who: Principal, settings, tone="neutral", now=None,
                 replied=None, upto=None, profiler=None, message_id=""):
        db = store.scoped(who)
        self._db, self._who, self._insight = db, who, GroupInsight(db)          # read-only and bound to this chat
        self._names_in_groups, self.profiles = settings.use_first_name, settings.member_profiles
        self._set_profiling = lambda allow: (store.allow_profiling(who.sender_id, allow), self._profiler.forget(who.sender_id))
        self._set_user = lambda **cols: store.set_user(who.sender_id, **cols)
        self._set_alias = lambda name: insight.set_alias(who.chat_id, who.sender_id, name, self.now) if settings.learn_groups else None
        self._profiler = (profiler or BehaviorProfiler(store)).bound(db)
        self._forget_user = lambda: (store.forget_user(who.sender_id), self._profiler.forget(who.sender_id))
        self.now = time.time() if now is None else now
        self.is_group, self.tone, self.replied = who.is_group, tone, replied
        self._kept = settings.history_messages          # looks back as far as messages are kept at all
        self.memory = PersonalFactMemory(store, who, settings.memory_days, self.now, message_id)
        self.projects = UserProjectTracker(store, who, settings.memory_days, self.now, message_id, settings.project_followups)
        state = db.get_focus(who.chat_id, who.sender_id, self.now, settings.focus_minutes * 60)
        base = (replied or {}).get("meta", {}).get("focus")
        if not base and replied and replied["role"] == "user" and len(replied["text"].split()) <= 4:
            base = {"subject": replied["text"].strip(" ؟?!."), "kind": "knowledge"}     # «این چیه؟» under a short message
        base = base or state.get("focus")
        self.focus = Focus.from_dict(base)
        self.pending = state.get("pending", "")        # a confirmation the bot is waiting for
        self._voice, self._upto = voice, upto
        self._style = self._no_jokes = None
        self._found = {}

    # ---- language
    @property
    def style(self):
        """How to answer this person: what they asked for wins over what was learned from their messages."""
        if self._style is None:
            told, learned = self.memory.get("style"), learned_style(self._db, self._who)
            self._style = replace(learned, brief=told == "کوتاه", detailed=told == "مفصل") if told else learned
        return self._style

    @property
    def brief(self) -> bool:
        return self.style.brief

    @property
    def no_jokes(self) -> bool:
        if self._no_jokes is None:
            self._no_jokes = self.memory.get("humor") == "جدی"
        return self._no_jokes

    def say(self, key, **slots):
        """A phrasing in the tone of the message; somebody who jokes a lot is answered more playfully, somebody who asked not to is not."""
        tone = "serious" if self.no_jokes else "playful" if self.tone == "neutral" and self.style.joking else self.tone
        return self._voice.say(self._who.chat_id, key, tone, **slots)

    def pick(self, group, options) -> int:
        return self._voice.pick(self._who.chat_id, group, options)

    @staticmethod
    def join(items) -> str:
        """«الف، ب و ج»"""
        items = [str(i) for i in items]
        return " و ".join(filter(None, ["، ".join(items[:-1]), items[-1]])) if items else ""

    # ---- the person who is talking
    def first_name(self):
        """The name they told the bot here. The profile name, known from their private chat, needs their own
        consent *and* the operator's setting before it is used in a group; the database view checks the consent."""
        name = self.memory.get("name")
        if name or self.is_group and not self._names_in_groups:
            return name
        return self._user().get("first_name")

    def _user(self):
        return self._db.user(self._who.sender_id)

    def allow_name(self, allow: bool) -> bool:
        """Stores the person's decision about their profile name in groups; False when the operator turned it off."""
        self._set_user(name_in_groups=int(allow))
        return self._names_in_groups or not allow

    @property
    def opened_private(self) -> bool:
        return bool(self._user().get("opened_private"))

    def take_hint(self, min_gap_days=14) -> bool:
        """True when the «open my private chat» hint may be shown now; marks it as shown."""
        u = self._user()
        if not self.is_group or u.get("opened_private") or self.now - (u.get("hinted_at") or 0) < min_gap_days * 86400:
            return False
        self._set_user(hinted_at=self.now)
        return True

    def allow_profiling(self, allow: bool):
        """The person's own decision about being profiled in groups; «no» also deletes what was counted."""
        self._set_profiling(allow)

    def set_name(self, name):
        if self.is_group:
            self._set_alias(name)

    def forget_me(self):
        self._forget_user()

    def history(self, limit=30, mine=False):
        """Earlier messages of THIS chat, newest first."""
        return self._db.recent(self._who.chat_id, limit, self._who.sender_id if mine else None, self._upto)

    def last_question(self):
        """The question this person asked before the current message."""
        return next((m["text"] for m in self.history(8, mine=True) if classify(m["text"]) == "question" and not bare_act(m["text"])), "")

    def said_before(self, limit=6, window=1800.0):
        """What this person told in the current conversation, newest first."""
        rows = [self.replied] if self.replied and self.replied["role"] == "user" else []
        return [m["text"] for m in rows + self.history(limit, mine=True) if self.now - m["ts"] <= window]

    def last_reply(self, window=1800.0):
        """The bot's own last message to this person: {"text", "said"}; the replied one when they point at it."""
        if self.replied and self.replied["role"] == "bot":
            return {"text": self.replied["text"], "said": self.replied["meta"].get("said") or {}}
        rows = self.history(12)
        mine = {m["message_id"] for m in rows if m["sender_id"] == self._who.sender_id}
        for m in rows:
            if m["role"] == "bot" and self.now - m["ts"] <= window and (not self.is_group or m["reply_to"] in mine):
                return {"text": m["text"], "said": (json.loads(m["meta"] or "{}") if isinstance(m["meta"], str) else m["meta"]).get("said") or {}}
        return None

    def heard(self, words, limit=60, window=86400.0, least=2, member=None):
        """(sender, text) of the latest message of this chat that shares the content of a question; None when it is not clear."""
        content = lambda t: {stem(plain(w)) for w in tokens(t) if len(plain(w)) >= 3} - _COMMON                 # noqa: E731
        wanted, best = content(words) - {stem(plain(w)) for w in (self.alias(member) or "").split()}, (0, None)
        for m in self.history(limit) if wanted or member else ():
            text = m["text"]
            if m["role"] != "user" or self.now - m["ts"] > window or len(text) > 200 or len(text.split()) < 3 or _INTRO.search(plain(text)) or SENSITIVE.search(plain(text)) \
                    or member and m["sender_id"] != member or classify(text) == "question":
                continue
            if not member and plain(text).strip(" ؟?!.") == plain(words).strip(" ؟?!."):
                continue
            n = len(wanted & content(text))
            if n > best[0] or member and best[1] is None:
                best = n, (m["sender_id"], text)
        return best[1] if best[1] and (member or best[0] >= least) else None

    def recollect(self, question, kind="question"):
        """(query, [text]) of this person's own earlier messages in this chat that answer a question about them; (None, []) for other questions."""
        if question not in self._found:
            query = recollect.asked(question, kind)
            rows = [m for m in self.history(self._kept, mine=True) if not self.is_group or not SENSITIVE.search(plain(m["text"]))] if query else []
            self._found[question] = query, recollect.find(query, rows, self.now) if query else []
        return self._found[question]

    def others_said(self, window=1800.0):
        """The latest things other members wrote, newest first."""
        return [m["text"] for m in self.history(8) if m["role"] == "user" and m["sender_id"] != self._who.sender_id and self.now - m["ts"] <= window] if self.is_group else []

    def my_topics(self):
        return self._insight.topics(self._who.chat_id, self.now, self._who.sender_id) if self.is_group else []

    def recent_topics(self, limit=40, mine=False):
        """Topics of the latest messages of this chat, most frequent first."""
        count = {}
        for m in self.history(limit, mine):
            if m["role"] == "user" and not SENSITIVE.search(plain(m["text"])):
                for t, n in topics_of(m["text"]).items():
                    count[t] = count.get(t, 0) + n
        return sorted(count, key=count.get, reverse=True)[:3]

    # ---- the current group (all return empty values in a private chat)
    def group_info(self) -> dict:
        if not self.is_group:
            return {}
        g = self._db.group(self._who.chat_id)
        return {"title": g.get("title"), "username": g.get("username"), "seen_members": self._insight.member_count(self._who.chat_id)}

    def group(self, what, *args, **kw):
        """Insight of the current group: topics, talkers, pairs, disagreements, collaborators, mood, kind."""
        if not self.is_group:
            return None if what in ("mood", "kind") else []
        gid = self._who.chat_id
        if what == "talkers":
            return self._insight.talkers(gid, args[0], self.now, **kw)
        return getattr(self._insight, what)(gid, self.now, *args, **kw)

    # ---- how members of the current group behave
    def behavior(self, member) -> Profile:
        return self._profiler.profile(self._who.chat_id, member, self.now) if self.is_group and self.profiles else Profile()

    def standout(self, *categories):
        """(member, Profile) of the one this behavior is most typical of; None without repeated evidence."""
        return self._profiler.standout(self._who.chat_id, self.now, *categories) if self.is_group and self.profiles else None

    def active_members(self):
        return self._profiler.members(self._who.chat_id, self.now, 5) if self.is_group and self.profiles else []

    @property
    def replied_member(self) -> str:
        """The member whose message is being replied to: «این چه جور آدمیه؟»."""
        return self.replied["sender_id"] if self.is_group and self.replied and self.replied["role"] == "user" else ""

    @property
    def my_id(self) -> str:
        return self._who.sender_id

    def topics_between(self, since, until, mine=False):
        """What this chat was about in a stretch of time, most frequent first."""
        count = {}
        for m in self.history(400, mine):
            if since <= m["ts"] < until and m["role"] == "user" and not SENSITIVE.search(plain(m["text"])):
                for t, n in topics_of(m["text"]).items():
                    count[t] = count.get(t, 0) + n
        return sorted(count, key=count.get, reverse=True)[:3]

    def topics_since(self, start, end):
        """The same for whole days, counted back from today."""
        midnight = (self.now + 12600) // 86400 * 86400 - 12600
        return self.topics_between(midnight - start * 86400, midnight - (end - 1) * 86400, mine=not self.is_group)

    def said_between(self, since, until, limit=2):
        """The asker's own longer statements of that time, newest first."""
        return [m["text"] for m in self.history(400, True) if since <= m["ts"] < until and len(m["text"].split()) >= 4
                and classify(m["text"]) not in ("question", "request") and not SENSITIVE.search(plain(m["text"])) and "profanity" not in signals(m["text"])][:limit]

    def who_said(self, name, limit=200):
        """Members whose recent messages in THIS group contain a word, most often first. Questions about it do not count."""
        word, count = stem(plain(name)), {}
        for m in self.history(limit) if self.is_group and len(word) >= 3 else ():
            if m["role"] == "user" and classify(m["text"]) != "question" and not SENSITIVE.search(plain(m["text"])) \
                    and word in {stem(plain(w)) for w in tokens(m["text"])}:
                count[m["sender_id"]] = count.get(m["sender_id"], 0) + 1
        return sorted(count, key=count.get, reverse=True)

    def who_wrote(self, words, limit=200):
        """(member, message) of the latest message in THIS group that shares most of these words; None when it is not clear."""
        stems = lambda t: {stem(plain(w)) for w in tokens(t) if len(plain(w)) >= 3}                    # noqa: E731
        wanted, best = stems(words) - {stem(w) for w in STOP}, (0, None)
        for m in self.history(limit) if self.is_group and wanted else ():
            if m["role"] == "user" and classify(m["text"]) != "question" and len(m["text"]) <= 160 and not SENSITIVE.search(plain(m["text"])):
                n = len(wanted & stems(m["text"]))
                if n > best[0]:
                    best = n, (m["sender_id"], m["text"])
        return best[1] if best[0] >= max(1, len(wanted) / 2) else None

    def alias(self, member):
        return self._insight.alias(self._who.chat_id, member) if self.is_group else None

    def find_member(self, name):
        return self._insight.find_member(self._who.chat_id, name) if self.is_group else None

    def my_alias(self):
        return self.alias(self._who.sender_id)

    @staticmethod
    def is_first_name(word):
        return word in NAMES

    def is_me(self, member):
        return member == self._who.sender_id
