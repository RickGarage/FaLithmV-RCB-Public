# -*- coding: utf-8 -*-
"""Project tracking: what somebody works on, how far it is and when a question about it is welcome.

Built only from what the owner says about their own work. A project belongs to the place where it was mentioned:
``private`` (only the owner, only in private; there they also see what they said in groups) or ``member`` (one group).

    active -> paused | completed | abandoned -> active again
    unknown: an active project nobody mentioned for STALE_DAYS; nothing is concluded from the silence
"""
import json
import re
from dataclasses import dataclass, replace

from falithmv.fa_text import L, normalize, plain, stem, terms

from .facts import PersonalFactMemory

STALE_DAYS = 45
DAY = 86400
TECH = {plain(w): w for w in ("پایتون جاوا جاوااسکریپت تایپ‌اسکریپت سی‌شارپ سی‌پلاس‌پلاس گولنگ راست کاتلین سوئیفت فلاتر جنگو لاراول ری‌اکت ویو نود یونیتی آنریل گودو روبلاکس "
                              "وردپرس داکر لینوکس اسکیولایت پستگرس مونگو ردیس آردوینو فتوشاپ ایلوستریتور فیگما بلندر اکسل "
                              "python java javascript typescript c# c++ go rust kotlin swift php flutter django flask fastapi laravel react vue nextjs nodejs node "
                              "unity unreal godot docker linux sqlite postgres mongodb redis arduino figma blender tailwind").split()}
_THE = r"(?:(?:این |اون |همین )?پروژه ?(?:هه|م|ام|مون|ه|هام|ی من| من)?)"
_V = rf"[{L}\w .\-+#]"
_WORK = r"(?:رو|روی)"
_START = [re.compile(p) for p in (
    rf"^(?:من |ما )?(?:الان |فعلا )?(?:دارم |داریم )?{_WORK} (?P<v>{_V}{{3,60}}?) کار میکن(?:م|یم)$",
    rf"^(?:من |ما )?(?:الان |فعلا )?(?:دارم|داریم) (?:یه |یک )(?P<v>{_V}{{3,60}}?) (?:رو )?(?:با (?P<t>{_V}{{2,20}}?) )?(?:میساز|مینویس|درست میکن|طراحی میکن|توسعه مید|راه میندازم?)(?:م|یم)?$",
    rf"^(?:من |ما )?(?:دارم|داریم) (?:با (?P<t>{_V}{{2,20}}?) )(?:یه |یک )?(?P<v>{_V}{{3,60}}?) (?:رو )?(?:میساز|مینویس|درست میکن|طراحی میکن|توسعه مید)(?:م|یم)$",
    rf"^(?:من |ما )?(?:دارم|داریم) پروژه (?:ی )?(?P<v>{_V}{{3,40}}?) (?:رو )?(?:تموم میکن|پیش میبر|انجام مید|مینویس|میساز|شروع میکن)(?:م|یم)$",
    rf"^(?:من |ما )?(?:یه |یک )?پروژه (?:ی )?(?P<v>{_V}{{3,40}}?) (?:رو )?(?:شروع کرد(?:م|یم)|دارم|داریم)$",
    rf"^(?:من |ما )?(?:یه |یک )(?P<v>{_V}{{3,40}}?) (?:رو )?(?:شروع کرد(?:م|یم))$",
    r"^(?:من )?(?:پروژه ?م|پروژه من|پروژهام|پروژه ام) (?:(?:درباره|راجع به|در مورد)(?: ?ی)? |یه |یک )(?P<v>" + _V + r"{3,60}?)$")]
_DONE = r"(?:(?:کامل |بالاخره |دیروز |امروز |دیشب |امشب |تازه )*(?:تموم شد(?:ش)?|تموم شده|تمومه|تموم کردم(?:ش)?|تمومش کردم|تکمیل شد|کامل شد|تحویل دادم(?:ش)?|تحویلش دادم|منتشر شد|منتشرش کردم|منتشر کردم|به پایان رسید|به پایان رسوندم))"
_STATUS = [(s, re.compile(p)) for s, p in (
    ("active", r"(?:دوباره|از سر|بازم) (?:شروع(?:ش)? کردم|سرش (?:نشستم|برگشتم)|گرفتم|راه انداختم)|برگشتم سر(?:ش| پروژه)"),
    ("completed", _DONE + r"(?: دیگه| بالاخره| خداروشکر| خدا رو شکر)*$"),
    ("paused", r"فعلا (?:رو )?(?:گذاشتم(?:ش)? کنار|کنار گذاشتم(?:ش)?|ول(?:ش)? کردم|بیخیال(?:ش)? شدم)"),
    ("abandoned", r"(?:ول(?:ش)? کردم|بیخیال(?:ش| " + _THE + r")? شدم|کنسل (?:شد|کردم|ش کردم)|کنسلش کردم|رها(?:ش)? کردم|گذاشتم(?:ش)? کنار|کنار گذاشتم(?:ش)?|لغو شد)$"),
    ("paused", r"(?:متوقف(?:ه|(?:ش)? (?:شد|شده|کردم))|استپ(?:ه| شد| کردم)|فعلا (?:رو )?(?:تعطیل|نگه داشتم|نگهش داشتم|بهش نمیرسم|وقت ندارم)|وقت نمیکنم سرش)"))]
