# -*- coding: utf-8 -*-
"""پایگاه‌دانشِ عمومی (SQLite): سندها، تکه‌های متن، حقایق و کش پاسخ.

اینجا فقط یافته‌های وب نگه داشته می‌شود؛ متنِ پیام‌های کاربران هرگز وارد این پایگاه نمی‌شود
کلیدِ کشِ پاسخ هم درهم‌ساز (hash) است، نه متنِ سؤال. (حافظه‌ی گفتگوها جدا و محدودشده است: rcb/store.py).
"""
import hashlib
import json
import re
import sqlite3
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from .files import private_dir, private_file
from .fa_text import ZWNJ, tokens, stem

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents(
  id INTEGER PRIMARY KEY, url TEXT UNIQUE, title TEXT, domain TEXT, fetched_at INTEGER);
CREATE TABLE IF NOT EXISTS chunks(
  id INTEGER PRIMARY KEY, doc_id INTEGER, text TEXT, hash TEXT UNIQUE,
  keywords TEXT, origin TEXT, created_at INTEGER);
CREATE TABLE IF NOT EXISTS facts(
  id INTEGER PRIMARY KEY, relation TEXT, subject TEXT, value TEXT, text TEXT,
  confidence REAL, source_url TEXT, created_at INTEGER, UNIQUE(relation, subject, value));
CREATE TABLE IF NOT EXISTS qa_cache(
  key TEXT PRIMARY KEY, answer TEXT, confidence REAL,
  sources TEXT, meta TEXT, created_at INTEGER);
CREATE TABLE IF NOT EXISTS metrics(
  id INTEGER PRIMARY KEY, ts INTEGER, algorithm INTEGER, ms INTEGER, status TEXT);
