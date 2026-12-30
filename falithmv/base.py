# -*- coding: utf-8 -*-
"""پایه‌ی همه‌ی الگوریتم‌ها: Context, Result, BaseAlgorithm."""
import time
from dataclasses import dataclass, field
from typing import Optional

from .fa_text import flat, plain
from .intent import Evidence, evidence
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
    """همه‌ی چیزهایی که یک الگوریتم برای یک بخش از ورودی لازم دارد.

    ``chat`` فقط وقتی پر است که پیام از یک گفتگوی واقعی (روبیکا) آمده باشد؛ یک نمای
    محدودشده به همان گفتگو و همان فرستنده است و راهی به حافظه‌ی گفتگوهای دیگر ندارد.
    """

    def __init__(self, core, raw, segment, norm, formal, greeting=None,
                 greeting_only=False, deadline=None, chat=None, kind="statement"):
        self.core = core
        self.cfg = core.cfg
        self.db = core.db
        self.web = core.web
        self.raw = raw                # ورودی خام کاربر (کل)
        self.segment = segment        # این بخش (نرمال‌شده)
        self.norm = norm
        self.formal = formal          # نسخه‌ی رسمی‌شده‌ی بخش
        self.flat = flat(formal)      # بدون نیم‌فاصله، برای regex ساده
        self.plain = plain(segment).strip(" ؟!.،,؛:")   # محاوره‌ای، بدون نیم‌فاصله
        self.kind = kind              # question | request | social | thanks | bye | statement
        self.greeting = greeting
        self.greeting_only = greeting_only
        self.deadline = deadline or (time.perf_counter() + core.cfg.time_budget)
        self.chat = chat
        self.primary: Optional[Result] = None   # برای الگوریتم‌های همراه: پاسخِ الگوریتمِ اصلی
        self.algo = None              # الگوریتمی که الان اجرا می‌شود
        self.trace = []
        self.queries = []
        self.sources = []
        self.results_seen = 0
        self.pages_read = 0
        self.saved = 0
        self.search_ms = 0.0
        self.extra = {}
        self._q: Optional[Question] = None
        self._evidence: Optional[Evidence] = None
        self._t0 = time.perf_counter()

    @property
    def q(self) -> Question:
        if self._q is None:
            self._q = analyze_question(self.formal)
        return self._q

    @property
    def evidence(self) -> Evidence:
        """شواهدِ آماریِ مدلِ نیت برای همین بخش (قانون‌ها جداگانه امتیاز می‌دهند)."""
        if self._evidence is None:
            self._evidence = evidence(self.segment)
        return self._evidence

    def facet(self, intent: str) -> str:
        """محتمل‌ترین زیرشاخه‌ی یک نیت؛ مثلاً «sad» برای emotion."""
        return self.evidence.facet(intent)

    @property
    def raw_is_segment(self) -> bool:
        """آیا کلِ پیام همین یک بخش است؟"""
        return plain(self.raw).strip(" ؟!.،,؛:") == self.plain

    def time_left(self) -> float:
        return self.deadline - time.perf_counter()

    def step(self, msg: str):
        self.trace.append({"t_ms": round((time.perf_counter() - self._t0) * 1000), "msg": msg})

    def say(self, key: str, default: str = "", **slots) -> str:
        """جمله را با لحنِ شخصیتِ گفتگو می‌سازد؛ بیرون از گفتگو همان متنِ رسمیِ ساده برمی‌گردد."""
        return self.chat.say(key, **slots) if self.chat else default


class BaseAlgorithm:
    """
    هر الگوریتم یک کلاس است که از این کلاس ارث می‌برد و داخل پوشه‌ی algorithm/ می‌نشیند.

        number    : شماره‌ی یکتا  (Algorithm(n))
        name      : نام کوتاه
        intent    : برچسبِ نیتی که پوشش می‌دهد (برای مسیریابی، گزارش و بنچمارک)
        priority  : اگر دو الگوریتم امتیاز برابر داشتند، بزرگ‌تر برنده است
        slow      : شبکه یا کارِ طولانی دارد؛ هسته چنین بخش‌هایی را موازی اجرا می‌کند
        companion : به‌جای رقابت، کنارِ الگوریتمِ برنده اجرا می‌شود (ctx.primary پاسخِ اوست)

        ceiling   : بیشترین امتیازی که match می‌تواند بدهد؛ وقتی قانونِ مطمئن‌تری جمله را شناخته، این الگوریتم سنجیده نمی‌شود
        claim_max : سقفِ امتیازی که مدلِ نیت، بدون هیچ قانونی، می‌تواند به الگوریتم بدهد

    چرخه‌ی عمر:
        match(ctx)            -> امتیاز 0..1 (شواهدِ قانون‌ها: چقدر مناسب این ورودی هستم؟)
        accepts(ctx)          -> اگر فقط مدلِ نیت این بخش را از آنِ من بداند، می‌توانم جوابش را بدهم؟
        run(ctx)              -> Result   (ورودی -> خروجی)
        on_data(ctx, item)    -> وقتی هسته داده‌ی تازه‌ای حین جستجو دید؛
                                  True=ذخیره کن، False=دور بریز، None=تصمیم پیش‌فرض هسته
        on_output(ctx, result)-> بعد از ساخته شدن خروجی (لاگ، یادگیری و ...)
    """
    number: int = 0
    name: str = "unnamed"
    description: str = ""
    intent: str = "other"
    priority: int = 0
    slow: bool = False
    companion: bool = False
    claim_max: float = 0.85
    ceiling: float = 1.0

    def __init__(self, core):
        self.core = core
        self.db = core.db
        self.cfg = core.cfg

    def match(self, ctx: Context) -> float:
        return 0.0

    def accepts(self, ctx: Context) -> bool:
        return False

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
        return {"number": self.number, "name": self.name, "intent": self.intent,
                "description": self.description, "priority": self.priority}