_BLOCK = re.compile(r"(?:گیر کرد(?:م|ه|یم)|به مشکل(?: \S+){0,2} خورد(?:م|ه|یم)|باگ داره|ارور میده|مشکل داره|پیش نمیره|موندم توش|درست نمیشه)")
_WHERE = re.compile(rf"(?:سر|تو|توی|روی|رو) (?P<v>(?!پروژه)[{L}\w ]{{2,30}}?) (?:گیر کرد|به مشکل خورد|موند)|به مشکل (?P<v2>[{L}\w]+(?: [{L}\w]+)?) خورد")
_UNBLOCK = re.compile(r"(?:مشکل|باگ|ارور|گیر)(?:ش|شو| پروژه ?م)?[^؟]{0,15}(?:حل شد|درست شد|رفع شد|حل کردم|درست کردم|رفع کردم)")
_PROGRESS = re.compile(r"(?P<v>(?:\d{1,3} ?(?:درصد|%)|نصف|بیشتر|نصفه|آخرا|تقریبا همه)(?:ش|شو| کار| پروژه ?م)?[^؟،.]{0,20}?(?:تموم|آماده|انجام|جلو|پیش|رسید|هست)[^؟،.]{0,12})|(?P<v2>خوب (?:داره )?پیش (?:میره|رفت|رفته))")
_WHEN = r"(?:فردا|پس ?فردا|(?:آخر|تا آخر|اول) (?:هفته|ماه)|(?:هفته|ماه) (?:بعد|دیگه|آینده)|شنبه|یکشنبه|دوشنبه|سهشنبه|چهارشنبه|پنجشنبه|جمعه|\d{1,2} روز دیگه)"
_DUE = re.compile(rf"(?:قراره |باید |میخوام )?(?:تا )?(?P<w>{_WHEN})[^؟]{{0,25}}?(?:تموم(?:ش)? (?:میکنم|کنم|میشه|بشه|شه)|تحویل(?:ش)? (?:میدم|بدم)|منتشر(?:ش)? (?:میکنم|کنم)|آماده (?:میشه|میکنم|بشه))|مهلت(?:ش| پروژه ?م)? (?:تا )?(?P<w2>{_WHEN})")
_NAME = re.compile(rf"^اسم پروژه ?(?:م|ام|مون) (?:رو )?(?P<v>[{L}\w\-]{{2,25}}?)(?:ه| هست| گذاشتم)?$")
_GOAL = re.compile(rf"^هدف(?: ?ِ)? ?(?:پروژه ?(?:م|ام)|ش) (?:اینه (?:که )?)?(?P<v>{_V}{{3,80}})$")
_WITH = re.compile(rf"(?<![{L}\w])(?:با|از) (?P<v>[{L}\w+#\- ]{{2,24}}?) (?:مینویسم|میسازم|نوشتم|ساختم|استفاده میکنم|زدم|میزنم)(?:ش|شون)?")
_MENTION = re.compile(rf"(?<![{L}]){_THE}(?![{L}])")
_ABOUT_IT = re.compile(rf"(?:م|گ|ل|د|ار|ت|تو|سر|به|از)ش(?:و)?(?![{L}])")
_TYPES = (("bot", "ربات|بات|bot"), ("website", "سایت|وبسایت|فروشگاه|site"), ("game", "بازی|گیم|سرور ماینکرفت|game"), ("app", "اپ|اپلیکیشن|برنامه|app"),
          ("study", "پایان ?نامه|تز|مقاله|تحقیق|درس|دانشگاه"), ("art", "نقاشی|طراحی|لوگو|آهنگ|موزیک|فیلم|ویدیو|کتاب|رمان|داستان"), ("hardware", "ربات فیزیکی|مدار|آردوینو"))
