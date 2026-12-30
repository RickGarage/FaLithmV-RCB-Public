# -*- coding: utf-8 -*-
"""Algorithm(8): یادگیری مستقیم — «درباره‌ی X یاد بگیر / تحقیق کن»"""
import re
from falithmv.base import BaseAlgorithm, Result

_PAT = re.compile(r"^(?:(?:درباره(?: ی)?|در مورد)\s+(?P<a>.+?)\s+(?:یاد بگیر|تحقیق کن|مطالعه کن|بخوان)|"
                  r"(?:یاد بگیر|تحقیق کن|مطالعه کن|بخوان)\s+(?:درباره(?: ی)?|در مورد)?\s*(?P<b>.+))$")


class Learner(BaseAlgorithm):
    number = 8
    name = "learner"
    intent = "learn"
    ceiling = 0.92
    slow = True
    description = "مطالعه‌ی یک موضوع و ذخیره‌ی دانسته‌ها"
    priority = 18

    def _topic(self, ctx):
        m = _PAT.match(ctx.formal.strip(" ؟!."))
        return (m.group("a") or m.group("b")).strip() if m else None

    def match(self, ctx):
        return 0.92 if self._topic(ctx) else 0.0

    def run(self, ctx):
        topic = self._topic(ctx)
        self.researcher.gather(ctx, topic)
        stats = self.db.stats()
        if ctx.pages_read == 0:
            return Result(ctx.say("learn_failed", f"نتوانستم درباره‌ی «{topic}» صفحه‌ای بخوانم (اینترنت یا موتور جستجو در دسترس نبود).", s=topic),
                          0.1, "no_answer", data={"web_errors": list(getattr(self.web, "errors", []))[-5:]})
        return Result(ctx.say("learned", s=topic, p=ctx.pages_read, k=ctx.saved, default=f"درباره‌ی «{topic}» {ctx.pages_read} صفحه خواندم و {ctx.saved} تکه‌ی تازه ذخیره کردم "
                      f"(روی هم {stats['chunks']} تکه در حافظه دارم)."),
                      data={"topic": topic, "pages": ctx.pages_read, "saved": ctx.saved})
