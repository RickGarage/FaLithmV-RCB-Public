# -*- coding: utf-8 -*-
"""Algorithm(7): پژوهش در وب — جستجو، خواندن، رأی‌گیری بین منابع، تکرار تا جواب مطمئن"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import L
from falithmv.qa import question_key as _key, good_answer

# فعلِ اول‌شخص یا ضمیرِ «من/ما»: گزاره‌ای درباره‌ی خودِ گوینده که نباید به موتور جستجو برود
_SELF = re.compile(rf"(?<![{L}])(?:من|ما|منم|ماهم|خودم|خودمون)(?![{L}])|(?<![{L}])ن?می[{L}]+(?:م|یم)(?![{L}])|[{L}]{{2,}}(?:دم|تم|شتم|رم|مون)(?![{L}])|(?<![{L}])(?:زدم|شدم)(?![{L}])")


_YOU = re.compile(rf"(?<![{L}])(?:تو|بهت|ازت|خودت|باهات|هستی|بودی|ن?می[{L}]+ی)(?![{L}])")


def small_talk(ctx) -> bool:
    """Not a question of knowledge: the intent model reads a statement, or a sentence to «you» about nothing it knows."""
    ev = ctx.evidence
    return ev.best == "statement" and ev.p >= 0.6 or ev.of("knowledge") < 0.2 and bool(_YOU.search(ctx.plain))


class WebResearch(BaseAlgorithm):
    number = 7
    name = "web_research"
    intent = "knowledge"
    slow = True
    description = "پاسخ به پرسش‌های دانشی با جستجو و خواندن وب"
    priority = 1
    claim_max = 0.65              # پایین‌تر از حافظه: چیزی که می‌دانیم دوباره جستجو نمی‌شود

    def match(self, ctx):
        q = ctx.q
        if not q.keywords or ctx.extra.get("unresolved") or ctx.kind in ("social", "thanks", "bye", "filler"):
            return 0.0
        if not q.pattern and small_talk(ctx):
            return 0.0                                   # «هیچی، فقط می‌خواستم ببینم هستی»: talk between us, nothing a search engine knows
        return 0.5 if q.pattern or (q.is_question and ctx.kind != "statement") else 0.12      # «چه روز قشنگی» only looks like a question

    def accepts(self, ctx):
        """«رود نیل» یا «قانون جاذبه نیوتن» پرسش است، حتی بی علامتِ سؤال؛ حرفِ کسی درباره‌ی خودش نه."""
        if ctx.kind == "statement" and re.match(r"(?:نه|نخیر|آره|اره|بله)[\s،,]", ctx.plain):
            return False                                 # «نه، سیاه بود» answers somebody, it asks nothing
        return self.match(ctx) > 0 and len(ctx.plain.split()) <= 9 and ctx.evidence.p >= 0.6 and not _SELF.search(ctx.plain)

    def run(self, ctx):
        q = ctx.q
        ans = self.researcher.run(ctx, q)
        ctx.step("پایان پژوهش")
        if ans and ans.confidence >= self.cfg.confidence_threshold:
            if ans.kind == "pattern" and not good_answer(ans.value):
                ctx.step(f"پاسخ الگویی «{ans.value}» معتبر نیست؛ ذخیره نشد")
                ans = None
        if ans and ans.confidence >= self.cfg.confidence_threshold:
            ctx.sources = ans.sources
            self.db.put_cached(_key(q), ans.text, ans.confidence, ans.sources,
                               {"kind": ans.kind, "value": ans.value, "support": ans.support, "rival": ans.rival})
            if ans.kind == "pattern":
                self.db.add_fact(ans.relation, ans.subject, ans.value, ans.text, ans.confidence,
                                 ans.sources[0]["url"] if ans.sources else "")
            data = {"kind": ans.kind, "value": ans.value, "support": ans.support, "rival": ans.rival}
            return Result(self.researcher.phrase(ctx, ans.text, data), ans.confidence, sources=ans.sources, data=data)
        return Result(ctx.say("no_answer", s=(q.subject or q.formal)[:60], default="نتوانستم پاسخ مطمئنی پیدا کنم و ترجیح می‌دهم حدس نزنم. "
                      "می‌توانید سؤال را کمی دقیق‌تر یا کامل‌تر بپرسید."),
                      confidence=ans.confidence if ans else 0.0, status="no_answer",
                      data={"best_candidate": ans.text if ans else None,
                            "web_errors": list(getattr(self.web, "errors", []))[-5:]})
