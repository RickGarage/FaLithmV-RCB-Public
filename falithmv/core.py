# -*- coding: utf-8 -*-
"""هسته‌ی FaLithmV: الگوریتم‌ها را از پوشه‌ی algorithm/ بار می‌کند و Algorithm(n) را می‌سازد."""
import importlib.util
import inspect
import json
import time
from datetime import datetime, timezone
from pathlib import Path

from .base import BaseAlgorithm, Context, Result
from .config import Config
from .db import Database
from .fa_text import (normalize, formalize, split_greeting, split_segments,
                      greeting_reply, to_fa_digits)
from .miner import Miner
from .research import Researcher
from .web import WebClient

VERSION = "0.1.0"


class FaLithmV:
    def __init__(self, config: Config = None, web=None):
        self.cfg = config or Config()
        self.db = Database(self.cfg.db_path)
        self.web = web or WebClient(self.cfg)
        self.miner = Miner(self)
        self.researcher = Researcher(self)
        self.algos = {}            # {n: instance}
        self.load_errors = []
        self.reload()

    # ------------------------------------------------------------ Algorithm(n)
    def reload(self):
        """همه‌ی فایل‌های *.py داخل algorithm/ را می‌خواند (فایل‌های شروع‌شده با _ نادیده‌اند)."""
        self.algos, self.load_errors = {}, []
        folder = Path(self.cfg.algorithms_dir)
        for path in sorted(folder.glob("*.py")):
            if path.name.startswith("_"):
                continue
            try:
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
            except Exception as e:
                self.load_errors.append(f"{path.name}: {type(e).__name__}: {e}")
        return len(self.algos)

    def algorithm(self, n: int):
        """دسترسی به الگوریتم شماره‌ی n  ->  core.algorithm(7)"""
        return self.algos.get(n)

    def __len__(self):
        return len(self.algos)

    def __iter__(self):
        return iter(sorted(self.algos.values(), key=lambda a: a.number))

    # ------------------------------------------------------------ ورودی -> خروجی
    def ask(self, text: str, on_step=None) -> dict:
        t0 = time.perf_counter()
        norm = normalize(text)
        greeting, rest = split_greeting(norm)
        segments = split_segments(rest)
        greeting_only = bool(greeting) and not segments
        if greeting_only or not segments and not greeting:
            segments = [""]

        seg_out, parts, used = [], [], []
        for seg in segments:
            out = self._handle_segment(text, seg, greeting, greeting_only, on_step)
            seg_out.append(out)
            used.append(out["algorithm"])

        greeting_included = any(s["_res"] and s["_res"].data.get("greeting_included") for s in seg_out)
        real = [s for s in seg_out if s["_res"] and s["_res"].status == "ok"
                and not s["_res"].data.get("optional")]
        for s in seg_out:
            r = s["_res"]
            if not r or not r.response:
                continue
            if r.data.get("optional") and real:
                continue
            parts.append(r.response)
        if greeting and not greeting_included:
            parts.insert(0, greeting_reply(greeting))
        if not parts:
            parts = ["متوجه نشدم؛ می‌شود دقیق‌تر بپرسید؟"]
        response = " ".join(parts)
        if self.cfg.persian_digits:
            response = to_fa_digits(response)

        main = next((s for s in seg_out if s["_res"] and s["_res"].status == "ok"), seg_out[0])
        sources, queries, seen = [], [], set()
        for s in seg_out:
            for src in s["sources"]:
                if src["url"] not in seen:
                    seen.add(src["url"])
                    sources.append(src)
            queries += s["search"]["queries"]
        total_ms = round((time.perf_counter() - t0) * 1000)
        ok = all(s["_res"] and s["_res"].status == "ok" for s in seg_out)
        conf = min((s["_res"].confidence for s in seg_out if s["_res"]), default=0.0)
        self.db.log(text, response, main["algorithm"] or 0, total_ms)

        for s in seg_out:
            s.pop("_res", None)
        return {
            "response": response,
            "Algorithm": main["algorithm"],
            "algorithm_name": main["algorithm_name"],
            "algorithms_used": used,
            "status": "ok" if ok else "partial" if any(s["status"] == "ok" for s in seg_out) else "no_answer",
            "confidence": round(conf, 3),
            "time": {"total_ms": total_ms,
                     "search_ms": round(sum(s["search"]["search_ms"] for s in seg_out))},
            "input": {"original": text, "normalized": norm, "greeting": greeting},
            "sources": sources,
            "search": {"queries": queries,
                       "results_seen": sum(s["search"]["results_seen"] for s in seg_out),
                       "pages_read": sum(s["search"]["pages_read"] for s in seg_out)},
            "learned": {"saved_chunks": sum(s["learned"] for s in seg_out), "db": self.db.stats()},
            "segments": seg_out,
            "core": {"version": VERSION, "algorithms_loaded": len(self.algos)},
            "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }

    def ask_json(self, text: str, indent=2) -> str:
        return json.dumps(self.ask(text), ensure_ascii=False, indent=indent)

    __call__ = ask

    # ------------------------------------------------------------ یک بخش
    def _handle_segment(self, raw, seg, greeting, greeting_only, on_step=None):
        formal = formalize(seg)
        ctx = Context(self, raw, seg, seg, formal, greeting=greeting,
                      greeting_only=greeting_only, on_step=on_step)
        cands = []
        for algo in self.algos.values():
            ctx.algo = algo
            try:
                score = float(algo.match(ctx) or 0)
            except Exception as e:
                ctx.step(f"match خطا داد در الگوریتم {algo.number}: {e}")
                score = 0.0
            if score > 0:
                cands.append((score, algo.priority, -algo.number, algo))
        cands.sort(key=lambda c: (c[0], c[1], c[2]), reverse=True)
        ctx.step("نامزدها: " + ", ".join(f"{c[3].number}({c[0]:.2f})" for c in cands[:5]))
        ctx.emit("candidates", items=[{"number": c[3].number, "name": c[3].name,
                                       "score": round(c[0], 3)} for c in cands])

        tried, chosen, res = [], None, None
        for score, _, _, algo in cands:
            ctx.algo = algo
            tried.append(algo.number)
            ctx.emit("run", number=algo.number, name=algo.name)
            try:
                r = algo.run(ctx)
            except Exception as e:
                ctx.step(f"الگوریتم {algo.number} خطا داد: {type(e).__name__}: {e}")
                r = None
            if r is None:
                continue
            if chosen is None or r.status == "ok":
                chosen, res = algo, r
            try:
                algo.on_output(ctx, r)
            except Exception:
                pass
            if r.status == "ok":
                break
            ctx.step(f"الگوریتم {algo.number} جواب مطمئنی نداد؛ سراغ نامزد بعدی")

        if res is None:
            res = Result("متوجه منظورتان نشدم.", confidence=0.0, status="no_answer")
        ctx.emit("chosen", number=chosen.number if chosen else None,
                 name=chosen.name if chosen else None,
                 status=res.status, confidence=round(res.confidence, 3), tried=tried)
        return {
            "text": seg, "formal": formal,
            "intent": ctx.q.kind if ctx.q.is_question else "statement",
            "Algorithm": chosen.number if chosen else None,
            "algorithm": chosen.number if chosen else None,
            "algorithm_name": chosen.name if chosen else None,
            "tried": tried, "status": res.status, "confidence": round(res.confidence, 3),
            "response": res.response, "sources": res.sources or ctx.sources, "data": res.data,
            "search": {"queries": ctx.queries, "results_seen": ctx.results_seen,
                       "pages_read": ctx.pages_read, "search_ms": round(ctx.search_ms)},
            "learned": ctx.saved, "trace": ctx.trace, "_res": res,
        }
