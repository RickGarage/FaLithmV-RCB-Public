# -*- coding: utf-8 -*-
"""The unmodified IDKRubika library + adapter + pipeline against a local mock of the Rubika Bot API."""
import asyncio
import io
import json
import logging
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from benchmarks.fakerubika import TOKEN, FakeRubika
from benchmarks.fakeweb import FakeWeb
from falithmv.config import Config
from rcb.config import Settings
from rcb.logs import setup_logging
from rcb.rubika import InvalidToken, RubikaApp, RubikaBridge, RubikaTransport
from rcb.runtime import Runtime

G, P, ALI, SARA = "g0GROUP000000001", "b0PRIVATE0000001", "u0ALI00000000001", "u0SARA0000000001"


class RubikaTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.api = FakeRubika({G: {"chat_id": G, "chat_type": "Group", "title": "برنامه‌نویس‌ها"},
                               P: {"chat_id": P, "chat_type": "User", "first_name": "علی"}})
        self.dir = tempfile.TemporaryDirectory()
        self.root = logging.getLogger()
        self.saved = self.root.handlers[:], self.root.level
        self.logs = io.StringIO()
        self.redact = setup_logging("DEBUG", False, (TOKEN, "s3cret-webhook-path"), self.logs)
        self.settings = Settings(token=TOKEN, api_base=self.api.base_url, data_dir=self.dir.name, batch_window=0.02, poll_interval=0.02,
                                 drop_pending=False,        # the tests queue messages before the bot starts
                                 seed=7, webhook_secret="s3cret-webhook-path", engine=Config(db_path=":memory:"))

    def tearDown(self):
        self.api.close()
        self.dir.cleanup()
        self.root.handlers[:], self.root.level = self.saved[0], self.saved[1]

    async def start(self, polling=True):
        self.app = await asyncio.to_thread(RubikaApp, TOKEN, self.dir.name, self.api.base_url, 5)
        self.runtime = Runtime(self.settings, RubikaTransport(self.app), web=FakeWeb(), redact=self.redact)
        self.bridge = RubikaBridge(self.app, self.runtime)
        if polling:
            self.task = asyncio.create_task(self.bridge.poll(self.settings))

    async def stop(self):
        self.task.cancel()
        await asyncio.gather(self.task, return_exceptions=True)
        self.app.chat_database.connection.close() if hasattr(self.app, "chat_database") else None

    async def sent(self, n, timeout=6):
        end = time.time() + timeout
        while len(self.api.sent) < n and time.time() < end:
            await asyncio.sleep(0.01)
        self.assertGreaterEqual(len(self.api.sent), n, self.logs.getvalue()[-2000:])
        return self.api.sent

    async def test_group_and_private_messages_are_answered_in_their_own_chat(self):
        self.api.say(G, ALI, "فالیتم پایتخت ژاپن کجاست؟", "1")
        self.api.say(P, ALI, "پایتخت مصر کجاست؟", "2")
        await self.start()
        sent = await self.sent(2)
        await self.stop()
        by_chat = {m["chat_id"]: m for m in sent}
        self.assertIn("توکیو", by_chat[G]["text"])
        self.assertEqual(by_chat[G]["reply_to_message_id"], "1")
        self.assertIn("قاهره", by_chat[P]["text"])
        self.assertNotIn("reply_to_message_id", by_chat[P])

    async def test_ids_come_only_from_what_was_observed(self):
        self.api.say(G, SARA, "فالیتم سلام", "1")
        self.api.say(P, ALI, "سلام", "2")
        await self.start()
        await self.sent(2)
        await asyncio.sleep(0.05)
        sara, ali = self.runtime.store.user(SARA), self.runtime.store.user(ALI)
        title = self.runtime.store.group(G)["title"]
        await self.stop()
        self.assertIsNone(sara["private_chat_id"])
        self.assertEqual((ali["private_chat_id"], ali["first_name"]), (P, "علی"))
        self.assertEqual(title, "برنامه‌نویس‌ها")
        self.assertEqual({m["chat_id"] for m in self.api.sent}, {G, P})

    async def test_bots_channels_media_and_malformed_updates_are_ignored(self):
        self.api.say(G, "b0OTHERBOT", "فالیتم سلام", "1", sender_type="Bot")
        self.api.say("c0CHANNEL0000001", ALI, "فالیتم سلام", "2")
        self.api.push({"type": "NewMessage", "chat_id": G, "new_message": {"message_id": "3", "sender_id": ALI, "sender_type": "User"}})
        self.api.push({"type": "NewMessage", "chat_id": G, "new_message": {"text": "فالیتم سلام", "message_id": "4"}})
        self.api.push({"type": "Unknown", "chat_id": G})
        self.api.push({})
        self.api.say(G, ALI, "فالیتم ۲+۲ چنده؟", "9")
        await self.start()
        await self.sent(1)
        await asyncio.sleep(0.1)
        await self.stop()
        self.assertEqual(len(self.api.sent), 1)

    async def test_messages_sent_while_offline_are_skipped_by_default(self):
        self.assertTrue(Settings().drop_pending)
        self.settings.drop_pending = Settings().drop_pending
        for i in range(3):
            self.api.say(G, ALI, "فالیتم پایتخت ژاپن کجاست؟", f"old{i}")
        await self.start()
        end = time.time() + 6
        while "started polling" not in self.logs.getvalue() and time.time() < end:
            await asyncio.sleep(0.01)
        self.api.say(G, ALI, "فالیتم پایتخت مصر کجاست؟", "new")
        await self.sent(1)
        await asyncio.sleep(0.1)
        await self.stop()
        self.assertEqual([m["reply_to_message_id"] for m in self.api.sent], ["new"])

    async def test_redelivered_update_is_answered_once(self):
        for _ in range(3):
            self.api.say(G, ALI, "فالیتم ۲+۲ چنده؟", "1")
        await self.start()
        await self.sent(1)
        await asyncio.sleep(0.15)
        await self.stop()
        self.assertEqual(len(self.api.sent), 1)

    async def test_edit_changes_a_waiting_message_without_a_second_answer(self):
        self.settings.batch_window = 0.4
        self.api.say(G, ALI, "فالیتم پایتخت ژاپن کجاست؟", "1")
        self.api.edit(G, ALI, "فالیتم پایتخت مصر کجاست؟", "1")
        await self.start()
        await self.sent(1)
        self.api.edit(G, ALI, "فالیتم پایتخت چین کجاست؟", "1")
        await asyncio.sleep(0.6)
        await self.stop()
        self.assertEqual(len(self.api.sent), 1)
        self.assertIn("قاهره", self.api.sent[0]["text"])

    async def test_start_and_joining_a_group(self):
        self.api.push({"type": "StartedBot", "chat_id": P})
        self.api.say(P, ALI, "/start", "1")
        self.api.push({"type": "EventData", "chat_id": G, "event_data": {"type": "BotJoined"}})
        await self.start()
        await self.sent(2)
        await asyncio.sleep(0.1)
        user = self.runtime.store.user(ALI)
        await self.stop()
        self.assertEqual(sorted(m["chat_id"] for m in self.api.sent), [P, G])       # one welcome each
        self.assertEqual(user["private_chat_id"], P)

    async def test_recovers_from_server_errors_and_dropped_connections(self):
        self.api.fail = [("sendMessage", 502), ("sendMessage", "drop"), ("getChat", 500)]
        self.api.say(G, ALI, "فالیتم ۲+۲ چنده؟", "1")
        await self.start()
        await self.sent(1)
        await self.stop()
        self.assertEqual(len(self.api.sent), 1)

    async def test_polling_continues_after_a_failure(self):
        self.api.fail = [("getUpdates", 502)]
        self.api.say(G, ALI, "فالیتم ۲+۲ چنده؟", "1")
        await self.start()
        await self.sent(1, timeout=9)                       # IDKRubika waits five seconds before polling again
        await self.stop()

    async def test_no_token_or_id_reaches_the_log(self):
        self.api.fail = [("sendMessage", 502), ("getUpdates", 500)]
        self.api.say(P, ALI, "فالیتم رمزم اینه: hunter2abc", "1")
        self.api.say(G, ALI, "فالیتم سلام", "2")
        await self.start()
        await self.sent(1, timeout=9)
        await self.stop()
        text = self.logs.getvalue()
        for secret in (TOKEN, P, G, ALI, "hunter2abc"):
            self.assertNotIn(secret, text)
        self.assertGreater(len(text), 200)

    async def test_no_raw_message_archive_is_created(self):
        await self.start()
        await asyncio.sleep(0.05)
        await self.stop()
        self.assertFalse(list(Path(self.dir.name).rglob("messages.db*")))
        self.assertFalse(Path("messages.db").exists())

    async def test_invalid_token_is_reported(self):
        with self.assertRaises(InvalidToken):
            await asyncio.to_thread(RubikaApp, "WRONG", self.dir.name, self.api.base_url, 5)

    async def test_webhook_mode(self):
        await self.start(polling=False)
        self.settings.webhook_port, self.settings.webhook_url = 18787, "https://bot.example"
        self.task = asyncio.create_task(self.bridge.serve_webhook(self.settings))
        base = "http://127.0.0.1:18787"

        def call(path, body=None):
            try:
                with urllib.request.urlopen(urllib.request.Request(base + path, body), timeout=5) as r:
                    return r.status, r.read().decode()
            except urllib.error.HTTPError as e:
                return e.code, e.read().decode()
        await asyncio.sleep(0.3)
        self.assertEqual((await asyncio.to_thread(call, "/health"))[0], 200)
        root = await asyncio.to_thread(call, "/")
        self.assertEqual(root[0], 404)
        self.assertNotIn("webhook", root[1])
        update = {"update": FakeRubika.new_message(G, ALI, "فالیتم ۲+۲ چنده؟", "1")}
        self.assertEqual((await asyncio.to_thread(call, "/webhook/wrong/update", json.dumps(update).encode()))[0], 404)
        with mock.patch("rcb.rubika.MAX_WEBHOOK_BODY", 10):
            self.assertEqual((await asyncio.to_thread(call, "/webhook/s3cret-webhook-path/update", json.dumps(update).encode()))[0], 413)
        self.assertFalse(self.api.sent)
        self.assertEqual((await asyncio.to_thread(call, "/webhook/s3cret-webhook-path/update", json.dumps(update).encode()))[0], 200)
        await self.sent(1)
        await self.stop()
        self.assertIn("updateBotEndpoints", self.api.calls)
        self.assertNotIn("s3cret-webhook-path", self.logs.getvalue())


if __name__ == "__main__":
    unittest.main()
