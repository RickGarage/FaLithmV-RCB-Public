# -*- coding: utf-8 -*-
"""Algorithm(22): پروژه‌های خودِ کاربر — ثبت، به‌روز کردن، پرسیدنِ وضعیت و پاک کردن (rcb/projects.py)"""
import re
from falithmv.base import BaseAlgorithm, Result
from falithmv.fa_text import L, plain, stem, terms
from rcb.projects import STATUS_FA, dumps, focus_id, read, refers_to_it

_MINE = r"پروژه ?(?:هام|های من|م|ام|مون|مو|ی من| من)"
_ASK = re.compile(rf"(?:{_MINE}|پروژه ?(?:م|ام)?)(?![{L}])[^؟]{{0,30}}(?:چه ?خبر|چی|چیا|به کجا|کجا ?(?:رسید|بود)|وضعیت|یادته|یادت|چطور|تا کجا|کدوم)|(?:چه ?خبر|وضعیت|یادته|یادت هست|چی شد|از کدوم|کدوم)[^؟]{{0,12}}{_MINE}|"
                  r"(?:رو|روی) چی (?:داشتم |دارم )?کار (?:میکردم|میکنم)|چی (?:داشتم )?(?:میساختم|مینوشتم)$")
_OF = re.compile(rf"^(?:پروژه ?(?:ی)? (?P<n>[{L}]{{2,15}}) (?:چیه|چی بود|به کجا رسید|چه خبر|چی شد)|(?P<n2>[{L}]{{2,15}}) (?:رو|روی|داره (?:رو|روی)?) ?(?:چی|چه پروژه ?ای) ?(?:کار میکنه|میسازه|داره)?|از پروژه ?(?:ی)? (?P<n3>[{L}]{{2,15}}) چه ?خبر)")
_FORGET = re.compile(rf"^(?:لطفا )?(?:همه ?(?:ی)? )?(?:{_MINE}|پروژه ?(?:ی)? (?P<w>.{{2,40}}?)) (?:رو |را )?(?:فراموش کن|پاک کن|حذف کن|از حافظه ?ت پاک کن)$")


class Projects(BaseAlgorithm):
    number = 22
    name = "projects"
    intent = "projects"
    ceiling = 0.97
    description = "دنبال کردنِ پروژه‌های خودِ کاربر"
    priority = 23

    def match(self, ctx):
        if not ctx.chat or not ctx.plain:
            return 0.0
        if _FORGET.match(ctx.plain) or ctx.kind != "statement" and _ASK.search(ctx.plain):
            return 0.97
        if ctx.chat.is_group:
            m = _OF.match(ctx.plain)
            member = m and ctx.chat.find_member(next(g for g in m.groups() if g))
            if member:
                ctx.extra["owner"] = (member, next(g for g in m.groups() if g))
                return 0.96
        up = read(ctx.segment)
        if not (up.new or up.changes):
            return 0.0
        it = refers_to_it(ctx.segment)
        focus = focus_id(ctx.chat.focus)
        if not (up.explicit or it and focus or up.changes and ctx.kind == "statement" and ctx.chat.projects.find(up.words, open_only=True)):
            return 0.0
        ctx.extra["project"] = (up, focus, it)
        return 0.96

    def run(self, ctx):
        chat, tracker = ctx.chat, ctx.chat.projects
        m = _FORGET.match(ctx.plain)
        if m:
            n = tracker.forget({stem(plain(w)) for w in terms(m.group("w"))} if m.group("w") else None)
            return Result(chat.say("project_deleted" if n else "project_none"), data={"deleted": n})
        if "owner" in ctx.extra:
            member, name = ctx.extra["owner"]
            found = tracker.of_member(member)
            if not found:
                return Result(chat.say("member_fact_none", n=name), 0.4)
            return Result(chat.say("project_member", n=name, x=chat.join([f"روی {p.title} کار می‌کنه" if p.open else f"{p.title} رو {'تموم کرده' if p.current_status == 'completed' else 'گذاشته کنار'}" for p in found[:3]])))
        if "project" not in ctx.extra:
            return self._state(ctx)
        up, focus, it = ctx.extra["project"]
        done = tracker.apply(up, focus, it)
        if not done:
            if up.status == "completed" and up.explicit:
                return Result(chat.say("project_unknown_done"), data={"stored": False})
            if up.changes and up.explicit and not tracker.all():
                return Result(chat.say("project_none"), data={"stored": False})
            return None if not up.new else Result(chat.say("not_storable"), data={"stored": False})
        p, state = done
        data = {"stored": True, "kind": "project", "focus": {"kind": "project", "subject": "", "relation": "", "value": dumps(p)}}
        if state == "new" and not up.status:
            text = chat.say("project_new_tech", x=p.title, t=chat.join(up.technologies)) if up.technologies else chat.say("project_new", x=p.title)
        elif up.status:
            text = chat.say("project_" + up.status, x=p.title)
        elif up.blocker:
            text = chat.say("project_blocked_plain") if up.blocker == "یه مشکل" else chat.say("project_blocked", b=up.blocker)
        elif up.unblocked:
            text = chat.say("project_unblocked")
        elif up.progress:
            text = chat.say("project_progress")
        elif up.milestone:
            text = chat.say("project_milestone", m=up.milestone)
        elif up.technologies:
            text = chat.say("project_tech", x=p.title, t=chat.join(up.technologies))
        else:
            text = chat.say("known" if state == "known" else "project_noted", x=p.title)
        return Result(text, data=data)

    @staticmethod
    def _describe(p):
        """Only what the owner said; the last known state, never a guess about progress."""
        text = f"روی {p.title} کار می‌کردی" if p.open else p.title
        if p.technologies:
            text += f" با {p.technologies}"
        if p.current_status != "active":
            text += f"، {STATUS_FA[p.current_status]}" if p.open else f" {STATUS_FA[p.current_status]}"
        elif p.known_blockers:
            text += "، گیر کرده بودی" + (f" سر {p.known_blockers}" if p.known_blockers != "یه مشکل" else "")
        if p.open and p.last_progress:
            text += f"؛ گفتی {p.last_progress}"
        if p.open and p.next_expected_milestone:
            text += f"، قرارت {p.next_expected_milestone} بود"
        return text

    def _state(self, ctx):
        chat, words = ctx.chat, {stem(plain(w)) for w in terms(ctx.plain)}
        mine = chat.projects.all(5)
        if not mine:
            return Result(chat.say("project_none"), 0.5)
        named = chat.projects.find(words)
        chosen = [named] if named else mine if re.search(r"پروژه ?(?:هام|های)", ctx.plain) else [next((p for p in mine if p.open), mine[0])]
        text = chat.join([self._describe(p) for p in chosen[:3]])
        return Result(chat.say("project_state" if chosen[0].open and len(chosen) == 1 else "project_state_closed", d=text),
                      data={"focus": {"kind": "project", "subject": "", "relation": "", "value": dumps(chosen[0])}})