_NOT_WORK = re.compile(r"^(?:این|اون|خودم|بدنم|اخلاقم|تو|من|چیزی|یه چیزی|یه چی|مخ|اعصاب)$")
STATUS_FA = {"active": "در جریانه", "paused": "فعلاً متوقفه", "completed": "تموم شده", "abandoned": "کنار گذاشتیش", "unknown": "خبر تازه‌ای ازش ندارم"}
_WEEK = "شنبه یکشنبه دوشنبه سهشنبه چهارشنبه پنجشنبه جمعه".split()


@dataclass(frozen=True)
class Project:
    project_id: int
    owner_sender_id: str
    project_name: str
    project_type: str
    project_description: str
    goal: str
    current_status: str
    technologies: str
    last_progress: str
    known_blockers: str
    next_expected_milestone: str
    due_at: float
    confidence: float
    scope_type: str
    last_mentioned_at: float
    last_update_at: float
    followup_at: float

    @property
    def title(self) -> str:
        return self.project_name or self.project_description

    @property
    def open(self) -> bool:
        return self.current_status in ("active", "paused", "unknown")


@dataclass(frozen=True)
class Update:
    """What one message says about a project; ``new`` names a project, everything else changes one."""
    new: str = ""
    status: str = ""
    technologies: tuple = ()
    blocker: str = ""
    unblocked: bool = False
    progress: str = ""
    milestone: str = ""
    name: str = ""
    goal: str = ""
    explicit: bool = False            # the word «پروژه» or a new project is in the message
    words: frozenset = frozenset()    # content words, to find the project that is meant

    @property
    def changes(self) -> bool:
        return bool(self.status or self.technologies or self.blocker or self.unblocked or self.progress or self.milestone or self.name or self.goal)


def technologies(text) -> tuple:
    words = re.findall(rf"[{L}]+|[a-z][a-z+#]*", plain(text))
    return tuple(dict.fromkeys(TECH[w[:-1] if w not in TECH and w[:-1] in TECH else w] for w in words if w in TECH or w.endswith("ه") and w[:-1] in TECH))


def _stems(text):
    return frozenset(stem(plain(w)) for w in terms(text))


def _written(text, value):
    """The words as they were typed, with their half-spaces."""
    m = re.search("\u200c?".join(re.escape(c) for c in value), normalize(text).lower())
    return (m.group() if m else value).strip()


def _body(text):
    return re.sub(r"^(?:(?:سلام|راستی|خب|بچه ?ها|آره|اره|بله|هنوز|نه)[\s،,.!]+)+(?=\S)", "", plain(text).strip(" .،,!"))


def read(text: str) -> Update:
    """What a statement says about its author's project. An empty Update for questions and everything unrelated."""
    p = _body(text)
    if not p or "؟" in p or len(p) > 400:
        return Update()
    clauses = [c.strip() for c in re.split(r"[\n.!؛،,]+| (?:ولی|اما) ", p) if c.strip()]
    new, tech = "", ()
    for c in clauses:
        m = next((m for m in (rx.match(c) for rx in _START) if m), None)
        if m and not new and not _NOT_WORK.match(m.group("v").strip()) and not re.search(r"(?:^| )(?:چی|چه|کی)(?: |$)", m.group("v")):
            v = re.sub(r"^(?:یه|یک|پروژه)(?: ی)? ", "", m.group("v").strip())
            if re.match(r"^(?:من )?پروژه ?(?:م|من|هام|ام) ", c) and len(v) > 4 and v.endswith("ه"):       # «درباره‌ی هوش مصنوعیه»
                v = v[:-1]
            tech = technologies(m.groupdict().get("t") or "")
            inner = re.match(r"^(?P<v>.+?) (?:با|به زبان) (?P<t>\S+)$", v)
            if inner and technologies(inner.group("t")):
                v, tech = inner.group("v"), technologies(inner.group("t"))
            new = _written(text, v)
    mention = bool(_MENTION.search(p))
    first = lambda rx: next((m for m in (rx.search(c) for c in clauses) if m), None)                  # noqa: E731
    status = next((s for s, rx in _STATUS if any(rx.search(c) for c in clauses)), "")
    if status == "completed" and re.search(r"(?:هنوز|نشده|نکردم|نصف|درصد|%)", p):
        status = ""
    progress, due, name, goal, using = first(_PROGRESS), first(_DUE), first(_NAME), first(_GOAL), first(_WITH)
    where = first(_WHERE)
    blocker = _written(text, where.group("v") or where.group("v2")) if where else "یه مشکل" if first(_BLOCK) else ""
    if first(_UNBLOCK):
        blocker = ""
    if using:
        tech += technologies(using.group("v"))
    elif mention or new or len(p.split()) <= 3:
        tech += technologies(p)
    return Update(new, status, tuple(dict.fromkeys(tech)), blocker, bool(first(_UNBLOCK)),
                  _written(text, next(g for g in progress.groups() if g)) if progress else "", (due.group("w") or due.group("w2")) if due else "",
                  _written(text, name.group("v")) if name else "", _written(text, goal.group("v")) if goal else "", mention or bool(new), _stems(p))


