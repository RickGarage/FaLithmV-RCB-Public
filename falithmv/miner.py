# -*- coding: utf-8 -*-
"""داده‌کاو: تکه‌های متن را می‌سنجد و داده‌ی مفید را در SQLite ذخیره می‌کند."""
import re

from .fa_text import persian_ratio, split_sentences, clean_sentence, is_listy

BOILER = ("کوکی", "حریم خصوصی", "تمامی حقوق", "کلیه حقوق", "ثبت نام", "ثبت‌نام", "خبرنامه",
          "کپی برداری", "کپی‌برداری", "نظرات کاربران", "شرایط استفاده", "برای مشاهده", "اشتراک گذاری",
          "اشتراک‌گذاری", "دیدگاه خود", "تبلیغات", "copyright", "cookie", "ورود به حساب", "فراموشی رمز")


class Miner:
    def __init__(self, core):
        self.core = core

    def chunks(self, paragraphs, limit=500):
        """چند جمله‌ی پشت‌سرهم را تا ~500 نویسه به یک تکه تبدیل می‌کند."""
        out, cur = [], ""

        def close(t):
            # تکه‌ها همیشه باید جمله‌ی کامل باشند وگرنه «فهرست» حساب می‌شوند
            t = t.rstrip(" ،,؛\t")
            return t if re.search(r"[.؟!]$", t) else t + "."

        for p in paragraphs:
            for s in split_sentences(p):
                s = clean_sentence(s)
                if len(s) < 12:
                    continue
                if cur and len(cur) + len(s) > limit:
                    out.append(close(cur))
                    cur = ""
                cur = (cur + " " + s).strip()
        if cur:
            out.append(close(cur))
        return out

    def default_useful(self, text: str) -> bool:
        low = text.lower()
        if not (50 <= len(text) <= 900):
            return False
        if persian_ratio(text) < 0.6 or len(text.split()) < 7:
            return False
        if any(b in low for b in BOILER):
            return False
        if is_listy(text):                     # سطرِ فهرست/جدول را در حافظه نگه نمی‌داریم
            return False
        return bool(re.search(r"[.؟!]$|است|بود|می‌باشد|شد|دارد", text))

    def offer(self, ctx, algo, item: dict) -> bool:
        """item: {text,url,title,domain,origin,doc_id}. الگوریتم می‌تواند با on_data تصمیم بگیرد."""
        decision = None
        if algo is not None:
            try:
                decision = algo.on_data(ctx, item)
            except Exception as e:
                ctx.step(f"on_data error: {e}")
        if decision is None:
            decision = self.default_useful(item["text"])
        if decision and self.core.db.add_chunk(item.get("doc_id", 0), item["text"], item.get("origin", "page")):
            ctx.saved += 1
            return True
        return False
