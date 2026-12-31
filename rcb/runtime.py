# -*- coding: utf-8 -*-
"""The conversational pipeline. Independent of Rubika: it receives ``Incoming`` and sends via a ``Transport``.

    validate -> dedup -> gateway -> identity -> store/insight -> participation -> batching
             -> engine (segments, routing, algorithms) -> output check -> delivery
"""
import asyncio
import logging
import random
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field, replace
from typing import Optional, Protocol

from falithmv import FaLithmV
from falithmv.fa_text import plain
from falithmv.need import is_yours
from falithmv.segmenter import compose

from .batching import Batcher
from .behavior import BehaviorProfiler, StyleLearner, signals
from .config import Settings
from .facts import PersonalFactMemory
from .gateway import Action, Gateway, check_output
from .ids import ChatKind, chat_kind
from .insight import NOT_NAME, VOCATIVE, GroupInsight
from .logs import Redactor, event
from .memory import ChatView, Principal
from .participation import ABOUT_MEMBERS, Participation
from .persona import Voice, detect_tone, informalize
from .profile import NAMES, extract_all
from .projects import UserProjectTracker, read
from .store import Store

log = logging.getLogger("rcb")
BOT = "bot"


@dataclass
class Incoming:
    """One validated text message."""
    chat_id: str
    message_id: str
    sender_id: str
    text: str
    ts: float
    reply_to: str = ""
    # filled by the pipeline
    restricted: bool = False
    learn: bool = True
    notice: str = ""
    direct: bool = True                 # said to the bot by name, as a reply to it, or in private


@dataclass
class Stats:
    counters: dict = field(default_factory=dict)

    def add(self, name, n=1):
        self.counters[name] = self.counters.get(name, 0) + n

class DeliveryFailed(Exception):
    """Sending failed. ``retry`` is False when a second attempt is useless or could duplicate the message."""

    def __init__(self, reason, retry=True):
        super().__init__(reason)
        self.reason, self.retry = reason, retry


class Transport(Protocol):
    async def send(self, chat_id: str, text: str, reply_to: str = "") -> Optional[str]: ...
    async def chat_info(self, chat_id: str) -> dict: ...


