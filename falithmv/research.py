# -*- coding: utf-8 -*-
"""موتور پژوهش: جستجو -> خواندن -> استخراج -> رأی‌گیری بین منابع -> تکرار تا مطمئن شدن."""
import re
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Optional

from .security import clean_untrusted
from .fa_text import (split_sentences, clean_sentence, tokset, stem, tokens,
                      persian_ratio, is_listy, has_claim, ZWNJ)
from .followup import RELATION_FA
from .qa import analyze_question
from .web import domain_of


@dataclass
class Evidence:
    text: str
    url: str = ""
    title: str = ""
    domain: str = ""
    origin: str = "page"      # page | snippet | wikipedia | memory
    rel: float = 0.0
    w: float = 0.0


@dataclass
class Answer:
    text: str
    confidence: float
    kind: str                 # pattern | sentence
    value: str = ""
    sources: list = field(default_factory=list)
    support: int = 0
    relation: str = ""
    subject: str = ""
    rival: str = ""           # پاسخِ متفاوتی که منبعِ هم‌وزنِ دیگری داده


def relevance(q, sent: str, title: str = "") -> float:
    kws = q.keywords
    if not kws:
        return 0.0
    ts, tt = tokset(sent), tokset(title)
    wt = lambda k: 1.0 + min(len(k), 8) / 8
    tot = sum(wt(k) for k in kws)
    hit = sum(wt(k) if k in ts else (0.6 * wt(k) if k in tt else 0) for k in kws)
    score = hit / tot
    subj = {stem(t) for t in tokens(q.subject)}
    if subj and subj <= (ts | tt):
        score += 0.1
    return min(1.0, score)


def trust(e: Evidence) -> float:
    d = e.domain
    if d.endswith("wikipedia.org"):
        t = 1.2
    elif d.endswith((".gov.ir", ".ac.ir", ".gov", ".edu")):
        t = 1.1
    elif e.origin == "memory":
        t = 0.95
    else:
        t = 1.0
    return t * (0.85 if e.origin == "snippet" else 1.0)


def independent(evs) -> int:
    """تعداد منابعِ واقعاً مستقل: چند دامنه که متنِ یکسان را بازنشر کرده‌اند یک منبع‌اند."""
    domains = {e.domain or e.url for e in evs}
    texts = {re.sub(r"\W+", "", e.text) for e in evs}
    return min(len(domains), len(texts))


def tense_factor(s: str) -> float:
    past = re.search(r"\bبود\b|بوده|سابق|پیشین|گذشته|قدیم", s)
    present = re.search(r"\bاست\b|می‌باشد", s)
    return 0.5 if past and not present else 1.0


# جمله‌ی «شبیه جواب»: باید گزاره (فعل/نسبت) داشته باشد، نه فقط فهرست/سرعنوان
def shorten(s: str, n: int = 320) -> str:
    if len(s) <= n:
        return s
    cut = s[:n].rsplit(" ", 1)[0]
    return cut.rstrip("،,؛ ") + "…"