CREATE INDEX IF NOT EXISTS ix_chunks_doc ON chunks(doc_id);
CREATE INDEX IF NOT EXISTS ix_cache_age ON qa_cache(created_at);
"""
SCHEMA_VERSION = 2


def _fts_form(text: str) -> str:
    return text.replace(ZWNJ, " ")


def _digest(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


class Database:
    def __init__(self, path: str):
        self.path = path
        self.lock = threading.RLock()
        if path != ":memory:":
            private_dir(Path(path).parent)
            private_file(path)
        self._defer = 0                 # داخل bulk() می‌شود تا commitها دسته‌ای شوند
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        with self.lock:
            if self.conn.execute("PRAGMA user_version").fetchone()[0] < SCHEMA_VERSION:
                # نسخه‌ی صفر متنِ همه‌ی ورودی‌ها و نسخه‌ی یک متنِ سؤال‌ها را نگه می‌داشت؛ هر دو پاک می‌شوند
                self.conn.execute("PRAGMA secure_delete=ON")
                self.conn.execute("DROP TABLE IF EXISTS history")
                self.conn.execute("DROP TABLE IF EXISTS qa_cache")
                self.conn.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
            self.conn.executescript(SCHEMA)
            try:
                self.conn.execute("CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts USING fts5("
                                  "text, tokenize='unicode61 remove_diacritics 2')")
                self.fts = True
            except sqlite3.OperationalError:
                self.fts = False
            # WAL + synchronous=NORMAL: صدها INSERTِ ذخیره‌ی تکه‌ها چند برابر سریع‌تر می‌شوند
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.execute("PRAGMA cache_size=-8000")
            self.conn.execute("PRAGMA temp_store=MEMORY")
            self.conn.commit()
        self._stats = (0.0, {})

    def _commit(self):
        if not self._defer:
            self.conn.commit()

    @contextmanager
    def bulk(self):
        """همه‌ی نوشتن‌های داخل این بلوک در یک تراکنش انجام می‌شوند (سرعت چند برابر)."""
        with self.lock:
            self._defer += 1
            try:
                yield self
            except BaseException:
                if self._defer == 1:
                    self.conn.rollback()
                raise
            finally:
                self._defer -= 1
                if not self._defer:
                    self.conn.commit()

    def close(self):
        with self.lock:
            self.conn.close()

    def prune(self, max_chunks: int, cache_ttl_days: int):
        """رشدِ پایگاه را مهار می‌کند: کشِ کهنه و قدیمی‌ترین تکه‌ها حذف می‌شوند."""
        with self.bulk():
            self.conn.execute("DELETE FROM qa_cache WHERE created_at < ?", (time.time() - cache_ttl_days * 86400,))
            self.conn.execute("DELETE FROM metrics WHERE ts < ?", (time.time() - 30 * 86400,))
            extra = self.conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0] - max_chunks
            if extra > 0:
                ids = [r[0] for r in self.conn.execute("SELECT id FROM chunks ORDER BY id LIMIT ?", (extra,))]
                self.conn.executemany("DELETE FROM chunks WHERE id=?", [(i,) for i in ids])
                if self.fts:
                    self.conn.executemany("DELETE FROM chunks_fts WHERE rowid=?", [(i,) for i in ids])
                self.conn.execute("DELETE FROM documents WHERE id NOT IN (SELECT doc_id FROM chunks)")

    # ------------------------------------------------------------ اسناد / تکه‌ها
    def add_document(self, url: str, title: str = "", domain: str = "") -> int:
        with self.lock:
            row = self.conn.execute("SELECT id FROM documents WHERE url=?", (url,)).fetchone()
            if row:
                return row["id"]
            cur = self.conn.execute("INSERT INTO documents(url,title,domain,fetched_at) VALUES(?,?,?,?)",
                                    (url, title, domain, int(time.time())))
            self._commit()
            return cur.lastrowid

    def add_chunk(self, doc_id: int, text: str, origin: str = "page") -> bool:
        h = hashlib.sha1(re.sub(r"\s+", "", text).encode("utf-8")).hexdigest()
        kw = " ".join(stem(t) for t in tokens(text))[:600]
        with self.lock:
            try:
                cur = self.conn.execute(
                    "INSERT INTO chunks(doc_id,text,hash,keywords,origin,created_at) VALUES(?,?,?,?,?,?)",
                    (doc_id, text, h, kw, origin, int(time.time())))
            except sqlite3.IntegrityError:
                return False
            if self.fts:
                self.conn.execute("INSERT INTO chunks_fts(rowid,text) VALUES(?,?)",
                                  (cur.lastrowid, _fts_form(text)))
            self._commit()
            return True

    def search_chunks(self, words, limit: int = 30):
        words = [w for w in words if w]
        if not words:
            return []
        with self.lock:
            rows = []
            if self.fts:
                q = " OR ".join('"%s"' % w.replace('"', "") for w in words)
                try:
                    rows = self.conn.execute(
                        "SELECT c.text, d.url, d.title, d.domain FROM chunks_fts f "
                        "JOIN chunks c ON c.id=f.rowid LEFT JOIN documents d ON d.id=c.doc_id "
                        "WHERE chunks_fts MATCH ? ORDER BY bm25(chunks_fts) LIMIT ?",
                        (q, limit)).fetchall()
                except sqlite3.OperationalError:
                    rows = []
            if not rows:
                like = " OR ".join(["c.keywords LIKE ?"] * len(words))
                rows = self.conn.execute(
                    "SELECT c.text, d.url, d.title, d.domain FROM chunks c "
                    "LEFT JOIN documents d ON d.id=c.doc_id WHERE " + like + " LIMIT ?",
                    [f"%{w}%" for w in words] + [limit]).fetchall()
            return [dict(r) for r in rows]

    # ------------------------------------------------------------ حقایق
    def add_fact(self, relation, subject, value, text, confidence, source_url=""):
        with self.lock:
            self.conn.execute(
                "INSERT INTO facts(relation,subject,value,text,confidence,source_url,created_at) "
                "VALUES(?,?,?,?,?,?,?) ON CONFLICT(relation,subject,value) DO UPDATE SET "
                "confidence=max(confidence,excluded.confidence), text=excluded.text, created_at=excluded.created_at",
                (relation, subject, value, text, confidence, source_url, int(time.time())))
            self._commit()

    def get_fact(self, relation, subject, min_conf=0.6, max_age: float = None):
        with self.lock:
            r = self.conn.execute(
                "SELECT * FROM facts WHERE relation=? AND subject=? AND confidence>=? AND created_at>=? "
                "ORDER BY confidence DESC, created_at DESC LIMIT 1",
                (relation, subject, min_conf, time.time() - max_age if max_age else 0)).fetchone()
            return dict(r) if r else None

    def del_fact(self, relation, subject, value):
        with self.lock:
            self.conn.execute("DELETE FROM facts WHERE relation=? AND subject=? AND value=?",
                              (relation, subject, value))
            self._commit()

    def del_cached(self, key):
        with self.lock:
            self.conn.execute("DELETE FROM qa_cache WHERE key=?", (_digest(key),))
            self._commit()

    # ------------------------------------------------------------ کش پاسخ
    def put_cached(self, key, answer, confidence, sources, meta=None):
        with self.lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO qa_cache(key,answer,confidence,sources,meta,created_at) "
                "VALUES(?,?,?,?,?,?)",
                (_digest(key), answer, confidence, json.dumps(sources, ensure_ascii=False),
                 json.dumps(meta or {}, ensure_ascii=False), int(time.time())))
            self._commit()

    def get_cached(self, key, ttl_days=30):
        with self.lock:
            r = self.conn.execute("SELECT * FROM qa_cache WHERE key=?", (_digest(key),)).fetchone()
        if not r or time.time() - r["created_at"] > ttl_days * 86400:
            return None
        d = {**dict(r), "key": key}
        d["sources"] = json.loads(d["sources"] or "[]")
        d["meta"] = json.loads(d["meta"] or "{}")
        return d

    # ------------------------------------------------------------ آمار
    def log(self, algorithm: int, ms: int, status: str):
        """فقط آمارِ اجرا؛ بدون متنِ کاربر."""
        with self.lock:
            self.conn.execute("INSERT INTO metrics(ts,algorithm,ms,status) VALUES(?,?,?,?)",
                              (int(time.time()), algorithm, ms, status))
            self._commit()

    def stats(self, max_age: float = 5.0):
        """شمارنده‌ها؛ چون با هر پاسخ صدا زده می‌شود، کمی نگه داشته می‌شوند."""
        now = time.time()
        if self._stats[0] and now - self._stats[0] < max_age:
            return dict(self._stats[1])
        with self.lock:
            data = {t: self.conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                    for t in ("documents", "chunks", "facts", "qa_cache")}
        self._stats = (now, data)
        return dict(data)
