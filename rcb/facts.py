# -*- coding: utf-8 -*-
"""Personal fact memory: what a person said about themselves, their pets, friends, tastes and habits.

Extraction is in rcb/profile.py. This module decides where a fact belongs, who may read it and what replaces what.

    said in            readable                                                   consent_level
    group g1           in g1 only: by its owner, and by others who ask in g1      scope
    private            by its owner in private only                               scope
    private, released  additionally in groups the owner is a member of            shared   («اسم سگم رو تو گروه بگو»)

SQLite repeats these rules in the scoped views (rcb/scoped.py), so a wrong query here returns nothing.
The view ``personal_facts`` lists all fields with their full names (fact_id, subject_sender_id, fact_key, ...).
"""
from dataclasses import dataclass
from typing import List, Optional

from falithmv.fa_text import plain, stem, terms
from falithmv.security import detect_injection, detect_payloads, find_pii

from .insight import SENSITIVE, topics_of
from .words import ALIASES

TYPES = {"name": "identity", "city": "identity", "age": "identity", "job": "occupation", "skill": "occupation", "like": "preference", "dislike": "preference",
         "favorite": "preference", "hobby": "interest", "game": "gaming", "goal": "goal", "birthday": "date", "habit": "recurring", "friend": "relation",
         "collaborator": "relation", "helper": "relation", "relative": "relation", "pet": "pet", "pet_age": "pet", "has_pet": "pet", "thing": "belonging", "own": "belonging", "workplace": "occupation", "has": "belonging", "status": "self_description", "date": "date", "does": "relation", "birth": "identity", "learns": "goal",
         "style": "communication", "humor": "communication", "trait": "self_description", "note": "note"}
SINGLE = {"name", "city", "job", "style", "age", "birthday", "humor", "pet", "pet_age", "thing", "favorite", "relative", "own", "workplace", "date", "does", "birth"}      # a new value replaces the old one
OPPOSITE = {"like": "dislike", "dislike": "like"}
HINTS = {"game": "بازی گیم", "hobby": "سرگرمی تفریح", "habit": "عادت برنامه هفتگی", "goal": "هدف آرزو", "friend": "دوست رفیق", "collaborator": "همکار همتیمی",
         "skill": "مهارت بلد", "birthday": "تولد", "age": "سن سال", "has_pet": "حیوون پت", "trait": "اخلاق شخصیت", "like": "علاقه", "workplace": "محل کار شغل", "habit": "عادت برنامه هفتگی", "status": "وضعیت", "birth": "متولد سال تولد", "job": "شغل کار", "city": "شهر خونه"}


def base(kind: str) -> str:
    """«pet:سگ» -> «pet»: the part after the colon says whose name or favourite it is."""
    return kind.split(":")[0]


def same_things(kind: str):
    """The kind and its synonyms: «does:بابا» -> «does:بابا», «does:پدر»."""
    head, _, thing = kind.partition(":")
    out = [kind]
    for i, w in enumerate(words := thing.split()):
        for group in ALIASES:
            if w in group:
                out += [f"{head}:{' '.join(words[:i] + [x] + words[i + 1:])}" for x in group if x != w]
    return out


@dataclass(frozen=True)
class Memory:
    kind: str
    value: str
    scope: str
    source: str            # explicit | statement | correction
    confidence: float
    updated_at: float

    @property
    def thing(self) -> str:
        return self.kind.partition(":")[2]


