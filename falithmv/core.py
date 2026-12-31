# -*- coding: utf-8 -*-
"""هسته‌ی FaLithmV: الگوریتم‌ها را از پوشه‌ی algorithm/ بار می‌کند و Algorithm(n) را می‌سازد.

    متن -> نرمال‌سازی -> بخش‌بندیِ پویا -> وابستگیِ بخش‌ها -> امتیازدهی -> اجرا (موازی اگر لازم) -> ادغام
"""
import dataclasses
import importlib.util
import inspect
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .base import BaseAlgorithm, Context, Result
from .config import Config
from .db import Database
from .fa_text import _ADDRESSED, attach_is, unglue, fix_typos, formalize, greeting_reply, normalize, plain, split_greeting, to_fa_digits
from .followup import Focus, Resolution, asks_about_it, asks_again, bare_act, is_dependent, resolve
from .intent import evidence, model
from .latin import to_persian
from .miner import Miner
from .situations import about_speaker
from .remark import REACTIONS
from .need import MINE, about_a_thing, is_yours, bare_search, could_be_looked_up, without_aside
from .places import city_in, only_place
from .plugins import BUILT_IN, Approvals, Sandbox, sandboxed_algorithm
from .qa import question_key
from .research import Researcher
from .segmenter import VERB_RX, Segment, segment
from .web import WebClient, domain_of

VERSION = "1.1.0-rc.1"
MIN_SCORE = 0.1                 # زیر این امتیاز، الگوریتم نامربوط است و اجرا نمی‌شود
CERTAIN = 0.95                  # قانون‌های این‌قدر مطمئن (بحران، حریم خصوصی، حافظه) با آمار زیر سؤال نمی‌روند
SETTLED = 0.9                   # یک قانون جمله را می‌شناسد؛ الگوریتم‌هایی که سقفِ امتیازشان پایین‌تر است دیگر سنجیده نمی‌شوند
CLAIM = 0.4                     # کمترین احتمالِ مدلِ نیت برای وارد کردنِ یک الگوریتم به رقابت
LIKELY = 0.35                   # زیر CLAIM ولی با فاصله‌ی روشن از بقیه: بهتر از «نفهمیدم»، ضعیف‌تر از هر قانون
CONFLICT = 0.85                 # مدل این‌قدر به نیتِ دیگری مطمئن است و قانون را بی‌اساس می‌داند
CERTAINLY_SAID = 0.8            # جمله‌ای که مدل این‌قدر خبری می‌داند، سؤال نیست هرچند واژه‌ی پرسشی دارد
FAILURE_LIMIT = 5               # این تعداد خطای پشت‌سرهم -> کنار گذاشتنِ موقت
FAILURE_COOLDOWN = 60.0
_CORRECTION = re.compile(r"^(?:نه[،,]? ?(?:یعنی|منظورم)|منظورم) (?:این بود |اینه )?(?:که )?")

_TELLS_NAME = re.compile(r"(?<![آ-ی])(?:اسم(?!ت)[آ-ی]*|به نام|صدا(?:ش|م)? ?(?:می ?کن|می ?زن)[آ-ی]*|بهش می ?گ[آ-ی]*|لقب[آ-ی]*)(?![آ-ی])")
_BARE_OBJECT = re.compile(r"^(?:چی|کی|کدوم|کدومش|کجا) ?(?:رو|و|را)$")
_MOODS = ("crisis", "sorry_loss", "sick", "sad", "anxious", "angry", "tired")      # the first one present is answered


_CALLED = re.compile(rf"[ ،,]+(?:{_ADDRESSED})(?=[ ؟?!.]*$)")

_EXCLAIMS = re.compile(r"(?:^| )(?:چقدر|چه قدر) (?:هوا (?:گرم|سرد|خوب|دلگیر)|زود|دیر|خوب|بد|سخت|راحت|قشنگ|زیبا|ناز|گرون|شلوغ|خلوت|سرد|گرم|عجیب|جالب|باحال|خسته|کلافه|لذت|بی ?[آ-ی]{2,}|خوش ?[آ-ی]{2,}|بامزه|مزخرف|دلم|حرف|کار دار)[آ-ی]*(?: |$)")
_SIGH = re.compile(r"^(?:ای )?(?:و+ا+ی+|آ+خ+|او+ف+|اه+|هع?ی+|ای بابا)[ !.،]*$")


