"""Debounce: joins a burst of messages of one member into one conversational turn.

One bucket per (chat, member). Order is kept, nothing is dropped, and turns of the same key are
handled strictly one after another while different keys run concurrently.
"""
import asyncio
import logging
import time

log = logging.getLogger("rcb.batching")


class Batcher:
    def __init__(self, handler, window=1.2, max_wait=4.0, max_messages=8, clock=time.monotonic):
        self.handler, self.window, self.max_wait, self.max_messages, self.clock = handler, window, max_wait, max_messages, clock
        self._open = {}            # key -> [messages, first_time, timer task]
        self._tail = {}            # key -> last handler task

    def add(self, key, msg):
        bucket = self._open.get(key)
        if bucket is None:
            bucket = self._open[key] = [[], self.clock(), None]
        bucket[0].append(msg)
        if bucket[2]:
            bucket[2].cancel()
        if len(bucket[0]) >= self.max_messages:
            return self._flush(key)
        # a finished question needs less patience than «سلام» or «یه سوال داشتم»
        window = self.window * (0.4 if msg.text.rstrip().endswith(("؟", "?")) else 1.0)
        delay = max(0.0, min(window, bucket[1] + self.max_wait - self.clock()))
        bucket[2] = asyncio.get_running_loop().create_task(self._later(key, delay))

    async def _later(self, key, delay):
        await asyncio.sleep(delay)
        self._flush(key)

    def _flush(self, key):
        bucket = self._open.pop(key, None)
        if bucket:
            self._tail[key] = asyncio.get_running_loop().create_task(self._run(key, bucket[0], self._tail.get(key)))

    async def _run(self, key, messages, previous):
        if previous:
            await asyncio.wait([previous])
        try:
            await self.handler(key, messages)
        except Exception as e:                       # one broken turn must not stop the next one
            log.error("turn failed: %s", type(e).__name__, exc_info=True)
        finally:
            if self._tail.get(key) is asyncio.current_task():
                del self._tail[key]

    def waiting(self, key) -> bool:
        """Is a turn of this member still collecting messages?"""
        return key in self._open

    def replace_text(self, key, message_id, text):
        """An edit that arrives before the turn started changes the pending message, which is returned."""
        for m in self._open.get(key, [[]])[0]:
            if m.message_id == message_id:
                m.text = text
                return m
        return None

    def discard(self, chat_id, message_id) -> bool:
        for (chat, _), (messages, _, _) in self._open.items():
            for m in messages:
                if chat == chat_id and m.message_id == message_id:
                    messages.remove(m)
                    return True
        return False

    async def drain(self):
        """Handle everything that is still waiting (used on shutdown)."""
        for key, bucket in list(self._open.items()):
            if bucket[2]:
                bucket[2].cancel()
            self._flush(key)
        while self._tail:
            await asyncio.wait(list(self._tail.values()))