def _write(store, who, now, expires, message_id, kind, value, source, confidence) -> str:
    scope, gid, owner = ("member", who.chat_id, who.sender_id) if who.is_group else ("private", "", who.sender_id)
    norm = plain(value).replace(" ", "")
    with store.tx() as c:
        old = c.execute("SELECT id, norm, consent_level FROM memories WHERE scope=? AND group_id=? AND owner_id=? AND kind=?", (scope, gid, owner, kind)).fetchall()
        same = [r["id"] for r in old if r["norm"] == norm]
        if same:
            c.execute("UPDATE memories SET hits=hits+1, updated_at=?, last_confirmed_at=?, expires_at=?, confidence=min(0.98, max(confidence, ?)+0.03) WHERE id=?",
                      (now, now, expires, confidence, same[0]))
            return "known"
        replaced = base(kind) in SINGLE and bool(old)
        consent = old[0]["consent_level"] if replaced else "scope"             # a corrected name stays as public or private as it was
        if replaced:
            c.executemany("DELETE FROM memories WHERE id=?", [(r["id"],) for r in old])
            source = "correction"
        if kind in OPPOSITE:
            replaced = c.execute("DELETE FROM memories WHERE scope=? AND group_id=? AND owner_id=? AND kind=? AND norm=?",
                                 (scope, gid, owner, OPPOSITE[kind], norm)).rowcount > 0
        c.execute("INSERT INTO memories(scope,group_id,owner_id,kind,norm,value,source,confidence,created_at,updated_at,expires_at,fact_type,source_chat_id,"
                  "source_message_id,consent_level,sensitivity_level,last_confirmed_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                  (scope, gid, owner, kind, norm, value, source, confidence, now, now, expires, TYPES.get(base(kind), "other"), who.chat_id, message_id, consent,
                   "personal" if base(kind) in ("note", "age", "birthday") else "normal", now))
        return "changed" if replaced else "new"


def _where(who):
    return ("scope='member' AND group_id=?", [who.chat_id]) if who.is_group else ("scope IN ('private','member')", [])


def _delete(store, who, kinds) -> int:
    """``kinds`` ending with ':' stand for all keys of that kind."""
    where, args = _where(who)
    with store.tx() as c:
        for k in kinds:                                    # the sentence it came from would still be quoted by «دیروز چی گفتم؟»
            told = c.execute(f"SELECT source_chat_id, source_message_id FROM memories WHERE {where} AND owner_id=? AND (kind=? OR kind GLOB ?)",
                             (*args, who.sender_id, k, k + "*" if k.endswith(":") else k)).fetchall()
            c.executemany("DELETE FROM messages WHERE chat_id=? AND message_id=? AND sender_id=?", [(r[0], r[1], who.sender_id) for r in told if r[1]])
        return sum(c.execute(f"DELETE FROM memories WHERE {where} AND owner_id=? AND (kind=? OR kind GLOB ?)",
                             (*args, who.sender_id, k, k + "*" if k.endswith(":") else k)).rowcount for k in kinds)


def _share(store, who, kind, allow) -> int:
    """Consent is given or withdrawn in the private chat, for facts that were said there."""
    if who.is_group:
        return 0
    with store.tx() as c:
        return c.execute("UPDATE memories SET consent_level=? WHERE scope='private' AND owner_id=? AND kind=? AND sensitivity_level='normal'",
                         ("shared" if allow else "scope", who.sender_id, kind)).rowcount


