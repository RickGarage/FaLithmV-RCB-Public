# -*- coding: utf-8 -*-
"""Row-level access control inside SQLite, independent of the code above it.

Algorithms never see ``Store``. They read through a second, read-only connection on which every table name
resolves to a temporary view that only contains the rows of the current chat and sender. An authorizer rejects
any statement that touches a real table without going through its view. SQLite reports the *name* of the enclosing
view or subquery, and a query may name its own subquery «messages» too; the views that really read the tables
therefore have a random name that exists only inside this process. A forgotten or wrong ``WHERE`` clause
therefore returns nothing instead of somebody else's data.

This protects against bugs and against text that talks an algorithm into something. It is not a sandbox for
hostile plugins: code in ``algorithm/`` runs in the same Python process and must be trusted.
"""
import secrets
import sqlite3
import threading
from contextlib import contextmanager

_IS_GROUP = "current_chat() GLOB 'g*'"
_OWN_GROUP = f"{_IS_GROUP} AND group_id=current_chat()"
VIEWS = {
    "messages": "SELECT * FROM main.messages WHERE chat_id=current_chat()",
    "focus": "SELECT * FROM main.focus WHERE chat_id=current_chat() AND sender_id=current_sender()",
    # in a group: what this member said here. In private: everything this person told the bot about themselves
    "memories": "SELECT * FROM main.memories WHERE owner_id=current_sender() AND ("
                f"(scope='member' AND {_OWN_GROUP}) OR (NOT {_IS_GROUP} AND scope IN ('private','member')))",
    # what others may know about a member in this group: said here, or private and released by that person
    "shared_facts": "SELECT owner_id, kind, fact_type, norm, value, source, confidence, updated_at, expires_at FROM main.memories "
                    f"WHERE {_IS_GROUP} AND sensitivity_level='normal' AND kind NOT IN ('note','style','humor') AND ("
                    "(scope='member' AND group_id=current_chat()) OR (scope='private' AND consent_level='shared' AND owner_id IN "
                    "(SELECT sender_id FROM main.members WHERE group_id=current_chat())))",
    "projects": "SELECT * FROM main.projects WHERE owner_sender_id=current_sender() AND ("
                f"(scope_type='member' AND {_IS_GROUP} AND scope_id=current_chat()) OR NOT {_IS_GROUP})",
    "shared_projects": f"SELECT * FROM main.projects WHERE {_IS_GROUP} AND scope_type='member' AND scope_id=current_chat()",
    "behavior_days": f"SELECT * FROM main.behavior_days WHERE {_OWN_GROUP}",
    "behavior_evidence": f"SELECT * FROM main.behavior_evidence WHERE {_OWN_GROUP}",
    "styles": "SELECT * FROM main.styles WHERE chat_id=current_chat() AND sender_id=current_sender()",
    "groups": f"SELECT * FROM main.groups WHERE {_IS_GROUP} AND chat_id=current_chat()",
    "members": f"SELECT * FROM main.members WHERE {_OWN_GROUP}",
    "topics": f"SELECT * FROM main.topics WHERE {_OWN_GROUP}",
    "edges": f"SELECT * FROM main.edges WHERE {_OWN_GROUP}",
    "group_stats": f"SELECT * FROM main.group_stats WHERE {_OWN_GROUP}",
    # the private chat_id never reaches an algorithm; the profile name reaches a group only after consent
    "users": "SELECT sender_id, private_chat_id IS NOT NULL AS opened_private, hinted_at, name_in_groups, followup_at, no_profile, "
             f"CASE WHEN NOT {_IS_GROUP} OR name_in_groups=1 THEN first_name END AS first_name "
             "FROM main.users WHERE sender_id=current_sender()",
}
_ALLOWED = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_FUNCTION, getattr(sqlite3, "SQLITE_RECURSIVE", 33)}
_FORBIDDEN_FUNCTIONS = {"load_extension", "writefile", "readfile", "edit"}


# views whose name is not the table they read
_READS = {"shared_facts": ("memories", "members"), "shared_projects": ("projects",)}


def _authorizer(guard):
    extra = {(table, guard + view) for view, tables in _READS.items() for table in tables}

    def check(action, arg1, arg2, database, source):
        if action == sqlite3.SQLITE_READ:
            # ``source`` is the innermost view or subquery through which the column is reached
            ok = arg1 in VIEWS and (database == "temp" or source == guard + arg1) or (arg1, source) in extra or arg1 in {guard + v for v in VIEWS}
            return sqlite3.SQLITE_OK if ok else sqlite3.SQLITE_DENY
        return _other(action, arg2)
    return check


def _other(action, arg2):
    if action == sqlite3.SQLITE_FUNCTION and arg2 in _FORBIDDEN_FUNCTIONS:
        return sqlite3.SQLITE_DENY
    return sqlite3.SQLITE_OK if action in _ALLOWED else sqlite3.SQLITE_DENY


class GuardedReader:
    """The read-only connection shared by all scopes; exactly one scope is active at a time."""

    def __init__(self, path, decay):
        self._lock, self._who = threading.Lock(), None
        self._conn = sqlite3.connect(path, check_same_thread=False, isolation_level=None, timeout=10)
        self._conn.row_factory = sqlite3.Row
        self._conn.create_function("current_chat", 0, lambda: self._who.chat_id if self._who else None)
        self._conn.create_function("current_sender", 0, lambda: self._who.sender_id if self._who else None)
        self._conn.create_function("decay", 2, decay, deterministic=True)
        guard = f"guard_{secrets.token_hex(16)}_"
        for name, body in VIEWS.items():
            self._conn.execute(f"CREATE TEMP VIEW {guard}{name} AS {body}")
            self._conn.execute(f"CREATE TEMP VIEW {name} AS SELECT * FROM temp.{guard}{name}")
        self._conn.execute("PRAGMA cache_size=-2000")
        self._conn.execute("PRAGMA query_only=ON")
        self._conn.set_authorizer(_authorizer(guard))

    @contextmanager
    def _as(self, who):
        with self._lock:
            self._who = who
            try:
                yield self._conn
            finally:
                self._who = None

    def fetch(self, who, sql, args):
        if sql.lstrip()[:7].upper() != "SELECT ":           # EXPLAIN would print the internal names
            raise PermissionError("only SELECT is allowed here")
        with self._as(who) as c:
            return c.execute(sql, args).fetchall()

    def close(self):
        with self._lock:
            self._conn.close()
