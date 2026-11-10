# -*- coding: utf-8 -*-
"""پایه‌ی همه‌ی الگوریتم‌ها: Context, Result, BaseAlgorithm."""
import time
from dataclasses import dataclass, field
from typing import Optional

from .fa_text import flat
from .qa import analyze_question, Question


@dataclass
class Result:
    response: str
    confidence: float = 1.0
    status: str = "ok"                 # ok | no_answer | error
    sources: list = field(default_factory=list)   # [{"title","url","domain"}]
    data: dict = field(default_factory=dict)      # هر چیز اضافه برای خروجی JSON
    # data["optional"]=True        -> اگر بخش‌های دیگری جواب داشتند، این جواب حذف می‌شود
    # data["greeting_included"]=True -> خودش سلام را گفته، هسته دوباره سلام نمی‌گوید


class Context:
    """همه‌ی چیزهایی که یک الگوریتم برای یک بخش از ورودی لازم دارد."""

    def __init__(self, core, raw, segment, norm, formal, greeting=None,
                 greeting_only=False, deadline=None, on_step=None):
        self.core = core
        self.cfg = core.cfg
        self.db = core.db
        self.web = core.web
        self.raw = raw                # ورودی خام کاربر (کل)
        self.segment = segment        # این بخش (نرمال‌شده)
        self.norm = norm
        self.formal = formal          # نسخه‌ی رسمی‌شده‌ی بخش
        self.flat = flat(formal)      # بدون نیم‌فاصله، برای regex ساده
        self.greeting = greeting
        self.greeting_only = greeting_only
        self.deadline = deadline or (time.perf_counter() + core.cfg.time_budget)
        self.algo = None              # الگوریتمی که الان اجرا می‌شود
        self.trace = []
        self.queries = []
        self.sources = []
        self.results_seen = 0
        self.pages_read = 0
        self.saved = 0
        self.search_ms = 0.0
        self.extra = {}
        self.on_step = on_step           # رویدادِ زنده برای رابط وب (SSE)
        self._q: Optional[Question] = None
        self._t0 = time.perf_counter()

    @property
    def q(self) -> Question:
        if self._q is None:
            self._q = analyze_question(self.formal)
        return self._q

    def time_left(self) -> float:
        return self.deadline - time.perf_counter()

    def step(self, msg: str):
        ev = {"t_ms": round((time.perf_counter() - self._t0) * 1000), "msg": msg}
        self.trace.append(ev)
        self.notify({"type": "trace", **ev})

    def emit(self, event: str, **payload):
        """یک رویدادِ ساخت‌یافته برای بیننده‌ی زنده (نورون‌ها، کره، ...)."""
        self.notify({"type": event, "t_ms": round((time.perf_counter() - self._t0) * 1000), **payload})

    def notify(self, event: dict):
        if self.on_step is None:
            return
        try:
            self.on_step(event)
        except Exception:
            pass


class BaseAlgorithm:
    """
    هر الگوریتم یک کلاس است که از این کلاس ارث می‌برد و داخل پوشه‌ی algorithm/ می‌نشیند.

        number   : شماره‌ی یکتا  (Algorithm(n))
        name     : نام کوتاه
        priority : اگر دو الگوریتم امتیاز برابر داشتند، بزرگ‌تر برنده است

    چرخه‌ی عمر:
        match(ctx)            -> امتیاز 0..1 (چقدر مناسب این ورودی هستم؟)
        run(ctx)              -> Result   (ورودی -> خروجی)
        on_data(ctx, item)    -> وقتی هسته داده‌ی تازه‌ای حین جستجو دید؛
                                  True=ذخیره کن، False=دور بریز، None=تصمیم پیش‌فرض هسته
        on_output(ctx, result)-> بعد از ساخته شدن خروجی (لاگ، یادگیری و ...)
    """
    number: int = 0
    name: str = "unnamed"
    description: str = ""
    priority: int = 0

    def __init__(self, core):
        self.core = core
        self.db = core.db
        self.cfg = core.cfg

    def match(self, ctx: Context) -> float:
        return 0.0

    def run(self, ctx: Context) -> Optional[Result]:
        raise NotImplementedError

    def on_data(self, ctx: Context, item: dict):
        return None

    def on_output(self, ctx: Context, result: Result):
        pass

    # --- کمک‌ها ---
    @property
    def web(self):
        return self.core.web

    @property
    def researcher(self):
        return self.core.researcher

    def info(self):
        return {"number": self.number, "name": self.name,
                "description": self.description, "priority": self.priority}