class PersonalFactMemory:
    """Bound to one chat and one sender. ``remember`` and ``recall`` never leave that boundary."""

    def __init__(self, store, who, days: int, now: float, message_id: str = ""):
        self._db, self._who, self._now = store.scoped(who), who, now
        self._write = lambda *fact: _write(store, who, now, now + days * 86400, message_id, *fact)
        self._delete = lambda kinds: _delete(store, who, kinds)
        self._share = lambda kind, allow: _share(store, who, kind, allow)

    @staticmethod
    def storable(value: str) -> bool:
        """Data minimization: secrets, attacks and sensitive characteristics are never kept."""
        return bool(value.strip()) and len(value) <= 200 and not (
            find_pii(value) or SENSITIVE.search(plain(value)) or detect_injection(value) or detect_payloads(value) or "[محرمانه]" in value)

    def remember(self, kind: str, value: str, source="statement", confidence=0.8) -> Optional[str]:
        """Returns 'new', 'known', 'changed' or None (refused)."""
        value = value.strip(" .،,!؟")
        return self._write(kind, value, source, confidence) if self.storable(value) and self.storable(kind) else None

    def forget(self, *kinds) -> int:
        """Deletes the asker's facts of some kinds that are readable from this chat."""
        return self._delete(kinds)

    def share(self, kind, allow=True) -> int:
        """The owner decides, in private, whether a private fact may be mentioned in their groups."""
        return self._share(kind, allow)

    def _facts(self, rows, limit) -> List[Memory]:
        seen, out = set(), []
        for r in rows:
            single = base(r["kind"]) in SINGLE and any(m.kind == r["kind"] for m in out)
            if (r["kind"], r["norm"]) not in seen and not single:
                seen.add((r["kind"], r["norm"]))
                out.append(Memory(r["kind"], r["value"], r["scope"], r["source"], r["confidence"], r["updated_at"]))
        return out[:limit]

    def recall(self, kind: Optional[str] = None, limit=12, prefix=False) -> List[Memory]:
        """The asker's own facts; one indexed lookup when ``kind`` is given («pet:» = every pet)."""
        extra, args = "", []
        if kind:
            extra, args = (" AND kind GLOB ?", [kind + "*"]) if prefix or kind.endswith(":") else (" AND kind=?", [kind])
        where, scope = _where(self._who)
        sql = f"SELECT kind,norm,value,scope,source,confidence,updated_at,id FROM memories WHERE {where} AND owner_id=?{extra} AND expires_at>?"
        rows = self._db.q(sql + " ORDER BY scope='private' DESC, updated_at DESC, id DESC LIMIT ?", (*scope, self._who.sender_id, *args, self._now, limit + 8))
        if self._who.is_group:                         # released private facts, after what was said here
            rows += self._db.q(f"SELECT kind,norm,value,'private' scope,source,confidence,updated_at FROM shared_facts WHERE owner_id=?{extra} AND expires_at>? "
                               "ORDER BY updated_at DESC LIMIT ?", (self._who.sender_id, *args, self._now, limit + 8))
        return self._facts(rows, limit)

    def get(self, kind) -> Optional[str]:
        m = self.recall(kind, 1)
        return m[0].value if m else None

    def among(self, kinds, limit=4) -> List[Memory]:
        """Facts of the first of several kinds that has any. «has?خواهر» = what was counted about sisters; a synonym or «خواهر کوچیک» also counts for «خواهر»."""
        for kind in kinds:
            head, word = kind.split("?") if "?" in kind else (kind, "")
            found = [f for f in self.recall(head, 12) if not word or stem(word) in f.value]
            for other in [] if found or ":" not in kind or kind.endswith(":") else same_things(kind):
                found = found or self.recall(other, limit) or self.recall(other + " ", limit, prefix=True)
            if found:
                return found[:limit]
        return []

    def of_member(self, member, kind, limit=3) -> List[Memory]:
        """Facts another member told *this* group (or released). Always empty in a private chat."""
        rows = self._db.q("SELECT kind,norm,value,'member' scope,source,confidence,updated_at FROM shared_facts WHERE owner_id=? AND kind=? AND expires_at>? "
                          "ORDER BY updated_at DESC LIMIT ?", (member, kind, self._now, limit))
        return self._facts(rows, limit)

    def search(self, question, limit=3) -> List[Memory]:
        """Own facts that share a content word with the question: in the value, the key or the words for that kind of fact."""
        about = lambda text: {stem(plain(w)) for w in terms(text)} | set(topics_of(text))                                           # noqa: E731
        asked, words = about(question), lambda f: about(f"{f.value} {f.thing} {HINTS.get(base(f.kind), '')}")
        ranked = sorted(((len(asked & words(f)), f) for f in self.recall(limit=60)), key=lambda x: (-x[0], -x[1].updated_at))
        return [f for n, f in ranked if n][:limit]
