# -*- coding: utf-8 -*-
"""Persistent storage of chats. Physically separate from the global knowledge database.

Scopes are enforced by the schema itself: a ``private`` row cannot carry a group id and a
``group``/``member`` row cannot exist without one. Callers above this layer never build queries;
they go through rcb/memory.py, which binds every read to the current chat and sender, and what they
read comes from ``Store.scoped()``, where SQLite itself enforces the same boundary (rcb/scoped.py).

The files are not encrypted at rest; they are readable by their owner only (falithmv/files.py).
"""
import json
import logging
import math
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from falithmv.files import private_dir, private_file
from .scoped import GuardedReader

log = logging.getLogger("rcb.store")

MIGRATIONS = ["""
CREATE TABLE users(
  sender_id TEXT PRIMARY KEY, private_chat_id TEXT UNIQUE CHECK(private_chat_id IS NULL OR private_chat_id GLOB 'b*'),
  first_name TEXT, profile_at REAL, first_seen REAL, last_seen REAL, hinted_at REAL);
CREATE TABLE groups(
  chat_id TEXT PRIMARY KEY CHECK(chat_id GLOB 'g*'), title TEXT, username TEXT, chat_type TEXT,
  meta_at REAL, first_seen REAL, active INTEGER DEFAULT 1);
CREATE TABLE messages(
  chat_id TEXT, message_id TEXT, sender_id TEXT, role TEXT, ts REAL, text TEXT, reply_to TEXT, meta TEXT,
  PRIMARY KEY(chat_id, message_id)) WITHOUT ROWID;
CREATE INDEX ix_messages_time ON messages(chat_id, ts);
CREATE INDEX ix_messages_sender ON messages(sender_id, chat_id, ts);
CREATE TABLE seen(key TEXT PRIMARY KEY, ts REAL) WITHOUT ROWID;
CREATE INDEX ix_seen_ts ON seen(ts);
CREATE TABLE inbox(id INTEGER PRIMARY KEY, chat_id TEXT, message_id TEXT, payload TEXT, ts REAL, UNIQUE(chat_id, message_id));
CREATE TABLE focus(chat_id TEXT, sender_id TEXT, data TEXT, ts REAL, PRIMARY KEY(chat_id, sender_id)) WITHOUT ROWID;
CREATE TABLE memories(
  id INTEGER PRIMARY KEY, scope TEXT NOT NULL, group_id TEXT NOT NULL DEFAULT '', owner_id TEXT NOT NULL DEFAULT '',
  kind TEXT NOT NULL, norm TEXT NOT NULL, value TEXT NOT NULL, source TEXT NOT NULL, confidence REAL NOT NULL,
  hits INTEGER DEFAULT 1, created_at REAL, updated_at REAL, expires_at REAL,
  CHECK((scope='private' AND group_id='' AND owner_id<>'') OR (scope='member' AND group_id GLOB 'g*' AND owner_id<>'')
     OR (scope='group' AND group_id GLOB 'g*' AND owner_id='')),
  UNIQUE(scope, group_id, owner_id, kind, norm));
CREATE INDEX ix_memories_owner ON memories(owner_id, scope, group_id);
CREATE INDEX ix_memories_expiry ON memories(expires_at);
CREATE TABLE members(
  group_id TEXT, sender_id TEXT, alias TEXT, alias_conf REAL DEFAULT 0, messages INTEGER DEFAULT 0, last_ts REAL,
  PRIMARY KEY(group_id, sender_id)) WITHOUT ROWID;
CREATE TABLE topics(
  group_id TEXT, sender_id TEXT, topic TEXT, kind TEXT, weight REAL, hits INTEGER, last_ts REAL,
  PRIMARY KEY(group_id, topic, sender_id)) WITHOUT ROWID;
CREATE TABLE edges(
  group_id TEXT, a TEXT, b TEXT, replies REAL DEFAULT 0, agree REAL DEFAULT 0, disagree REAL DEFAULT 0,
  last_ts REAL, PRIMARY KEY(group_id, a, b)) WITHOUT ROWID;
CREATE TABLE group_stats(
  group_id TEXT PRIMARY KEY, total INTEGER, weight REAL, laugh REAL, question REAL, disagree REAL, thanks REAL, last_ts REAL);
""", """
ALTER TABLE users ADD COLUMN name_in_groups INTEGER NOT NULL DEFAULT 0;
"""]
CORRUPT_DAYS = 7                       # an unreadable database is kept this long for a manual rescue


