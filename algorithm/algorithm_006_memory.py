# -*- coding: utf-8 -*-
"""Algorithm(6): حافظه — کش پاسخ، حقایق ذخیره‌شده و دانسته‌های SQLite (بدون اینترنت)"""
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import stem, is_listy
from falithmv.qa import question_key, good_answer, is_volatile


class Memory(BaseAlgorithm):
    number = 6
    name = "memory"
    intent = "knowledge"
    description = "پاسخ از دانسته‌های قبلی (کش، حقایق، تکه‌های ذخیره‌شده)"
    priority = 5
    ceiling = 0.85                # یک جستجو در پایگاه‌داده است؛ فقط وقتی قانونِ مطمئنی نبوده

    @staticmethod
    def _valid(q, value, text) -> bool:
        """پاسخِ ذخیره‌شده را دوباره می‌سنجد؛ داده‌ی کهنه/خراب نباید برگردد."""
        if value and not good_answer(value):
            return False
        if value and q.keywords and stem(value.split()[0]) in {stem(k) for k in q.keywords}:
            return False
        if text and is_listy(text):
            return False
        return True

    def _lookup(self, ctx):
        q = ctx.q
        max_age = self.cfg.volatile_ttl_hours * 3600 if is_volatile(q) else self.cfg.cache_ttl_days * 86400
        hit = self.db.get_cached(question_key(q), max_age / 86400)
        if hit and hit["confidence"] >= self.cfg.confidence_threshold:
            val = (hit.get("meta") or {}).get("value") or ""
            if self._valid(q, val, hit["answer"]):
                return Result(hit["answer"], hit["confidence"], sources=hit["sources"],
                              data={**(hit.get("meta") or {}), "from": "cache"})
            self.db.del_cached(hit["key"])       # پاسخ خراب را پاک کن تا دوباره ساخته شود
        if q.pattern and q.subject:
            f = self.db.get_fact(q.pattern.name, q.subject, self.cfg.confidence_threshold, max_age)
            if f and self._valid(q, f["value"], f["text"]):
                return Result(f["text"], f["confidence"],
                              sources=[{"title": "", "url": f["source_url"], "domain": ""}] if f["source_url"] else [],
                              data={"from": "facts", "kind": "pattern", "value": f["value"], "support": 1})
            if f:
                self.db.del_fact(q.pattern.name, q.subject, f["value"])
        if is_volatile(q):                       # تکه‌ها تاریخِ مصرف ندارند؛ برای خبرِ روز کافی نیستند
            return None
        ev = self.researcher.memory_evidence(q)
        ans = self.researcher.evaluate(q, ev) if ev else None
        if ans and ans.confidence >= self.cfg.confidence_threshold + 0.1:   # از حافظه سخت‌گیرتریم
            # جمله‌ی آزاد فقط وقتی قابل اعتماد است که دست‌کم دو منبع مستقل هم‌عقیده باشند
            if ans.kind == "pattern" or ans.support >= 2:
                return Result(ans.text, ans.confidence, sources=ans.sources, 
                              data={"from": "chunks", "kind": ans.kind, "value": ans.value, "support": ans.support, "rival": ans.rival})
        return None

    def match(self, ctx):
        q = ctx.q
        if ctx.extra.get("unresolved") or not q.is_question or not q.keywords:
            return 0.0
        res = self._lookup(ctx)
        ctx.extra["memory"] = res
        return 0.7 if res else 0.0

    def run(self, ctx):
        res = ctx.extra.get("memory") or self._lookup(ctx)
        if res:
            ctx.step(f"جواب از حافظه ({res.data.get('from')})")
            res.response = self.researcher.phrase(ctx, res.response, res.data)
        return res