class Researcher:
    def __init__(self, core):
        self.core = core
        self.cfg = core.cfg

    @property
    def web(self):
        return self.core.web

    # ------------------------------------------------------------ ارزیابی
    def evaluate(self, q, evidence) -> Optional[Answer]:
        evidence = [e for e in evidence if not is_listy(e.text)]
        if not evidence:
            return None
        for e in evidence:
            e.rel = relevance(q, e.text, e.title)
            e.w = e.rel * trust(e) * tense_factor(e.text)
        ranked = sorted(evidence, key=lambda e: -e.w)[:60]

        if q.pattern and q.subject:
            cands = {}
            for e in ranked:
                if e.rel < 0.40:
                    continue
                for val in q.pattern.extract(q.subject, e.text, e.title, q.keywords):
                    key = val.replace(ZWNJ, "").replace(" ", "")
                    c = cands.setdefault(key, {"val": val, "by": {}, "ev": [], "rel": 0.0})
                    src = e.url or e.domain
                    # هر منبع فقط یک بار شمرده می‌شود؛ صفحه‌ای که یک عدد را ده بار
                    # تکرار کرده نباید بر چند منبع مستقل غلبه کند
                    c["by"][src] = max(c["by"].get(src, 0.0), e.w)
                    c["ev"].append(e)
                    c["rel"] = max(c["rel"], e.rel)
            for c in cands.values():
                c["w"] = sum(c["by"].values())
            if not cands:
                # پرسشِ الگویی فقط با پاسخِ الگویی جواب می‌گیرد؛ جمله‌ی توصیفی حدس است
                return None
            best = max(cands.values(), key=lambda c: c["w"] + 0.5 * len(c["by"]))
            # سهمِ پاسخ از میان کاندیداهای جدی؛ اعدادِ پراکنده‌ی کنارِ متن نباید سهم را خُرد کنند
            serious = [c for c in cands.values() if c["w"] >= 0.25 * best["w"]]
            total = sum(c["w"] for c in serious)
            share = best["w"] / total if total else 0
            support = independent(best["ev"])
            rivals = [c for c in serious if c is not best and c["w"] >= 0.6 * best["w"]]
            conf = 0.30 + 0.25 * min(support, 2) + 0.20 * share
            conf *= min(1.0, 0.5 + best["rel"])
            if rivals:                      # منابع هم‌وزن، پاسخِ متفاوت می‌دهند
                clear = best["w"] >= 1.5 * max(r["w"] for r in rivals)
                conf *= 0.92 if clear else 0.82
            conf = min(conf, 0.98)
            return Answer(text=q.pattern.render(q.subject, best["val"]), confidence=round(conf, 3),
                          kind="pattern", value=best["val"], support=support,
                          sources=self._sources(best["ev"]), relation=q.pattern.name,
                          subject=q.subject, rival=max(rivals, key=lambda c: c["w"])["val"] if rivals else "")

        # --- حالت عمومی: بهترین جمله(ها)
        pool = [e for e in ranked if e.rel >= 0.4 and persian_ratio(e.text) > 0.6 and has_claim(e.text)]
        if not pool:
            return None
        subj = {stem(t) for t in tokens(q.subject)}
        for e in pool:
            lead = {stem(t) for t in tokens(e.text)[:len(subj) + 2]}
            if subj and subj <= lead and re.search(r"\bاست\b|بود|می‌باشد", e.text):
                e.w += 0.15            # جمله‌ی تعریف: «X ... است»
        pool.sort(key=lambda e: -e.w)
        top = pool[0]
        ts = tokset(top.text)
        support = independent([e for e in pool[1:]
                       if (e.domain or e.url) != (top.domain or top.url)
                       and re.sub(r"\W+", "", e.text) != re.sub(r"\W+", "", top.text)
                       and len(ts & tokset(e.text)) / max(1, len(ts | tokset(e.text))) >= 0.3])
        conf = 0.15 + 0.65 * top.rel + 0.10 * min(support, 2)
        if top.w - top.rel > 0.1:
            conf += 0.05
        # جمله‌ی معمولی (بدون الگوی دقیق) هرگز به اندازه‌ی پاسخ الگویی قابل اعتماد نیست
        conf = min(conf, 0.72) if top.rel >= 0.6 else min(conf, 0.55)
        text = clean_sentence(top.text)
        second = next((e for e in pool[1:4] if e.url == top.url and e.rel >= 0.7
                       and e.text != top.text and len(text) + len(e.text) < 380), None)
        if second:
            text += " " + clean_sentence(second.text)
        used = [top] + ([second] if second else [])
        return Answer(text=shorten(text), confidence=round(min(conf, 0.95), 3), kind="sentence",
                      support=support, sources=self._sources(used), subject=q.subject)

    @staticmethod
    def phrase(ctx, text, data) -> str:
        """جواب را با لحنِ گفتگو می‌گوید؛ خودِ واقعیت همان می‌ماند. بیرون از گفتگو متنِ رسمی."""
        if not ctx.chat:
            return text
        q = ctx.q
        value = re.sub(r"^(?:حدود|تقریباً|تقریبا)\s+", "", str(data.get("value") or ""))
        if data.get("kind") == "pattern" and value and q.pattern and q.pattern.name in RELATION_FA:
            key = "fact_number" if q.pattern.name in ("population", "area") else "fact"
            return ctx.say(key, r=RELATION_FA[q.pattern.name], s=q.subject, v=value)
        if ctx.chat.brief:
            text = split_sentences(text)[0]
        return ctx.say("sentence", x=text)

    @staticmethod
    def _sources(evs, n=5):
        out, seen = [], set()
        for e in sorted(evs, key=lambda e: -e.w):
            if e.url and e.url not in seen:
                seen.add(e.url)
                out.append({"title": e.title, "url": e.url, "domain": e.domain})
            if len(out) >= n:
                break
        return out

    # ------------------------------------------------------------ دریافت داده
    def _ingest(self, ctx, algo, url, title, domain, paragraphs, origin):
        """متن را تکه می‌کند، داده‌ی مفید را ذخیره می‌کند و جمله‌ها را به‌عنوان شاهد برمی‌گرداند."""
        evidence = []
        paragraphs = clean_untrusted(paragraphs)   # مرزِ دوم: ارائه‌دهنده‌ی افزوده‌شده هم از اینجا رد می‌شود
        with ctx.db.bulk():                     # یک تراکنش برای همه‌ی تکه‌های این صفحه
            doc_id = ctx.db.add_document(url, title, domain)
            n = 0
            for chunk in self.core.miner.chunks(paragraphs):
                if n < self.cfg.max_chunks_per_page:
                    self.core.miner.offer(ctx, algo, {"text": chunk, "url": url, "title": title,
                                                      "domain": domain, "origin": origin, "doc_id": doc_id})
                    n += 1
                for s in split_sentences(chunk):
                    if persian_ratio(s) > 0.5:
                        evidence.append(Evidence(text=s, url=url, title=title, domain=domain, origin=origin))
        return evidence

    def memory_evidence(self, q, limit=40):
        rows = self.core.db.search_chunks(q.keywords, limit=limit)
        ev = []
        for r in rows:
            for s in split_sentences(r["text"]):
                if is_listy(s):
                    continue
                ev.append(Evidence(text=s, url=r.get("url") or "", title=r.get("title") or "",
                                   domain=r.get("domain") or "", origin="memory"))
        return ev

    # ------------------------------------------------------------ پرسش‌ها
    def _queries(self, q):
        out = []
        base = q.search_text()
        if base:
            out.append(base)
        if q.formal and q.formal not in out:
            out.append(q.formal)
        if q.subject:
            out.append(f"{q.subject} ویکی‌پدیا")
        return out

    def _refine(self, q, evidence, best):
        """«سؤال حین خواندن»: کلماتی که هنوز در هیچ شاهدی دیده نشده، یا تأییدِ پاسخِ الگویی."""
        have = set()
        for e in evidence:
            have |= tokset(e.text)
        missing = [k for k in q.keywords if k not in have]
        if missing:
            return " ".join(missing + ([q.subject] if q.subject else []))[:120]
        if best and best.kind == "pattern" and best.value:
            return f"{q.subject} {best.value}"
        return ""                      # پرسشِ بهتری به ذهن نرسید؛ دورِ بیهوده نزن

    # ------------------------------------------------------------ حلقه‌ی اصلی
    @staticmethod
    def _enough(best, cfg) -> bool:
        """همین حالا برگرد؟ (بدون خواندنِ صفحه‌های بیشتر)"""
        if not best or best.confidence < cfg.confidence_threshold:
            return False
        if not cfg.fast_paths:                      # رفتار قدیم: فقط آستانه
            return True
        if best.support >= 2:                       # دو منبع مستقل هم‌عقیده
            return True
        return best.kind == "pattern" and best.confidence >= cfg.confidence_threshold + 0.15

    def _probe(self, ctx, best):
        ctx.step("اطمینان فعلی: " + (f"{best.confidence}" if best else "هنوز شاهدی نیست"))

    def run(self, ctx, q):
        algo, cfg = ctx.algo, self.cfg
        evidence, seen_urls, best = [], set(), None
        queries = self._queries(q)
        if not cfg.web_enabled:
            ctx.step("جستجوی وب در تنظیمات خاموش است")
            return None
        rounds = 0
        wiki_done = False                      # در هر پژوهش فقط یک مقاله‌ی ویکی بخوان
        while rounds < cfg.max_rounds and ctx.time_left() > 4.0:
            if rounds < len(queries):
                query = queries[rounds]
            else:
                query = self._refine(q, evidence, best)
                if not query or query in ctx.queries:
                    break                    # پرسشِ بهتری نداریم؛ بودجه را هدر نکن
            rounds += 1
            if query in ctx.queries:
                continue
            ctx.queries.append(query)
            ctx.step(f"دور {rounds}: جستجوی «{query}»")
            # دور اول فقط ویکی‌پدیا (۰٫۷ ثانیه)؛ موتورهای کند فقط اگر لازم شد
            names = ("wikipedia", "duckduckgo") if (cfg.fast_paths and rounds == 1) else None
            t = time.perf_counter()
            hits = self.web.search(query, providers=names)
            ctx.search_ms += (time.perf_counter() - t) * 1000
            ctx.results_seen += len(hits)
            if not hits:
                ctx.step("هیچ نتیجه‌ای برنگشت")
                continue

            wiki_titles = []
            if rounds == 1 and q.pattern and q.subject:
                wiki_titles.append(q.subject)       # مقاله‌ی خودِ موضوع، مثل «ایران»
            top_wiki = next((h for h in hits if h["provider"] == "wikipedia"), None)
            if top_wiki and top_wiki["title"] not in wiki_titles:
                wiki_titles.append(top_wiki["title"])

            for h in hits:                          # خلاصه‌ها = شاهد سریع + داده‌ی قابل ذخیره
                url = h["url"]
                if not h.get("snippet") or url in seen_urls:
                    continue
                if h["provider"] == "wikipedia":
                    seen_urls.add(url)
                    evidence += self._ingest(ctx, algo, url, h["title"], domain_of(url),
                                             h["snippet"].split("\n"), "wikipedia")
                else:
                    new = self._ingest(ctx, algo, url, h["title"], domain_of(url),
                                       [h["snippet"]], "snippet")
                    evidence += new

            # خروجِ زودهنگام: اگر همین خلاصه‌ها کافی بود، صفحه‌ها را نخوان (چند ثانیه صرفه‌جویی)
            before = best
            best = self.evaluate(q, evidence)
            self._probe(ctx, best)
            if self._enough(best, cfg):
                ctx.step("جواب از خلاصه‌ها کافی بود؛ صفحه‌ای خوانده نشد")
                return best
            if self._stalled(best, before, cfg):
                # پاسخِ قابل‌قبول داریم و دورِ تازه بهترش نکرده؛ صفحه‌خواندنِ دیگر بیهوده است
                ctx.step("خلاصه‌های دورِ تازه بهتر نشد؛ بیشتر از این ادامه نمی‌دهم")
                return best

            tasks = []
            if wiki_titles and not wiki_done:
                tasks.append(("wiki", wiki_titles[0]))   # فقط یکی: موازی‌سازی ویکی 429 می‌دهد
                wiki_done = True
            for h in hits:
                if len([x for x in tasks if x[0] == "url"]) >= cfg.pages_per_round:
                    break
                if h["provider"] != "wikipedia" and h["url"] not in seen_urls and self.web.fetchable(h["url"]):
                    tasks.append(("url", h["url"]))
                    seen_urls.add(h["url"])

            def job(task):
                kind, arg = task
                return self.web.wiki_article(arg) if kind == "wiki" else self.web.fetch(arg)

            if tasks:
                with ThreadPoolExecutor(max_workers=min(len(tasks), 4)) as ex:
                    pages = list(ex.map(job, tasks))
                for page in pages:
                    if not page:
                        continue
                    ctx.pages_read += 1
                    seen_urls.add(page["url"])
                    evidence += self._ingest(ctx, algo, page["url"], page["title"], page["domain"],
                                             page["paragraphs"], "page")
                    ctx.step(f"خواندم: {page['domain']} ({len(page['paragraphs'])} پاراگراف)")

            before = best
            best = self.evaluate(q, evidence)
            self._probe(ctx, best)
            if self._enough(best, cfg):
                return best
            if self._stalled(best, before, cfg):
                ctx.step("دیگر بهتر نشد؛ همین پاسخ را برمی‌گردانم")
                return best
        return best

    @staticmethod
    def _stalled(best, before, cfg) -> bool:
        """فقط وقتی دست می‌کشیم که پاسخِ قابل‌قبول داریم و دورِ تازه بهترش نکرده باشد.
        زیرِ آستانه هرگز: آنجا هنوز جا برای بهبود هست و قطع‌کردن یعن پاسخِ ناقص."""
        if best is None or before is None:
            return False
        return (best.confidence >= cfg.confidence_threshold
                and best.confidence <= before.confidence + 0.005)

    def gather(self, ctx, topic: str, rounds: int = 2):
        """فقط یاد می‌گیرد (برای الگوریتم learner): جستجو، خواندن، ذخیره."""
        if not self.cfg.web_enabled:
            return
        q = analyze_question(topic)
        queries = [q.search_text() or topic, f"{q.subject or topic} ویکی‌پدیا"]
        for query in queries[:rounds]:
            if ctx.time_left() <= 0:
                break
            ctx.queries.append(query)
            hits = self.web.search(query)
            ctx.results_seen += len(hits)
            tasks = [("wiki", h["title"]) for h in hits if h["provider"] == "wikipedia"][:1]
            tasks += [("url", h["url"]) for h in hits
                      if h["provider"] != "wikipedia" and self.web.fetchable(h["url"])][:self.cfg.pages_per_round]
            for kind, arg in tasks:
                page = self.web.wiki_article(arg) if kind == "wiki" else self.web.fetch(arg)
                if page:
                    ctx.pages_read += 1
                    self._ingest(ctx, ctx.algo, page["url"], page["title"], page["domain"],
                                 page["paragraphs"], "page")