class Runtime:
    META_TTL = 6 * 3600
    UNSENT_PAUSE = 20.0                 # seconds until an answer that could not be delivered is tried again

    def __init__(self, settings: Settings, transport: Transport, web=None, redact: Redactor = None, clock=time.time):
        self.s, self.transport, self.clock = settings, transport, clock
        self.redact = redact or Redactor([settings.token, settings.webhook_secret])
        self.engine = FaLithmV(settings.engine, web=web)
        for err in self.engine.load_errors:
            log.error("algorithm not loaded: %s", err)
        self.store = Store(settings.db_path, settings.half_life_days, settings.backup)
        self.insight = GroupInsight(self.store)
        self.gateway = Gateway(settings.max_input_chars, settings.flood_messages, settings.flood_seconds, settings.repeat_limit)
        self.profiler = BehaviorProfiler(self.store, settings.profile_days, settings.profile_half_life, (*settings.profile_preliminary, 1), settings.profile_stable, settings.behavior_weights)
        self.style = StyleLearner(self.store)
        self.voice = Voice(settings.humor, settings.emoji, settings.warmth, settings.seed)
        self.participation = Participation(settings.bot_names, settings.participation, settings.group_cooldown, settings.followup_window)
        self.batcher = Batcher(self._turn, settings.batch_window, settings.batch_max_wait, settings.batch_max_messages)
        self.stats = Stats()
        self._pool = ThreadPoolExecutor(settings.concurrency, thread_name_prefix="turn")
        self._slots = asyncio.Semaphore(settings.concurrency)
        self._meta_tried, self._notified, self._welcomed = {}, {}, {}
        self._tasks, self._unsent = set(), set()
        self._housekeeper = None
        self._stopping = asyncio.Event()

    # ------------------------------------------------------------------ life cycle
    async def start(self):
        """Restores unanswered messages of a previous run and starts housekeeping."""
        self.maintain()
        for row in self.store.inbox_pending():
            msg = Incoming(**row)
            if self.clock() - msg.ts > self.s.max_reply_age:
                self.store.inbox_done(msg.chat_id, [msg.message_id])
                self.stats.add("too_old")
                continue
            self.stats.add("recovered")
            self.batcher.add((msg.chat_id, msg.sender_id), msg)
        self._housekeeper = asyncio.create_task(self._housekeeping())

    async def _housekeeping(self):
        while True:
            await asyncio.sleep(3600)
            try:
                await asyncio.to_thread(self.maintain)
            except Exception as e:
                event(log, logging.ERROR, "maintenance_failed", error=type(e).__name__)

    def maintain(self):
        self.store.maintain(self.clock(), self.s.history_messages, self.s.history_days, self.s.max_memories)
        self.engine.db.prune(self.s.engine.max_chunks, self.s.engine.cache_ttl_days)
        self.store.backup()

    async def stop(self):
        """Finishes the turns that are already waiting, then closes everything."""
        self._stopping.set()
        if self._housekeeper:
            self._housekeeper.cancel()
        optional = [*self._tasks, *self._unsent]            # metadata lookups; what is unsent stays in the inbox for the next start
        for task in optional:
            task.cancel()
        await asyncio.gather(*optional, return_exceptions=True)
        await self.batcher.drain()
        self._pool.shutdown(wait=True)
        self.engine.close()
        self.store.close()

    # ------------------------------------------------------------------ incoming updates
    async def on_message(self, raw: Incoming) -> None:
        """Everything here is fast: it must never delay the receiving loop."""
        kind = chat_kind(raw.chat_id)
        if kind not in (ChatKind.GROUP, ChatKind.PRIVATE) or not raw.message_id or not raw.sender_id:
            return self.stats.add("ignored")                 # channels, malformed updates
        now = self.clock()
        if not self.store.first_time(f"{raw.chat_id}:{raw.message_id}", now):
            return self.stats.add("duplicates")
        self.stats.add("messages")

        verdict = self.gateway.inspect(raw.text, raw.sender_id)
        if verdict.findings:
            event(log, logging.INFO, "gateway", action=verdict.action.value, categories=",".join(verdict.categories), risk=verdict.risk)
        self.stats.add("gateway_" + verdict.action.value)

        group = kind is ChatKind.GROUP
        self.store.see_user(raw.sender_id, now, None if group else raw.chat_id)     # observed, never derived
        if group:
            self.store.see_group(raw.chat_id, now)
        self._refresh_metadata(raw.chat_id, raw.sender_id, group, now)
        replied = self.store.message(raw.chat_id, raw.reply_to)
        if verdict.action is Action.REJECT:
            return await self._explain(raw, verdict.notice, group, replied)

        msg = replace(raw, text=verdict.text, restricted=verdict.action is Action.RESTRICT, learn=raw.learn and verdict.learn, notice=verdict.notice)
        if not msg.restricted:                                 # requests for someone else's data are never kept
            self.store.add_message(msg.chat_id, msg.message_id, msg.sender_id, "user", msg.ts, msg.text, msg.reply_to)
        other = replied["sender_id"] if replied and replied["role"] == "user" and replied["sender_id"] != msg.sender_id else ""
        # a question to the bot says what someone wants to know, not what the group talks about
        if group and msg.learn and self.s.learn_groups and not self.participation.names_bot(msg.text):
            found = signals(msg.text, bool(other), replied["text"] if other else "")
            self.insight.observe(msg.chat_id, msg.sender_id, msg.text, msg.ts, other, found)
            if self.s.member_profiles:
                self.profiler.observe(msg.chat_id, msg.sender_id, msg.message_id, msg.text, msg.ts, found)
        if now - msg.ts > self.s.max_reply_age:
            return self.stats.add("too_old")

        key = (msg.chat_id, msg.sender_id)
        if group and not self.batcher.waiting(key):
            d = self.participation.decide(
                msg.chat_id, msg.sender_id, [msg.text], now, reply_to_bot=bool(replied and replied["role"] == BOT),
                reply_to_other=bool(other), vocative_other=self._calls_member(msg), route=lambda: self._route(msg))
            event(log, logging.DEBUG, "participation", respond=d.respond, reason=d.reason)
            if not d.respond:
                self.stats.add("silent")
                if msg.learn and self.s.learn_groups:
                    self._learn_quietly(msg, now)
                return
            msg.direct = d.reason in ("named", "reply_to_bot")
        self.participation.touched(msg.chat_id, msg.sender_id, now)
        self.store.inbox_add(msg.chat_id, msg.message_id, asdict(msg), now)
        self.batcher.add(key, msg)

    async def on_edit(self, raw: Incoming) -> None:
        """An edit replaces the stored text; it changes a waiting turn but never triggers a second answer."""
        verdict = self.gateway.inspect(raw.text)
        old = self.store.message(raw.chat_id, raw.message_id)
        if verdict.action is Action.REJECT:
            self.store.delete_message(raw.chat_id, raw.message_id)
            self.profiler.amend(raw.chat_id, raw.message_id)
            if self.batcher.discard(raw.chat_id, raw.message_id):
                self.store.inbox_done(raw.chat_id, [raw.message_id])
        elif old and old["sender_id"] == raw.sender_id:
            if verdict.action is Action.RESTRICT:
                self.store.delete_message(raw.chat_id, raw.message_id)
            else:
                self.store.edit_message(raw.chat_id, raw.message_id, verdict.text)
            self.profiler.amend(raw.chat_id, raw.message_id, verdict.text if verdict.learn else None)
            pending = self.batcher.replace_text((raw.chat_id, raw.sender_id), raw.message_id, verdict.text)
            if pending:
                pending.restricted, pending.notice = verdict.action is Action.RESTRICT, verdict.notice
                self.store.inbox_edit(raw.chat_id, raw.message_id, asdict(pending))
                self.stats.add("edited_in_time")
        self.stats.add("edits")

    async def on_removed(self, chat_id, message_id) -> None:
        self.store.delete_message(chat_id, message_id)
        self.profiler.amend(chat_id, message_id)
        if self.batcher.discard(chat_id, message_id):
            self.store.inbox_done(chat_id, [message_id])

    async def on_started(self, chat_id, sender_id) -> None:
        """The user pressed Start: the one legitimate moment to learn a private chat_id and profile."""
        if chat_kind(chat_id) is not ChatKind.PRIVATE:
            return
        now = self.clock()
        greeted = now - self._welcomed.get(chat_id, 0) < 30        # StartedBot and «/start» arrive together
        self._welcomed = {c: t for c, t in self._welcomed.items() if now - t < 30} | {chat_id: now}
        if sender_id:
            self.store.see_user(sender_id, now, chat_id)
            await self._load_profile(chat_id, sender_id, now)
        if greeted:
            return
        name = self.store.user(sender_id).get("first_name") if sender_id else None
        await self._send(chat_id, self.voice.say(chat_id, "started", name=name), "")

    async def on_joined(self, chat_id) -> None:
        if chat_kind(chat_id) is ChatKind.GROUP:
            self.store.see_group(chat_id, self.clock())
            await self._load_group(chat_id, self.clock())
            await self._send(chat_id, self.voice.say(chat_id, "joined"), "")

    async def on_left(self, chat_id) -> None:
        if chat_kind(chat_id) is ChatKind.GROUP:
            self.store.see_group(chat_id, self.clock(), active=0)

    # ------------------------------------------------------------------ helpers of the receiving side
    def _calls_member(self, msg) -> bool:
        """«علی جان، ...» / «سارا کجایی» addressed to another member."""
        p = plain(msg.text)
        m = VOCATIVE.match(p)
        name = m and (m.group("n") or m.group("m"))
        if name and name not in NOT_NAME:
            return True
        first = p.split()[0] if p.split() else ""
        if first in NAMES and is_yours(p[len(first):]):          # «سمیرا داری مشقاتو ...»: a member the bot has not met yet
            return True
        if len(first) < 2 or not self.insight.find_member(msg.chat_id, first):
            return False
        return all(intent not in ABOUT_MEMBERS for _, intent, _ in self._route(msg))     # «علی درباره چی حرف می‌زنه؟» is about him

    def _route(self, msg):
        """(kind, intent, has_fact_pattern) per segment, without executing anything."""
        who = ChatView(self.store, self.insight, self.voice, Principal(msg.chat_id, msg.sender_id, True), self.s, now=self.clock())
        out = []
        for ctx, cands in self.engine.preview(msg.text, who):
            intent = cands[0].intent if cands else ""
            if intent == "chitchat" and intent not in ctx.extra["rules"] and ctx.kind == "question":
                intent = ""                                   # nothing but a passing reaction to offer: not worth joining in for
            # nobody asked the bot: a statistical guess is not enough to interrupt people, a matching rule is
            out.append((ctx.kind, intent if intent == "knowledge" or intent in ctx.extra["rules"] else "unsure", bool(ctx.q.pattern)))
        return out

    def _learn_quietly(self, msg, now):
        """Facts people state about themselves in the group, outside a conversation with the bot."""
        who = Principal(msg.chat_id, msg.sender_id, True)
        update = read(msg.text)
        if update.new or update.changes:
            UserProjectTracker(self.store, who, self.s.memory_days, now, msg.message_id).apply(update)
        memory = PersonalFactMemory(self.store, who, self.s.memory_days, now, msg.message_id)
        for kind, value, conf in extract_all(msg.text):
            if kind not in ("note", "style", "humor") and memory.remember(kind, value, "statement", conf - 0.15) and kind == "name":
                self.insight.set_alias(msg.chat_id, msg.sender_id, value, now)

    async def _explain(self, msg, notice, group, replied):
        """A rejected message gets one short natural line, at most once a minute per member and only if it was for the bot."""
        self.stats.add("rejected")
        addressed = not group or (replied and replied["role"] == BOT) or self.participation.names_bot(msg.text[:300] if isinstance(msg.text, str) else "")
        key, now = (msg.chat_id, msg.sender_id), self.clock()
        if notice and addressed and now - self._notified.get(key, 0) > 60:
            if len(self._notified) > 5000:
                self._notified.clear()
            self._notified[key] = now
            await self._send(msg.chat_id, self.voice.say(msg.chat_id, notice, "serious"), msg.message_id if group else "")

    # ------------------------------------------------------------------ metadata (graceful: never blocks a reply)
    def _refresh_metadata(self, chat_id, sender_id, group, now):
        row = self.store.group(chat_id) if group else self.store.user(sender_id)
        done = row.get("meta_at" if group else "profile_at") or 0
        if now - done < self.META_TTL or now - self._meta_tried.get(chat_id, 0) < 600:
            return
        if len(self._meta_tried) > 5000:
            self._meta_tried.clear()
        self._meta_tried[chat_id] = now                           # one attempt at a time
        coro = self._load_group(chat_id, now) if group else self._load_profile(chat_id, sender_id, now)
        task = asyncio.get_running_loop().create_task(coro)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def _chat_info(self, chat_id):
        try:
            return await self.transport.chat_info(chat_id) or {}
        except Exception as e:                                    # network, permission, unexpected answer
            self.stats.add("metadata_errors")
            event(log, logging.WARNING, "metadata_unavailable", error=type(e).__name__)
            return {}

    async def _load_group(self, chat_id, now):
        info = await self._chat_info(chat_id)
        if info:
            title = self.gateway.inspect(info.get("title") or "").text[:80]
            self.store.set_group_meta(chat_id, title or None, info.get("username"), info.get("chat_type"), now)

    async def _load_profile(self, chat_id, sender_id, now):
        info = await self._chat_info(chat_id)
        if info:
            name = self.gateway.inspect(info.get("first_name") or "").text[:30]
            self.store.set_user(sender_id, first_name=name or None, profile_at=now)

    # ------------------------------------------------------------------ one conversational turn
    async def _turn(self, key, messages):
        messages = [m for m in messages if m.text]
        if not messages:
            return
        chat_id, sender_id = key
        async with self._slots:
            t0 = time.perf_counter()
            try:
                future = asyncio.get_running_loop().run_in_executor(self._pool, self._think, chat_id, sender_id, messages)
                reply, result = await asyncio.wait_for(future, self.s.response_timeout)
            except asyncio.TimeoutError:
                self.stats.add("timeouts")
                reply, result = self.voice.say(chat_id, "timeout"), {}
            except Exception as e:
                self.stats.add("errors")
                event(log, logging.ERROR, "engine_failure", error=type(e).__name__)
                log.debug("engine traceback", exc_info=True)
                reply, result = self.voice.say(chat_id, "error"), {}
            think = (time.perf_counter() - t0) * 1000
        group = chat_kind(chat_id) is ChatKind.GROUP
        lost = [s["status"] != "ok" or s["data"].get("key") == "clarify" for s in result.get("segments", ())]
        if lost and all(lost) and not any(m.direct for m in messages):
            self.stats.add("silent")                            # it only seemed to be for the bot; «I did not get that» would interrupt
            return self.store.inbox_done(chat_id, [m.message_id for m in messages])
        sent = await self._send(chat_id, reply, messages[-1].message_id if group else "")
        if sent is None:
            return self._try_later(key, messages)           # the inbox keeps the messages too: a restart answers them
        self.store.inbox_done(chat_id, [m.message_id for m in messages])
        now = self.clock()
        if any(s["data"].get("key") == "hush" for s in result.get("segments", ())):
            self.participation.hush(chat_id, now)
        else:
            self.participation.touched(chat_id, sender_id, now)
        if not any(s["data"].get("forgotten") for s in result.get("segments", ())):
            focus = result["focus"].as_dict() if result.get("focus") else {}
            # a subject nobody returned to for a few turns is no longer what «اون» refers to
            renewed = any(s["focus"] for s in result.get("segments", ()))
            age = 0 if renewed else self.store.get_focus(chat_id, sender_id, now, 86400).get("age", 0) + 1
            focus = focus if age < 4 else {}
            pending = next((s["data"]["pending"] for s in result.get("segments", ()) if s["data"].get("pending")), "")
            if result:
                self.store.set_focus(chat_id, sender_id, {"focus": focus, "pending": pending, "age": age}, now)
            if sent:
                self.store.add_message(chat_id, sent, BOT, BOT, now, reply, messages[-1].message_id, {"focus": focus, "said": result.get("said") or {}})
        event(log, logging.INFO, "reply", messages=len(messages), segments=len(result.get("segments", ())),
              algorithms=",".join(str(a) for a in result.get("algorithms_used", ())), status=result.get("status", "failed"),
              think_ms=round(think), delivered=bool(sent))

    def _try_later(self, key, messages):
        """Rubika was unreachable: the turn is taken up again until it is delivered or too old to matter."""
        async def again():
            await asyncio.sleep(self.UNSENT_PAUSE)
            fresh = [m for m in messages if self.clock() - m.ts <= self.s.max_reply_age]
            self.store.inbox_done(key[0], [m.message_id for m in messages if m not in fresh])
            self.stats.add("too_old", len(messages) - len(fresh))
            for m in fresh:
                self.batcher.add(key, m)
            self.stats.add("retried", bool(fresh))
        if not self._stopping.is_set():
            task = asyncio.create_task(again())
            self._unsent.add(task)
            task.add_done_callback(self._unsent.discard)

    def _think(self, chat_id, sender_id, messages):
        """Runs in a worker thread: engine + memory for one batch of messages."""
        group = chat_kind(chat_id) is ChatKind.GROUP
        text = compose([self.participation.strip_name(m.text) for m in messages])
        replied = self.store.message(chat_id, next((m.reply_to for m in reversed(messages) if m.reply_to), ""))
        view = ChatView(self.store, self.insight, self.voice, Principal(chat_id, sender_id, group), self.s,
                        detect_tone(text), self.clock(), replied, upto=min(m.ts for m in messages) - 1e-3, profiler=self.profiler, message_id=messages[-1].message_id)
        if all(m.learn for m in messages) and (self.s.learn_groups or not group):
            self.style.observe(chat_id, sender_id, text, messages[-1].ts)
        result = self.engine.ask(text, view)
        parts = result.get("segments", ())
        if len(messages) == 1 and messages[0].restricted and len(parts) == 1 and not parts[0]["data"].get("refused"):
            # only the gateway knows what «خب بفرستش» or «با چی شروع میشه؟» is after: it is refused, not misunderstood
            result["response"] = view.say("refuse_internal")
            parts[0].update(response=result["response"], status="ok", data={"refused": True, "key": "refuse"})
        reply = informalize(result["response"])
        notice = next((m.notice for m in messages if m.notice), "")
        if notice:
            reply = f"{self.voice.say(chat_id, notice, 'serious')} {reply}"
        return self.finish(reply), result

    def finish(self, text: str) -> str:
        text = check_output(text, self.redact)
        if len(text) > self.s.max_reply_chars:
            cut = text[:self.s.max_reply_chars]
            text = cut[:max(cut.rfind(" "), cut.rfind("\n"), 1)] + "…"
        return text or self.voice.say("", "clarify")

    # ------------------------------------------------------------------ delivery
    async def _send(self, chat_id, text, reply_to):
        """The new message id, "" when Rubika refused the message, None when Rubika stayed unreachable."""
        for attempt in range(self.s.send_attempts):
            try:
                sent = await self.transport.send(chat_id, text, reply_to)
                self.stats.add("sent")
                return sent or f"local-{time.time_ns()}"
            except Exception as e:
                self.stats.add("send_errors")
                event(log, logging.WARNING, "send_failed", error=getattr(e, "reason", type(e).__name__), attempt=attempt + 1)
                if not getattr(e, "retry", True):
                    self.stats.add("refused")
                    return ""
                if self._stopping.is_set():
                    break
                if attempt + 1 < self.s.send_attempts:
                    pause = min(0.5 * 2 ** attempt, 15) * (1 + random.random() * 0.3)
                    try:                                    # shutdown must not wait for a dead network
                        await asyncio.wait_for(self._stopping.wait(), pause)
                    except asyncio.TimeoutError:
                        pass
        self.stats.add("undelivered")
        return None