class Reads:
    """Queries shared by the full store and by the scoped view that algorithms get."""

    def one(self, sql, args=()):
        rows = self.q(sql, args)
        return rows[0] if rows else None

    def user(self, sender_id):
        r = self.one("SELECT * FROM users WHERE sender_id=?", (sender_id,))
        return dict(r) if r else {}

    def group(self, chat_id):
        r = self.one("SELECT * FROM groups WHERE chat_id=?", (chat_id,))
        return dict(r) if r else {}

    def message(self, chat_id, message_id):
        r = self.one("SELECT * FROM messages WHERE chat_id=? AND message_id=?", (chat_id, message_id)) if message_id else None
        return {**dict(r), "meta": json.loads(r["meta"])} if r else None

    def recent(self, chat_id, limit=30, sender_id=None, before=None):
        sql, args = "SELECT * FROM messages WHERE chat_id=? AND ts<=?", [chat_id, before if before is not None else 9e12]
        if sender_id:
            sql, args = sql + " AND sender_id=?", args + [sender_id]
        return [dict(r) for r in self.q(sql + " ORDER BY ts DESC, message_id DESC LIMIT ?", (*args, limit))]

    def get_focus(self, chat_id, sender_id, now, max_age):
        r = self.one("SELECT data FROM focus WHERE chat_id=? AND sender_id=? AND ts>=?", (chat_id, sender_id, now - max_age))
        return json.loads(r["data"]) if r else {}


class ScopedStore(Reads):
    """What one chat and sender may read. It has no reference to the full store."""

    def __init__(self, fetch):
        self.q = fetch


