# -*- coding: utf-8 -*-
"""Algorithm(7): پژوهش در وب — جستجو، خواندن، رأی‌گیری بین منابع، تکرار تا جواب مطمئن"""
from falithmv.base import BaseAlgorithm, Result
from falithmv.need import web_need, without_request
from falithmv.qa import analyze_question, question_key as _key, good_answer

class WebResearch(BaseAlgorithm):
    number = 7
    name = "web_research"
    intent = "knowledge"
    ceiling = 0.9
    slow = True
    description = "پاسخ به پرسش‌های دانشی با جستجو و خواندن وب"
    priority = 1
    claim_max = 0.65              # پایین‌تر از حافظه: چیزی که می‌دانیم دوباره جستجو نمی‌شود

    def match(self, ctx):
        """The decision is made in falithmv/need.py: an explicit request, or a fact that can be looked up. Never uncertainty."""
        need = web_need(ctx)
        if need == "asked":
            return 0.9                                       # «سرچ کن ...» is an order, not a guess
        return 0.0 if not need else 0.5 if ctx.q.pattern or ctx.kind != "statement" else 0.45

    def accepts(self, ctx):
        return bool(web_need(ctx))

    def run(self, ctx):
        q = analyze_question(without_request(ctx.formal)) if web_need(ctx) == "asked" else ctx.q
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