def due_time(words: str, now: float) -> float:
    """Roughly when «جمعه» or «هفته بعد» is over; only used to ask at a sensible moment."""
    days = {"فردا": 1, "پسفردا": 2, "پس فردا": 2}.get(words)
    m = re.match(r"(\d+) روز", words)
    if m:
        days = int(m.group(1))
    if days is None and words in _WEEK:
        days = (_WEEK.index(words) - (int((now + 12600) // DAY) + 5) % 7) % 7 or 7        # 1970-01-01 was a Thursday
    if days is None:
        days = 30 if "ماه" in words else 7
    return now + days * DAY


def _save(store, who, now, message_id, days, project_id, up: Update) -> int:
    scope = ("member", who.chat_id) if who.is_group else ("private", who.sender_id)
    with store.tx() as c:
        if up.new and not project_id:
            kind = next((k for k, rx in _TYPES if re.search(rf"(?<![{L}\w])(?:{rx})", plain(up.new))), "project")
            project_id = c.execute("INSERT INTO projects(owner_sender_id,scope_type,scope_id,project_type,project_description,confidence,source_message_id,created_at,"
                                   "last_mentioned_at,last_update_at,expires_at) VALUES(?,?,?,?,?,0.85,?,?,?,?,?)",
                                   (who.sender_id, *scope, kind, up.new, message_id, now, now, now, now + days * DAY)).lastrowid
        row = c.execute("SELECT * FROM projects WHERE project_id=? AND owner_sender_id=?", (project_id, who.sender_id)).fetchone()
        if not row:
            return 0
        done = up.status == "completed"
        change = {"last_mentioned_at": now, "expires_at": now + days * DAY, "confidence": min(0.98, row["confidence"] + 0.03)}
        if up.changes or up.new:
            change["last_update_at"] = now
        if up.status or row["current_status"] == "unknown":
            change["current_status"] = up.status or "active"
        if up.technologies:
            change["technologies"] = "، ".join(dict.fromkeys(filter(None, row["technologies"].split("، ") + list(up.technologies))))
        if up.blocker or up.unblocked or done:
            change["known_blockers"] = up.blocker
        if up.milestone or done:
            change["next_expected_milestone"] = "" if done else up.milestone
            change["due_at"] = None if done else due_time(up.milestone, now)
        for column, value in (("last_progress", up.progress), ("project_name", up.name), ("goal", up.goal)):
            if value:
                change[column] = value
        c.execute(f"UPDATE projects SET {','.join(k + '=?' for k in change)} WHERE project_id=?", (*change.values(), project_id))
        return project_id


def _asked(store, who, now, project_id):
    with store.tx() as c:
        c.execute("UPDATE projects SET followup_at=? WHERE project_id=? AND owner_sender_id=?", (now, project_id, who.sender_id))
    store.set_user(who.sender_id, followup_at=now)


def _delete(store, who, ids) -> int:
    with store.tx() as c:
        return sum(c.execute("DELETE FROM projects WHERE project_id=? AND owner_sender_id=?", (i, who.sender_id)).rowcount for i in ids)


class UserProjectTracker:
    """Bound to one chat and one sender, like PersonalFactMemory."""

    PER_USER, PER_PROJECT = DAY, 7 * DAY          # at most one follow-up per person and day, one per project and week

    def __init__(self, store, who, days, now, message_id="", followups=True):
        self._db, self._who, self._now, self._followups = store.scoped(who), who, now, followups
        self._save = lambda project_id, up: _save(store, who, now, message_id, days, project_id, up)
        self._asked = lambda project_id: _asked(store, who, now, project_id)
        self._delete = lambda ids: _delete(store, who, ids)

    def _load(self, table, owner, limit, project_id=None):
        rows = self._db.q(f"SELECT {','.join(Project.__dataclass_fields__)} FROM {table} WHERE owner_sender_id=? AND expires_at>?"
                          + (" AND project_id=?" if project_id else "") + " ORDER BY last_mentioned_at DESC, project_id DESC LIMIT ?",
                          (owner, self._now, *([project_id] if project_id else []), limit))
        old = self._now - STALE_DAYS * DAY
        return [replace(p, current_status="unknown") if p.current_status == "active" and (p.last_mentioned_at or 0) < old else p for p in (Project(*r) for r in rows)]

    def all(self, limit=20):
        return self._load("projects", self._who.sender_id, limit)

    def get(self, project_id):
        return next(iter(self._load("projects", self._who.sender_id, 1, project_id)), None)

    def of_member(self, member, limit=5):
        """Projects another member talked about in THIS group."""
        return self._load("shared_projects", member, limit) if self._who.is_group else []

    def find(self, words, open_only=False):
        """The project that shares most words with a text, or None."""
        best = max(((len(words & _stems(f"{p.project_name} {p.project_description}")), p.last_mentioned_at, p) for p in self.all() if p.open or not open_only),
                   key=lambda x: x[:2], default=(0, 0, None))
        return best[2] if best[0] else None

    def apply(self, up: Update, focus_id=0, about_it=False):
        """Stores an update. Returns (project, 'new' | 'changed' | 'known') or None when no project is meant.

        ``focus_id``: the project the conversation is about; ``about_it``: the message refers to it («با پایتون می‌نویسمش»)."""
        for value in (up.new, up.name, up.goal, up.blocker, up.progress):
            if value and not PersonalFactMemory.storable(value):
                return None
        mine = self.all()
        target = self.find(_stems(up.new) if up.new else up.words)
        if up.new:
            exact = target and _stems(up.new) <= _stems(f"{target.project_name} {target.project_description}")
            if exact and target.open:
                saved = self._save(target.project_id, replace(up, new=""))
                return (self.get(saved), "changed" if up.changes else "known") if saved else None
            saved = self._save(0, up)
            return (self.get(saved), "new") if saved else None
        if not up.changes:
            return None
        if not target:
            focus = next((p for p in mine if p.project_id == focus_id), None)
            open_ones = [p for p in mine if p.open]
            target = focus if focus and (about_it or up.explicit) else open_ones[0] if up.explicit and open_ones else None
            if not target and up.explicit and up.status:                    # a project we never heard of: «پروژه‌م تموم شد»
                return None
        if not target:
            return None
        saved = self._save(target.project_id, up)
        return (self.get(saved), "changed") if saved else None

    def forget(self, words=None) -> int:
        chosen = [self.find(words)] if words else self.all()
        return self._delete([p.project_id for p in chosen if p])

    def follow_up(self):
        """The project a friendly question may be asked about right now; marks it as asked. None most of the time.

        Only projects of this very place: a private one never comes up in a group, one from a group not in private."""
        last = self._db.user(self._who.sender_id).get("followup_at") or 0
        if not self._followups or self._now - last < self.PER_USER:
            return None
        here = "member" if self._who.is_group else "private"
        for p in self.all():
            quiet = self._now - (p.last_mentioned_at or 0)
            due = p.due_at and p.due_at < self._now
            if p.scope_type == here and p.current_status in ("active", "unknown") and quiet >= (DAY if due else 2 * DAY) and self._now - (p.followup_at or 0) >= self.PER_PROJECT:
                self._asked(p.project_id)
                return p
        return None


def dumps(p: Project) -> str:
    """The focus value that lets a later message refer to this project."""
    return json.dumps({"project": p.project_id})


def focus_id(focus) -> int:
    if focus.kind != "project":
        return 0
    try:
        return int(json.loads(focus.value)["project"])
    except (ValueError, KeyError, TypeError):
        return 0


def refers_to_it(text) -> bool:
    """A continuation without a noun: «پایتون.», «با پایتون می‌نویسمش», «تموم شد»."""
    p = _body(text)
    words = p.split()
    return "؟" not in p and bool(_ABOUT_IT.search(p) or _WHERE.match(p) or any(rx.match(p) for _, rx in _STATUS)
                                 or len(words) <= 3 and len(technologies(p)) >= len([w for w in words if w not in ("با", "و", "از")]) > 0)