class Store(Reads):
    def __init__(self, path, half_life_days: float = 21.0, backup: bool = False):
        self.path = str(path)
        self.lock = threading.RLock()
        self.half_life = half_life_days * 86400
        self._depth = 0
        self._backup = Path(self.path + ".bak") if backup else None
        private_dir(Path(self.path).parent)
        self.conn = self._open()
        self._migrate()
        self._reader = GuardedReader(self.path, self._decay)

    # ------------------------------------------------------------------ opening / recovery
    def _decay(self, w, dt):
        return (w or 0.0) * math.pow(0.5, max(0.0, dt or 0.0) / self.half_life)

    def _connect(self):
        private_file(self.path)                            # -wal and -shm inherit the permissions of this file
        conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.create_function("decay", 2, self._decay, deterministic=True)
        for p in ("journal_mode=WAL", "synchronous=NORMAL", "secure_delete=ON", "busy_timeout=10000", "cache_size=-8000"):
            conn.execute(f"PRAGMA {p}")
        return conn

    def _open(self):
        try:
            conn = self._connect()
            if conn.execute("PRAGMA quick_check(1)").fetchone()[0] == "ok":
                return conn
            conn.close()
        except sqlite3.DatabaseError as e:
            log.error("chat database is unreadable: %s", type(e).__name__)
        broken = f"{self.path}.corrupt-{int(time.time())}"
        os.replace(self.path, broken)
        for ext in ("-wal", "-shm"):
            Path(self.path + ext).unlink(missing_ok=True)
        private_file(broken)
        private_file(self.path)
        if self._backup and self._backup.exists():
            Path(self.path).write_bytes(self._backup.read_bytes())
            log.error("restored the chat database from its last backup")
        return self._connect()

    def _migrate(self):
        version = self.conn.execute("PRAGMA user_version").fetchone()[0]
        for i, script in enumerate(MIGRATIONS[version:], start=version + 1):
            self.conn.executescript(f"BEGIN; {script} PRAGMA user_version={i}; COMMIT;")

    @contextmanager
    def tx(self):
        """Nested-safe transaction; an exception rolls the whole outer block back."""
        with self.lock:
            if self._depth == 0:
                self.conn.execute("BEGIN IMMEDIATE")
            self._depth += 1
            try:
                yield self.conn
            except BaseException:
                self._depth -= 1
                if self._depth == 0:
                    self.conn.execute("ROLLBACK")
                raise
            self._depth -= 1
            if self._depth == 0:
                self.conn.execute("COMMIT")

    def q(self, sql, args=()):
        with self.lock:
            return self.conn.execute(sql, args).fetchall()

    def scoped(self, who) -> ScopedStore:
        """Read access for one ``Principal``; the boundary is enforced by the database, not by the caller."""
        fetch = self._reader.fetch
        return ScopedStore(lambda sql, args=(): fetch(who, sql, args))

    def close(self):
        self._reader.close()
        with self.lock:
            self.conn.close()

    # ------------------------------------------------------------------ updates
    def first_time(self, key: str, now: float) -> bool:
        """True exactly once per update key (deduplication survives restarts)."""
        with self.tx() as c:
            return c.execute("INSERT OR IGNORE INTO seen VALUES(?,?)", (key, now)).rowcount == 1

    def inbox_add(self, chat_id, message_id, payload: dict, now):
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO inbox(chat_id,message_id,payload,ts) VALUES(?,?,?,?)",
                      (chat_id, message_id, json.dumps(payload, ensure_ascii=False), now))

    def inbox_edit(self, chat_id, message_id, payload: dict):
        with self.tx() as c:
            c.execute("UPDATE inbox SET payload=? WHERE chat_id=? AND message_id=?",
                      (json.dumps(payload, ensure_ascii=False), chat_id, message_id))

    def inbox_done(self, chat_id, message_ids):
        with self.tx() as c:
            c.executemany("DELETE FROM inbox WHERE chat_id=? AND message_id=?", [(chat_id, m) for m in message_ids])

    def inbox_pending(self):
        return [json.loads(r["payload"]) for r in self.q("SELECT payload FROM inbox ORDER BY id")]

    # ------------------------------------------------------------------ people and chats
    def see_user(self, sender_id, now, private_chat_id=None):
        with self.tx() as c:
            c.execute("INSERT INTO users(sender_id,first_seen,last_seen) VALUES(?,?,?) "
                      "ON CONFLICT(sender_id) DO UPDATE SET last_seen=excluded.last_seen", (sender_id, now, now))
            if private_chat_id:
                c.execute("UPDATE users SET private_chat_id=? WHERE sender_id=?", (private_chat_id, sender_id))

    def set_user(self, sender_id, **cols):
        assert set(cols) <= {"first_name", "profile_at", "hinted_at", "name_in_groups"}
        with self.tx() as c:
            c.execute(f"UPDATE users SET {','.join(k + '=?' for k in cols)} WHERE sender_id=?", (*cols.values(), sender_id))

    def see_group(self, chat_id, now, active=1):
        with self.tx() as c:
            c.execute("INSERT INTO groups(chat_id,first_seen,active) VALUES(?,?,?) "
                      "ON CONFLICT(chat_id) DO UPDATE SET active=excluded.active", (chat_id, now, active))

    def set_group_meta(self, chat_id, title, username, chat_type, now):
        with self.tx() as c:
            c.execute("UPDATE groups SET title=?,username=?,chat_type=?,meta_at=? WHERE chat_id=?",
                      (title, username, chat_type, now, chat_id))

    # ------------------------------------------------------------------ messages
    def add_message(self, chat_id, message_id, sender_id, role, ts, text, reply_to="", meta=None):
        with self.tx() as c:
            c.execute("INSERT OR IGNORE INTO messages VALUES(?,?,?,?,?,?,?,?)",
                      (chat_id, message_id, sender_id, role, ts, text, reply_to or "", json.dumps(meta or {}, ensure_ascii=False)))

    def edit_message(self, chat_id, message_id, text):
        with self.tx() as c:
            c.execute("UPDATE messages SET text=? WHERE chat_id=? AND message_id=?", (text, chat_id, message_id))

    def delete_message(self, chat_id, message_id):
        with self.tx() as c:
            c.execute("DELETE FROM messages WHERE chat_id=? AND message_id=?", (chat_id, message_id))

    # ------------------------------------------------------------------ focus
    def set_focus(self, chat_id, sender_id, data, now):
        with self.tx() as c:
            c.execute("INSERT OR REPLACE INTO focus VALUES(?,?,?,?)", (chat_id, sender_id, json.dumps(data, ensure_ascii=False), now))

    # ------------------------------------------------------------------ housekeeping
    def maintain(self, now, history_messages, history_days, memory_limit):
        """Expiry, retention and bounded growth. Safe to call at any time."""
        self._drop_corrupt(CORRUPT_DAYS)
        with self.tx() as c:
            c.execute("DELETE FROM memories WHERE expires_at < ?", (now,))
            c.execute("DELETE FROM seen WHERE ts < ?", (now - 3 * 86400,))
            c.execute("DELETE FROM focus WHERE ts < ?", (now - 86400,))
            c.execute("DELETE FROM messages WHERE ts < ?", (now - history_days * 86400,))
            for r in c.execute("SELECT chat_id, COUNT(*) n FROM messages GROUP BY chat_id HAVING n > ?", (history_messages,)).fetchall():
                c.execute("DELETE FROM messages WHERE chat_id=? AND message_id IN (SELECT message_id FROM messages "
                          "WHERE chat_id=? ORDER BY ts LIMIT ?)", (r["chat_id"], r["chat_id"], r["n"] - history_messages))
            for r in c.execute("SELECT scope,group_id,owner_id,COUNT(*) n FROM memories GROUP BY 1,2,3 HAVING n > ?", (memory_limit,)).fetchall():
                c.execute("DELETE FROM memories WHERE id IN (SELECT id FROM memories WHERE scope=? AND group_id=? AND owner_id=? "
                          "ORDER BY confidence, updated_at LIMIT ?)", (r["scope"], r["group_id"], r["owner_id"], r["n"] - memory_limit))
            c.execute("DELETE FROM topics WHERE decay(weight, ? - last_ts) < 0.05", (now,))
            c.execute("DELETE FROM edges WHERE decay(replies, ? - last_ts) < 0.05", (now,))
            c.execute("DELETE FROM topics WHERE kind IN ('term','joke') AND (group_id, topic) IN (SELECT group_id, topic FROM (SELECT group_id, topic, "
                      "ROW_NUMBER() OVER (PARTITION BY group_id ORDER BY decay(weight, ? - last_ts) DESC) rn FROM topics WHERE kind IN ('term','joke')) WHERE rn > 200)", (now,))

    def backup(self):
        if not self._backup:
            return False
        tmp = Path(str(self._backup) + ".tmp")
        tmp.unlink(missing_ok=True)
        private_file(tmp)
        with self.lock:
            dst = sqlite3.connect(tmp)
            try:
                self.conn.backup(dst)
            finally:
                dst.close()
        os.replace(tmp, self._backup)
        return True

    def forget_user(self, sender_id):
        """Deletes everything that belongs to one person, in every chat, including the backup copy."""
        with self.tx() as c:
            u = c.execute("SELECT private_chat_id FROM users WHERE sender_id=?", (sender_id,)).fetchone()
            if u and u["private_chat_id"]:
                for t in ("messages", "focus", "inbox"):
                    c.execute(f"DELETE FROM {t} WHERE chat_id=?", (u["private_chat_id"],))
            c.execute("DELETE FROM memories WHERE owner_id=?", (sender_id,))
            for t in ("messages", "focus", "topics", "members", "users"):
                c.execute(f"DELETE FROM {t} WHERE sender_id=?", (sender_id,))
            c.execute("DELETE FROM edges WHERE a=? OR b=?", (sender_id, sender_id))
        with self.lock:
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        self._drop_corrupt(0)
        self.backup()

    def _drop_corrupt(self, max_age_days):
        """Old unreadable copies hold people's messages too, so they fall under the same deletion promise."""
        for p in Path(self.path).parent.glob(Path(self.path).name + ".corrupt-*"):
            if time.time() - p.stat().st_mtime >= max_age_days * 86400:
                p.unlink(missing_ok=True)
