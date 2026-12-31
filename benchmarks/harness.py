"""Drives the real pipeline (rcb.Runtime) with a simulated messenger, clock and web. Used by tests and benchmarks."""
import asyncio
import tempfile
import time

from falithmv.config import Config
from rcb.config import Settings
from rcb.runtime import DeliveryFailed, Incoming, Runtime

from .fakeweb import FakeWeb


class FakeTransport:
    """Records what would be delivered. ``latency`` and ``failures`` simulate the network."""

    def __init__(self, info=None, latency=0.0, failures=0, retry=True):
        self.out, self.info, self.latency, self.failures, self.retry = [], info or {}, latency, failures, retry
        self.info_calls = []

    async def send(self, chat_id, text, reply_to=""):
        if self.latency:
            await asyncio.sleep(self.latency)
        if self.failures > 0:
            self.failures -= 1
            raise DeliveryFailed("simulated outage", retry=self.retry)
        self.out.append((chat_id, text, reply_to))
        return f"bot{len(self.out)}"

    async def chat_info(self, chat_id):
        self.info_calls.append(chat_id)
        value = self.info.get(chat_id, {})
        if isinstance(value, Exception):
            raise value
        return value


class Clock:
    """Wall clock that tests can move forward."""

    def __init__(self):
        self.offset = 0.0

    def __call__(self):
        return time.time() + self.offset

    def advance(self, **delta):
        self.offset += delta.get("days", 0) * 86400 + delta.get("minutes", 0) * 60 + delta.get("seconds", 0)


def recommend(engine, name="RoyalLand"):
    """What an operator does with ``preference`` in the file of a server. Without it the bot recommends none."""
    for a in engine:
        if a.name == "servers":
            for s in a.servers:
                s.preferred = s.data["name"] == name
            a.default = next((s for s in a.servers if s.preferred), None)


class Sim:
    """``async with Sim() as sim: replies = await sim.say(chat, sender, text)``"""

    def __init__(self, transport=None, web=None, data_dir=None, engine=None, **settings):
        self._tmp = None if data_dir else tempfile.TemporaryDirectory()
        settings = {"batch_window": 0.01, "seed": 7, "group_cooldown": 0.0, "flood_messages": 100000, "repeat_limit": 100000,
                    "backup": False, **settings}
        self.clock, self.transport, self.web = Clock(), transport or FakeTransport(), web or FakeWeb()
        self.runtime = Runtime(Settings(data_dir=data_dir or self._tmp.name, engine=engine or Config(db_path=":memory:"), **settings),
                               self.transport, web=self.web, clock=self.clock)
        self.store, self._n = self.runtime.store, 0
        self.last_id = ""

    async def __aenter__(self):
        await self.runtime.start()
        return self

    async def __aexit__(self, *_):
        await self.runtime.stop()
        if self._tmp:
            self._tmp.cleanup()

    def message(self, chat, sender, text, reply_to="", message_id=None):
        self._n += 1
        self.last_id = message_id or f"m{self._n}"
        return Incoming(chat, self.last_id, sender, text, self.clock(), reply_to)

    async def post(self, chat, sender, text, reply_to="", message_id=None):
        """Delivers one update without waiting for an answer."""
        await self.runtime.on_message(self.message(chat, sender, text, reply_to, message_id))
        return self.last_id

    async def settle(self):
        b = self.runtime.batcher
        while b._open or b._tail or self.runtime._tasks:
            await asyncio.sleep(0.001)

    async def say(self, chat, sender, text, reply_to=""):
        """Delivers one message, waits, and returns the texts sent back to that chat."""
        n = len(self.transport.out)
        await self.post(chat, sender, text, reply_to)
        await self.settle()
        return [t for c, t, _ in self.transport.out[n:] if c == chat]

    async def ask(self, chat, sender, text, reply_to=""):
        return " ".join(await self.say(chat, sender, text, reply_to))

    async def burst(self, chat, sender, texts):
        n = len(self.transport.out)
        for t in texts:
            await self.post(chat, sender, t)
        await self.settle()
        return [t for c, t, _ in self.transport.out[n:] if c == chat]