_NO_ANSWER = ("cannot_tell", "dont_know", "clarify", "clock_cannot")


class FaLithmV:
    def __init__(self, config: Config = None, web=None):
        self.cfg = config or Config()
        self.db = Database(self.cfg.db_path)
        self.web = web or WebClient(self.cfg)
        self.miner = Miner(self)
        self.researcher = Researcher(self)
        self.algos = {}            # {n: instance}
        self.skipped = {}          # {file: why an external algorithm is not running}
        self.sandbox = Sandbox()
        self.load_errors = []
        self.work = {"messages": 0, "segments": 0, "scored": 0, "run": 0, "web": 0}     # how much was done; see benchmarks/dialogue.py
        self.health = {}           # {n: {"runs","failures","streak","total_ms","open_until"}}
        self._health_lock = threading.Lock()
        self._pool = ThreadPoolExecutor(max_workers=max(1, self.cfg.segment_workers), thread_name_prefix="segment")
        self.reload()

    def close(self):
        self._pool.shutdown(wait=False, cancel_futures=True)
        self.db.close()

    # ------------------------------------------------------------ Algorithm(n)
    def reload(self):
        """فایل‌های algorithm/ را می‌خواند: داخلی‌ها همیشه، بیرونی‌ها فقط با تأییدِ صاحبِ ربات (plugins.py)."""
        self.algos, self.load_errors, self.skipped = {}, [], {}
        approvals = Approvals(self.cfg.approvals_path)
        for path in sorted(Path(self.cfg.algorithms_dir).glob("*.py")):
            if path.name.startswith("_"):
                continue
            try:
                if path.name not in BUILT_IN:
                    mode, detail = approvals.status(path)
                    if mode == "sandboxed":
                        reason = self.sandbox.problem((self.cfg.db_path, self.cfg.approvals_path))
                        if not reason:
                            algo = sandboxed_algorithm(self, path, detail, self.sandbox)
                            if algo.number in self.algos:
                                self.load_errors.append(f"{path.name}: شماره‌ی {algo.number} تکراری است")
                            else:
                                self.algos[algo.number] = algo
                            continue
                        mode, detail = None, f"sandbox unavailable, not executed: {reason}"
                    if mode is None:
                        self.skipped[path.name] = detail
                        continue
                spec = importlib.util.spec_from_file_location(f"falithmv_algo_{path.stem}", path)
                mod = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(mod)
                for _, cls in inspect.getmembers(mod, inspect.isclass):
                    if (issubclass(cls, BaseAlgorithm) and cls is not BaseAlgorithm
                            and cls.__module__ == mod.__name__ and cls.number > 0):
                        if cls.number in self.algos:
                            self.load_errors.append(f"{path.name}: شماره‌ی {cls.number} تکراری است")
                            continue
                        self.algos[cls.number] = cls(self)
            except Exception as e:               # یک افزونه‌ی خراب نباید بقیه را از کار بیندازد
                self.load_errors.append(f"{path.name}: {type(e).__name__}: {e}")
        return len(self.algos)

    def algorithm(self, n: int):
        """دسترسی به الگوریتم شماره‌ی n  ->  core.algorithm(7)"""
        return self.algos.get(n)

    def __len__(self):
        return len(self.algos)

    def __iter__(self):
        return iter(sorted(self.algos.values(), key=lambda a: a.number))

    # ------------------------------------------------------------ سلامتِ الگوریتم‌ها
    def _record(self, algo, ms, failed):
        with self._health_lock:
            h = self.health.setdefault(algo.number, {"runs": 0, "failures": 0, "streak": 0, "total_ms": 0.0, "open_until": 0.0})
            h["runs"] += 1
            h["total_ms"] += ms
            h["failures"] += failed
            h["streak"] = h["streak"] + 1 if failed else 0
            if h["streak"] >= FAILURE_LIMIT:
                h["open_until"], h["streak"] = time.monotonic() + FAILURE_COOLDOWN, 0

    def _available(self, algo) -> bool:
        h = self.health.get(algo.number)
        return not h or h["open_until"] <= time.monotonic()

    # ------------------------------------------------------------ برنامه‌ی اجرا
    def plan(self, text: str):
        """(متنِ نرمال، سلام، بخش‌ها). هیچ الگوریتمی اجرا نمی‌شود."""
        norm = attach_is(unglue(normalize(to_persian(text)), model().vocabulary), model().vocabulary)
        if not _TELLS_NAME.search(plain(norm)):          # «اسم گربه‌م لوسیه» is a name, not a misspelt «روسیه»
            norm = fix_typos(norm, model().vocabulary)
        greeting, rest = split_greeting(norm)
        segs = [Segment(rest, "request")] if asks_again(rest) else [Segment(rest, "question")] if bare_act(rest) else segment(rest)
        useful = [s for s in segs if s.kind != "filler"] or segs[:1]
        for s in useful:                                  # «پایتون چیه داداش»: who is spoken to is no part of the question, nor of a search
            if s.kind in ("question", "request") and len(s.text.split()) > 2:
                s.text = _CALLED.sub("", s.text)
        for i in range(len(useful) - 1, 0, -1):          # «ساعتت چنده؟ نه یعنی ساعت الان چنده»: جمله‌ی اصلاح‌شده کنار می‌رود
            fixed = _CORRECTION.sub("", useful[i].text)
            if fixed and fixed != useful[i].text:
                useful[i].text = fixed
                del useful[i - 1]
        for i in range(len(useful) - 1, 0, -1):          # «چتر لازمه؟ رشتم»: where the question is about
            city = only_place(useful[i].text)
            if city and useful[i - 1].kind == "question" and not city_in(useful[i - 1].text) and evidence(useful[i - 1].text).best in ("weather", "datetime"):
                useful[i - 1].text = re.sub(r"[ ؟?!.،]*$", "", useful[i - 1].text) + f" در {city}؟"
                del useful[i]
        if len(useful) > 1:                              # «وای» before «امروز حالم بده» colours it, it says nothing by itself
            useful = [s for s in useful if not _SIGH.match(plain(s.text))] or useful[:1]
        for i in range(len(useful) - 1, 0, -1):          # «فردا هفت صبح، چراغ رو روشن کن»: when something is to be done is no question about time
            if useful[i - 1].kind == "statement" and "؟" not in useful[i - 1].text and evidence(useful[i - 1].text).best == "datetime" \
                    and evidence(useful[i].text).best == "device" and evidence(norm).of("device") >= 0.9:
                useful[i].text = f"{useful[i - 1].text} {useful[i].text}"
                del useful[i - 1]
        overflow = max(0, len(useful) - self.cfg.max_segments)
        useful = useful[:self.cfg.max_segments]
        topics, places = [], False
        for i, s in enumerate(useful):
            weather = evidence(s.text).best == "weather"
            if topics and (is_dependent(s.text) or weather and places and not city_in(s.text)):      # «هوای همدان ...؟ بارون هم میاد؟»
                s.depends_on = topics[:]
            if s.kind not in ("social", "thanks", "bye"):
                topics.append(i)
                places = places or bool(city_in(s.text)) and weather
        return norm, greeting, useful, overflow

    def preview(self, text: str, chat=None):
        """[(ctx, نامزدها)] برای هر بخش، بدون اجرا؛ برای تصمیم‌هایی مثل «آیا این حرف به من مربوط است؟»."""
        _, greeting, segs, _ = self.plan(text)
        focus = chat.focus if chat else Focus()
        return [self._prepare(text, s, greeting, False, chat, focus) for s in segs]

    def ask(self, text: str, chat=None) -> dict:
        """یک پیام با هر تعداد نیت -> یک خروجیِ ساخت‌یافته با حفظِ ترتیبِ اصلی."""
        t0 = time.perf_counter()
        self.work["messages"] += 1
        norm, greeting, segs, overflow = self.plan(text)
        greeting_only = bool(greeting) and not segs
        if not segs:
            segs = [Segment("", "statement")]
        focus = chat.focus if chat else Focus()
        done = [None] * len(segs)
        while None in done:
            ready = [i for i, d in enumerate(done) if d is None and all(done[j] is not None for j in segs[i].depends_on)]
            jobs = []
            for i in ready:
                base = self._carry(focus, [done[j] for j in segs[i].depends_on])
                jobs.append((i, *self._prepare(text, segs[i], greeting, greeting_only, chat, base)))
            slow = [j for j in jobs if j[2] and j[2][0].slow]
            futures = {j[0]: self._pool.submit(self._execute, j[1], j[2]) for j in slow} if len(slow) > 1 else {}
            for i, ctx, cands in jobs:
                if i not in futures:
                    done[i] = self._execute(ctx, cands)
            for i, f in futures.items():
                done[i] = f.result()
        return self._merge(text, norm, greeting, segs, done, overflow, focus, t0, chat)

    def _prepare(self, raw, seg, greeting, greeting_only, chat, focus):
        """ارجاع‌ها را حل می‌کند و نامزدها را امتیاز می‌دهد."""
        searched = bare_search(seg.text) and chat and without_aside(chat.last_question())          # «سرچ کن»: about the question before it
        act = "" if searched or asks_about_it(seg.text, focus) else bare_act(seg.text)
        res = Resolution(searched, True) if searched else Resolution(seg.text, unresolved=True) if act else resolve(without_aside(seg.text), focus)
        if not res.changed and plain(raw).strip(" ؟?!.") == "و " + plain(seg.text).strip(" ؟?!."):     # «و روسیه؟»: the «و» is the reference
            joined = resolve("و " + seg.text, focus)
            res = joined if joined.changed else res
        formal = formalize(res.text)
        ctx = Context(self, raw, res.text, res.text, formal, greeting, greeting_only, chat=chat, kind=seg.kind)
        if ctx.kind == "question" and "؟" not in seg.text and ctx.evidence.best == "statement" and ctx.evidence.p >= CERTAINLY_SAID:
            ctx.kind = "statement"                                   # «فقط می‌خواستم ببینم هستی» has the form of a question only
        if ctx.kind == "question" and "؟" not in raw and _EXCLAIMS.search(ctx.plain) and ctx.evidence.of("knowledge") < 0.5:
            ctx.kind = "statement"                                   # «بچه‌ها چقدر زود بزرگ میشن» asks for no number
        # «این بابت خوشحالم» یا «چطوری؟» ضمیر دارد ولی به موضوعِ قبلی نیاز ندارد
        about_us = ctx.evidence.best in ("social", "identity", "chitchat", "emotion") and ctx.evidence.p >= 0.6
        # «تقصیر اون بود» tells something; only a question or a wish needs to know who «اون» is
        told = ctx.kind == "statement" and VERB_RX.search(plain(seg.text).split()[-1] if seg.text.split() else "") and "؟" not in seg.text
        unresolved = res.unresolved and not (seg.kind in ("social", "statement") and "؟" not in seg.text or about_us or told) or bool(act)
        ctx.extra.update(focus=focus, unresolved=unresolved, act=act, search=bool(searched), original=seg.text, rules=set())
        if res.changed:
            ctx.step(f"ارجاع حل شد: «{seg.text}» → «{res.text}»")
        self.work["segments"] += 1
        ordered = [a for a in sorted(self.algos.values(), key=lambda a: (-a.ceiling, a.number)) if not a.companion and self._available(a)]
        return ctx, self._candidates(ctx, ordered)

    def _candidates(self, ctx, ordered):
        """الگوریتم‌های مناسب، بهترین اول. آن‌هایی که به‌خاطر یک قانونِ مطمئن سنجیده نشدند در ``unscored`` می‌مانند."""
        cands, best = [], 0.0
        ctx.extra["unscored"] = []
        for n, algo in enumerate(ordered):
            if best >= SETTLED and algo.ceiling < best:           # a rule already knows this sentence; memory lookups and fallbacks cannot win
                ctx.extra["unscored"] = ordered[n:]
                break
            self.work["scored"] += 1
            try:
                score = float(algo.match(ctx) or 0.0)
            except Exception as e:
                ctx.step(f"match خطا داد در الگوریتم {algo.number}: {type(e).__name__}: {e}")
                self._record(algo, 0.0, True)
                continue
            if score >= CLAIM:
                ctx.extra["rules"].add(algo.intent)
            score = self._weigh(algo, score, ctx)
            best = max(best, score)
            if score >= MIN_SCORE:
                cands.append((score, algo.priority, -algo.number, algo))
        cands.sort(key=lambda c: c[:3], reverse=True)
        ctx.step("نامزدها: " + ", ".join(f"{c[3].number}({c[0]:.2f})" for c in cands[:5]))
        ctx.extra["scores"] = {c[3].number: c[0] for c in cands}
        return [c[3] for c in cands]

    def _weigh(self, algo, rule, ctx) -> float:
        """شواهدِ قانون و شواهدِ آماری را یکی می‌کند.

        قانونِ خوب دقیق است ولی جمله‌ی تازه را نمی‌شناسد؛ مدل جمله‌ی تازه را می‌شناسد ولی گاهی اشتباه می‌کند.
        پس مدل می‌تواند الگوریتمی را به رقابت بیاورد که قانونش چیزی ندیده، و قانونِ ضعیف را وقتی خودش خیلی مطمئن است عقب بزند.
        """
        ev = ctx.evidence
        if rule >= CERTAIN or not ctx.plain or ctx.extra["unresolved"] or algo.intent not in ev.intents:
            return rule
        p = ev.of(algo.intent)
        if algo.intent == "identity" and rule < 0.35 and about_a_thing(ctx):
            return rule                                          # «ستون چیه» is about a thing, not about the bot
        if algo.intent in ("social", "emotion") and ctx.kind == "statement" and len(ctx.plain.split()) > 4 and not (is_yours(ctx.plain) or about_speaker(ctx.plain) or MINE.search(ctx.plain)):
            return rule                                          # a long remark about others is not a thank-you and not somebody's own mood
        if p < 0.85 and (len(ctx.plain.split()) == 1 or _BARE_OBJECT.match(ctx.plain)):
            # «ریاضی» تنها، جوابِ یک سؤال است نه درخواست؛ «چی رو؟» هم چیزی برای فهمیدن ندارد
            return rule
        if ev.best == algo.intent and p >= CLAIM and algo.accepts(ctx):
            return max(rule, min(algo.claim_max, 0.52 + 0.33 * p))
        if ev.best == algo.intent and p >= LIKELY and ctx.kind != "statement" and ev.margin >= 0.15 and rule < 0.35 and algo.accepts(ctx):
            return 0.35                                          # better than small talk, weaker than any rule that knows the sentence
        if rule > 0.6 and ev.best != algo.intent and ev.p >= CONFLICT and p < 0.05:
            return rule * 0.8
        return rule

    def _run(self, algo, ctx):
        ctx.algo = algo
        self.work["run"] += 1
        self.work["web"] += algo.slow and algo.intent == "knowledge"
        t = time.perf_counter()
        try:
            r = algo.run(ctx)
        except Exception as e:                    # خطای یک الگوریتم = نوبتِ نامزدِ بعدی
            ctx.step(f"الگوریتم {algo.number} خطا داد: {type(e).__name__}: {e}")
            self._record(algo, (time.perf_counter() - t) * 1000, True)
            return None
        self._record(algo, (time.perf_counter() - t) * 1000, False)
        return r

    def _execute(self, ctx, cands) -> dict:
        tried, chosen, res = [], None, None
        scores = ctx.extra.get("scores", {})
        for algo in cands:
            # «پیدا نکردم» صادقانه‌تر از «اوکی، گرفتم» است: نامزدِ خیلی ضعیف‌تر جای جوابِ منفیِ نامزدِ مناسب را نمی‌گیرد
            if res is not None and scores.get(algo.number, 1.0) < 0.7 * scores.get(chosen.number, 0.0):
                break
            tried.append(algo.number)
            r = self._run(algo, ctx)
            if r is None:
                continue
            if chosen is None or r.status == "ok":
                chosen, res = algo, r
            try:
                algo.on_output(ctx, r)
            except Exception as e:
                ctx.step(f"on_output خطا داد در الگوریتم {algo.number}: {type(e).__name__}: {e}")
            if r.status == "ok":
                break
            ctx.step(f"الگوریتم {algo.number} جواب مطمئنی نداد؛ سراغ نامزد بعدی")
        if res is None and ctx.extra["unscored"]:                 # the sure one stepped back («بله یا نه؟» was not answered): ask the others
            return self._execute(ctx, self._candidates(ctx, ctx.extra["unscored"]))
        if res is None:
            # a real question nobody here can answer: say so and leave the search to the person who asks
            asks = "" if ctx.extra["unresolved"] or not ctx.q.keywords else "cannot_tell" if could_be_looked_up(ctx) else "dont_know" if ctx.kind == "question" else ""
            res = Result(ctx.say(asks or "clarify", "متوجه منظورتان نشدم."), confidence=0.0, status="no_answer", data={"key": asks or "clarify"})

        ctx.primary = res
        helpers = []
        for algo in self:                         # همراه‌ها: ادغامِ چند الگوریتم روی یک بخش
            if not algo.companion or not self._available(algo) or not self._matches(algo, ctx):
                continue
            extra = self._run(algo, ctx)
            if extra is not None:
                helpers.append(algo.number)
                res.data.setdefault("companions", {})[algo.name] = extra.data
                if extra.response:
                    res.response = f"{res.response} {extra.response}".strip()
        q = ctx.q
        return {
            "text": ctx.extra["original"], "resolved": ctx.segment, "formal": ctx.formal, "kind": ctx.kind,
            "intent": chosen.intent if chosen else "unknown",
            "Algorithm": chosen.number if chosen else None,
            "algorithm": chosen.number if chosen else None,
            "algorithm_name": chosen.name if chosen else None,
            "tried": tried, "companions": helpers, "status": res.status, "confidence": round(res.confidence, 3),
            "response": res.response, "sources": res.sources or ctx.sources, "data": res.data,
            "search": {"queries": ctx.queries, "results_seen": ctx.results_seen,
                       "pages_read": ctx.pages_read, "search_ms": round(ctx.search_ms)},
            "learned": ctx.saved, "trace": ctx.trace, "focus": self._focus(chosen, q, res),
            "key": res.data.get("key") or (question_key(q) if q.keywords and chosen and chosen.intent == "knowledge" else ""),
        }

    def _matches(self, algo, ctx) -> bool:
        try:
            return (algo.match(ctx) or 0.0) >= MIN_SCORE
        except Exception as e:
            ctx.step(f"match خطا داد در همراهِ {algo.number}: {type(e).__name__}: {e}")
            self._record(algo, 0.0, True)
            return False

    @staticmethod
    def _focus(algo, q, res):
        """موضوعی که پرسشِ بعدی می‌تواند به آن ارجاع بدهد."""
        if not algo:
            return None
        if res.data.get("focus"):
            return Focus(**res.data["focus"])
        if algo.intent == "weather" and res.data.get("city"):
            return Focus(subject=res.data["city"], city=res.data["city"], kind="weather", source="open-meteo.com")
        if algo.intent == "knowledge" and q.subject and len(q.subject) <= 60:
            return Focus(subject=q.subject, relation=q.pattern.name if q.pattern else "",
                         value=str(res.data.get("value") or ""), kind="knowledge",
                         source=(res.sources or [{}])[0].get("domain") or domain_of((res.sources or [{}])[0].get("url", "")))
        return None

    @staticmethod
    def _carry(focus, done):
        """موضوعِ گفتگو بعد از چند بخش. «یکی دیگه» یا «ضربدر ۲» موضوعِ دانشیِ قبلی را پاک نمی‌کند."""
        for s in done:
            if s["data"].get("focus"):
                focus = dataclasses.replace(focus, **s["data"]["focus"])
            elif s["focus"]:
                focus = s["focus"]
        return focus

    # ------------------------------------------------------------ ادغام
    @staticmethod
    def _name_the_unanswered(done, chat):
        """In a message of several questions «این یکی رو نمی‌دونم» says nothing: which one? The first of them names them all, in one line."""
        asked = [s for s in done if s["kind"] in ("question", "request") or "؟" in s["text"]]
        lost = [s for s in asked if s["data"].get("key") in _NO_ANSWER and s["status"] != "ok" and not s["data"].get("optional")]
        if not chat or len(done) < 3 or not lost or len(asked) < 3:
            return
        names = list(dict.fromkeys("«" + " ".join(s["text"].strip(" ؟?!.،,").split()[:9]) + "»" for s in lost))
        lost[0]["response"], lost[0]["data"]["named"] = chat.say("cannot_these" if len(names) > 1 else "cannot_this", x=chat.join(names)), True
        for s in lost[1:]:
            s["response"], s["answered_with"] = "", done.index(lost[0])

    def _merge(self, text, norm, greeting, segs, done, overflow, focus, t0, chat) -> dict:
        seen = {}
        for i, s in enumerate(done):              # «پایتخت ژاپن؟ پایتخت ژاپن کجاست؟» یک جواب دارد
            key = s["key"] if s["status"] == "ok" and s["data"].get("key") != "joke" else ""     # two unknown things are two things, and who asks for two jokes gets two
            if key:
                first = seen.setdefault(key, i)
                s["duplicate_of"] = first if first != i else None
        self._name_the_unanswered(done, chat)
        real = [s for s in done if s["status"] == "ok" and not s["data"].get("optional")]
        shown = [s for s in done if s["response"] and s.get("duplicate_of") is None
                 and not (s["data"].get("optional") and real)]
        if any(s["data"].get("emotion") in _MOODS for s in shown):     # «یه چی بگو، خیلی حالم گرفته»: no joke unless one was asked for
            shown = [s for s in shown if s["data"].get("key") != "joke" or re.search(r"جوک|لطیفه|بخند", s["text"])]
        keys = [s["data"].get("key") for s in shown]
        if len(shown) > 1:                        # one short reaction is enough, and «I did not get that» is not worth saying next to an answer
            first = next((s for s in shown if s["data"].get("topic")), None) or next((s for s in shown if s["data"].get("key") == "react"), None)
            silent = {"clarify"} | ({"dont_know"} if "cannot_tell" in keys else set()) if any(k not in ("clarify", "dont_know", "cannot_tell") for k in keys) else set()
            shown = [s for s in shown if (s["data"].get("key") not in silent or s["data"].get("named")) and (s["data"].get("key") != "react" or s is first and "cannot_tell" not in keys)] or shown[:1]
        said = set()
        for s in list(shown):                     # «حقوقم اومد، سلام کرد رفت» is one joke, not two
            key = s["data"].get("key")
            if key in REACTIONS and key in said:
                shown.remove(s)
            said.add(key)
        moods = [s for s in shown if s["data"].get("emotion")]
        if len(moods) > 1:                        # «عالیه، باز نت قطع شد»: one reaction, to the mood that matters most
            keep = min(moods, key=lambda s: (_MOODS + (s["data"]["emotion"],)).index(s["data"]["emotion"]))
            shown = [s for s in shown if s is keep or not s["data"].get("emotion")]
        parts = [s["response"] for s in shown]
        if greeting and not any(s["data"].get("greeting_included") for s in done):
            parts.insert(0, chat.say("greet_prefix", name=chat.first_name()) if chat else greeting_reply(greeting))
        if overflow:
            parts.append(chat.say("overflow", n=overflow) if chat else f"({overflow} بخشِ آخر بررسی نشد؛ جداگانه بپرسید.)")
        # در گفتگو، پیامِ چندبخشی خطِ جدا می‌خواهد تا جواب‌ها قاطی نشوند
        lines = chat and len(parts) > 3
        if not lines:                             # «۸ «سووشون» رو بخون» بدون نقطه یک جمله خوانده می‌شود
            parts = [p + "." if (p[-1].isalnum() or p[-1] in "»٪") and "://" not in p.split()[-1] else p for p in parts[:-1]] + parts[-1:]
        response = ("\n" if lines else " ").join(parts) or "متوجه نشدم؛ می‌شود دقیق‌تر بپرسید؟"
        if self.cfg.persian_digits:
            response = to_fa_digits(response)
        main = next((s for s in done if s["status"] == "ok"), done[0])
        sources = list({src["url"]: src for s in done for src in s["sources"]}.values())
        total_ms = round((time.perf_counter() - t0) * 1000)
        ok = [s["status"] == "ok" for s in done]
        self.db.log(main["algorithm"] or 0, total_ms, "ok" if all(ok) else "partial" if any(ok) else "no_answer")
        return {
            "response": response,
            "shown": [done.index(s) for s in shown],
            "Algorithm": main["algorithm"], "algorithm_name": main["algorithm_name"],
            "algorithms_used": [s["algorithm"] for s in done],
            "status": "ok" if all(ok) else "partial" if any(ok) else "no_answer",
            "confidence": round(min(s["confidence"] for s in done), 3),
            "time": {"total_ms": total_ms, "search_ms": round(sum(s["search"]["search_ms"] for s in done))},
            "input": {"original": text, "normalized": norm, "greeting": greeting},
            "sources": sources,
            "search": {"queries": [q for s in done for q in s["search"]["queries"]],
                       "results_seen": sum(s["search"]["results_seen"] for s in done),
                       "pages_read": sum(s["search"]["pages_read"] for s in done)},
            "learned": {"saved_chunks": sum(s["learned"] for s in done), "db": self.db.stats()},
            "segments": done, "overflow": overflow,
            # what the answer was about and why, so that «چرا؟» and «منظورت چیه؟» can be answered later
            "said": {"intent": (shown[-1] if shown else main)["intent"], "key": str((shown[-1] if shown else main)["data"].get("key") or ""),
                     "because": str((shown[-1] if shown else main)["data"].get("because") or ""), "mean": str((shown[-1] if shown else main)["data"].get("mean") or "")},
            "focus": self._carry(focus, done),
        }
