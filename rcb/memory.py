# -*- coding: utf-8 -*-
"""Scoped memory: the only door from an algorithm to anything personal.

``Principal`` = who is asking and where. Every read is bound to it:

    chat          may read                                        writes go to
    group g1      member facts of the asker *in g1*, g1 insight   scope 'member' (g1, asker)
    private b1    the asker's private facts + own member facts    scope 'private' (asker)

Reads go through ``Store.scoped``: SQLite repeats the same check (rcb/scoped.py). Writes are small closures
whose chat and sender are fixed here, so no object an algorithm holds leads to the unrestricted store.
"""
import time
from dataclasses import dataclass
from typing import List, Optional

from falithmv.fa_text import STOP, plain, stem, tokens
from falithmv.followup import Focus
from falithmv.security import detect_injection, detect_payloads, find_pii
from falithmv.segmenter import classify

from .insight import SENSITIVE, GroupInsight, topics_of

SINGLE = {"name", "city", "job", "style"}          # a new value replaces the old one (contradiction)


@dataclass(frozen=True)
class Principal:
    chat_id: str
    sender_id: str
    is_group: bool


@dataclass(frozen=True)
class Memory:
    kind: str
    value: str
    scope: str
    source: str            # explicit | statement
    confidence: float
    updated_at: float


def _write_fact(store, who, now, expires, kind, value, source, confidence) -> str:
    scope, gid, owner = ("member", who.chat_id, who.sender_id) if who.is_group else ("private", "", who.sender_id)
    norm = plain(value).replace(" ", "")
    with store.tx() as c:
        old = c.execute("SELECT id, norm FROM memories WHERE scope=? AND group_id=? AND owner_id=? AND kind=?",
                        (scope, gid, owner, kind)).fetchall()
        same = [r["id"] for r in old if r["norm"] == norm]
        if same:
            c.execute("UPDATE memories SET hits=hits+1, updated_at=?, expires_at=?, confidence=min(0.98, max(confidence, ?)+0.03) WHERE id=?",
                      (now, expires, confidence, same[0]))
            return "known"
        replaced = kind in SINGLE and bool(old)
        if replaced:
            c.executemany("DELETE FROM memories WHERE id=?", [(r["id"],) for r in old])
        opposite = {"like": "dislike", "dislike": "like"}.get(kind)
        if opposite:
            replaced = c.execute("DELETE FROM memories WHERE scope=? AND group_id=? AND owner_id=? AND kind=? AND norm=?",
                                 (scope, gid, owner, opposite, norm)).rowcount > 0
        c.execute("INSERT INTO memories(scope,group_id,owner_id,kind,norm,value,source,confidence,created_at,updated_at,expires_at) "
                  "VALUES(?,?,?,?,?,?,?,?,?,?,?)", (scope, gid, owner, kind, norm, value, source, confidence, now, now, expires))
        return "changed" if replaced else "new"

def _delete_facts(store, who, kind) -> int:
    where, args = ("scope='member' AND group_id=?", [who.chat_id]) if who.is_group else ("scope IN ('private','member')", [])
    with store.tx() as c:
        return c.execute(f"DELETE FROM memories WHERE {where} AND owner_id=? AND kind=?", (*args, who.sender_id, kind)).rowcount


class ScopedMemory:
    def __init__(self, store, who: Principal, days: int, now: float):
        self._db, self._who, self._now = store.scoped(who), who, now
        self._write = lambda *fact: _write_fact(store, who, now, now + days * 86400, *fact)
        self._delete = lambda kind: _delete_facts(store, who, kind)

    @staticmethod
    def storable(value: str) -> bool:
        """Data minimization: secrets, attacks and sensitive characteristics are never kept."""
        return bool(value.strip()) and len(value) <= 200 and not (
            find_pii(value) or SENSITIVE.search(plain(value)) or detect_injection(value) or detect_payloads(value) or "[محرمانه]" in value)

    def remember(self, kind: str, value: str, source="statement", confidence=0.8) -> Optional[str]:
        """Returns 'new', 'known', 'changed' or None (refused)."""
        value = value.strip(" .،,!؟")
        return self._write(kind, value, source, confidence) if self.storable(value) else None

    def forget(self, kind) -> int:
        """Deletes the asker's facts of one kind that are readable from this chat."""
        return self._delete(kind)

    def recall(self, kind: Optional[str] = None, limit=12) -> List[Memory]:
        w = self._who
        if w.is_group:
            where, args = "scope='member' AND group_id=? AND owner_id=?", [w.chat_id, w.sender_id]
        else:
            where, args = "scope IN ('private','member') AND owner_id=?", [w.sender_id]
        if kind:
            where, args = where + " AND kind=?", args + [kind]
        rows = self._db.q(f"SELECT * FROM memories WHERE {where} AND expires_at>? ORDER BY scope='private' DESC, updated_at DESC, id DESC LIMIT ?",
                             (*args, self._now, limit))
        seen, out = set(), []
        for r in rows:
            if (r["kind"], r["norm"]) not in seen and not (r["kind"] in SINGLE and any(m.kind == r["kind"] for m in out)):
                seen.add((r["kind"], r["norm"]))
                out.append(Memory(r["kind"], r["value"], r["scope"], r["source"], r["confidence"], r["updated_at"]))
        return out

    def get(self, kind) -> Optional[str]:
        m = self.recall(kind, 1)
        return m[0].value if m else None


class ChatView:
    """What an algorithm sees of the conversation (``ctx.chat``). Holds no way to reach another chat."""

    def __init__(self, store, insight: GroupInsight, voice, who: Principal, settings, tone="neutral", now=None,
                 replied=None, upto=None):
        db = store.scoped(who)
        self._db, self._who, self._insight = db, who, GroupInsight(db)          # read-only and bound to this chat
        self._names_in_groups = settings.use_first_name
        self._set_user = lambda **cols: store.set_user(who.sender_id, **cols)
        self._set_alias = lambda name: insight.set_alias(who.chat_id, who.sender_id, name, self.now) if settings.learn_groups else None
        self._forget_user = lambda: store.forget_user(who.sender_id)
        self.now = time.time() if now is None else now
        self.is_group, self.tone, self.replied = who.is_group, tone, replied
        self.memory = ScopedMemory(store, who, settings.memory_days, self.now)
        state = db.get_focus(who.chat_id, who.sender_id, self.now, settings.focus_minutes * 60)
        base = (replied or {}).get("meta", {}).get("focus")
        if not base and replied and replied["role"] == "user" and len(replied["text"].split()) <= 4:
            base = {"subject": replied["text"].strip(" ؟?!."), "kind": "knowledge"}     # «این چیه؟» under a short message
        base = base or state.get("focus")
        self.focus = Focus.from_dict(base)
        self.pending = state.get("pending", "")        # a confirmation the bot is waiting for
        self._voice, self._upto = voice, upto
        self.brief = self.memory.get("style") == "کوتاه"

    # ---- language
    def say(self, key, **slots):
        return self._voice.say(self._who.chat_id, key, self.tone, **slots)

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

    def set_name(self, name):
        if self.is_group:
            self._set_alias(name)

    def forget_me(self):
        self._forget_user()

    def history(self, limit=30, mine=False):
        """Earlier messages of THIS chat, newest first."""
        return self._db.recent(self._who.chat_id, limit, self._who.sender_id if mine else None, self._upto)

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

    def is_me(self, member):
        return member == self._who.sender_id
