"""Rubika adapter built on IDKRubika (vendored, unmodified, in ``idk_rubika/``).

IDKRubika facts this file relies on: ``Application`` polls ``getUpdates`` and awaits handlers one by
one, so handlers must return quickly; messages carry a ``sender_id`` but never a name; ``getChat`` is
the only source of titles and profile names; the bot token is part of every request URL.
"""
import asyncio
import logging
import os
import time
from contextlib import contextmanager
from pathlib import Path

import requests

from idk_rubika import Application, EventTypeEnum, UpdateHandler, UpdateTypeEnum, WebhookServer
from idk_rubika.storage import OffsetStore
from idk_rubika.webhook import _Handler as WebhookRequestHandler
from idk_rubika.webhook import build_routes

from falithmv.files import private_dir

from .ids import ChatKind, chat_kind
from .runtime import DeliveryFailed, Incoming, Runtime

log = logging.getLogger("rcb.rubika")
MAX_WEBHOOK_BODY = 1_000_000


class InvalidToken(RuntimeError):
    """Rubika did not recognise the bot token."""


class _NoMessageStore:
    """IDKRubika keeps every raw message in messages.db forever; this bot has its own bounded, sanitized store."""

    def create_table(self, *_):
        pass

    set = remove = create_table

    def get(self, *_):
        return None


@contextmanager
def _working_directory(path: Path):
    """IDKRubika creates its files relative to the current directory while it is constructed."""
    private_dir(path)
    before = os.getcwd()
    os.chdir(path)
    try:
        yield path.resolve()
    finally:
        os.chdir(before)


class RubikaApp(Application):
    def __init__(self, token, data_dir, base_url, timeout=30):
        with _working_directory(Path(data_dir) / "rubika") as folder:
            super().__init__(token, timeout=timeout, base_url=base_url)
            self.message_database.connection.close()
            self.message_database = _NoMessageStore()
            for leftover in folder.glob("messages.db*"):
                leftover.unlink()
            self.offset_store = OffsetStore(str(private_dir(folder / "offsets")))
        if not self.bot_info.bot_id:
            raise InvalidToken("Rubika did not accept RUBIKA_TOKEN")

    async def fresh_chat(self, chat_id) -> dict:
        """``get_chat`` caches forever; titles and names change, so the runtime asks again every few hours."""
        result = await asyncio.to_thread(self._post, "getChat", {"chat_id": chat_id})
        data = result.get("data")
        chat = data.get("chat") if isinstance(data, dict) else None
        return chat if isinstance(chat, dict) else {}


class RubikaTransport:
    """What the runtime may do in Rubika: answer in an observed chat and read chat metadata."""

    def __init__(self, app: RubikaApp):
        self.app = app

    async def send(self, chat_id, text, reply_to=""):
        extra = {"reply_to_message_id": reply_to} if reply_to else {}
        try:
            message = await self.app.send_message(chat_id, text, **extra)
        except requests.exceptions.ReadTimeout as e:
            raise DeliveryFailed("no confirmation", retry=False) from e      # may have arrived; never send twice
        except requests.HTTPError as e:
            code = e.response.status_code if e.response is not None else 0
            raise DeliveryFailed(f"http {code}", retry=code == 429 or code >= 500) from None   # the message holds the token
        except requests.RequestException as e:
            raise DeliveryFailed(type(e).__name__) from None
        if message is None:
            raise DeliveryFailed("rejected by Rubika", retry=False)
        return message.message_id

    async def chat_info(self, chat_id):
        return await self.app.fresh_chat(chat_id)


def to_incoming(chat_id, message):
    """Validated ``Incoming`` or None. ``sender_id`` is taken from the message and nowhere else."""
    if message is None or not isinstance(message.text, str) or not message.text.strip():
        return None
    if getattr(message.sender_type, "value", message.sender_type) == "Bot":
        return None
    if not all(isinstance(v, str) and v for v in (chat_id, message.sender_id)) or not message.message_id:
        return None
    now = time.time()
    try:
        ts = min(float(message.time or now), now)
    except (TypeError, ValueError):
        ts = now
    return Incoming(chat_id=chat_id, message_id=str(message.message_id), sender_id=message.sender_id, text=message.text, ts=ts,
                    reply_to=str(message.reply_to_message_id or ""), learn=message.forwarded_from is None)


class RubikaBridge:
    """Registers one handler per update type and forwards it to the runtime."""

    def __init__(self, app: RubikaApp, runtime: Runtime):
        self.app, self.runtime = app, runtime
        app.add_handler(UpdateHandler(UpdateTypeEnum.NewMessage, self._new))
        app.add_handler(UpdateHandler(UpdateTypeEnum.UpdatedMessage, self._edited))
        app.add_handler(UpdateHandler(UpdateTypeEnum.RemovedMessage, self._removed))
        app.add_handler(UpdateHandler(UpdateTypeEnum.StartedBot, self._started))
        app.add_handler(UpdateHandler(UpdateTypeEnum.EventData, self._event))

    async def _new(self, update, _):
        msg = to_incoming(update.chat_id, update.new_message)
        if msg is None:
            self.runtime.stats.add("ignored")
        elif chat_kind(msg.chat_id) is ChatKind.PRIVATE and msg.text.strip().lower() == "/start":
            await self.runtime.on_started(msg.chat_id, msg.sender_id)
        else:
            await self.runtime.on_message(msg)

    async def _edited(self, update, _):
        msg = to_incoming(update.chat_id, update.updated_message)
        if msg:
            await self.runtime.on_edit(msg)

    async def _removed(self, update, _):
        if update.chat_id and update.removed_message_id:
            await self.runtime.on_removed(update.chat_id, str(update.removed_message_id))

    async def _started(self, update, _):
        await self.runtime.on_started(update.chat_id, "")

    async def _event(self, update, _):
        kind = getattr(update.event_data, "type", None)
        if kind == EventTypeEnum.BotJoined:
            await self.runtime.on_joined(update.chat_id)
        elif kind == EventTypeEnum.BotRemoved:
            await self.runtime.on_left(update.chat_id)

    # ------------------------------------------------------------------ receiving
    async def poll(self, settings):
        await self.runtime.start()
        try:

            # easy fix:

            # from:
            # await self.app._run_polling(settings.poll_interval, settings.drop_pending)
            # to:

            await self.app._run_polling(settings.poll_interval, drop_pending=True)
        finally:
            await self.runtime.stop()

    async def serve_webhook(self, settings):
        """Webhook behind the operator's own HTTPS address. IDKRubika's server lists its (secret) routes on
        ``GET /`` and reads bodies of any size, hence the small hardened request handler below."""
        on_update, on_inline = self.app._make_webhook_handlers(asyncio.get_running_loop())
        server = WebhookServer((settings.webhook_host, settings.webhook_port), build_routes(on_update, on_inline, settings.webhook_secret))
        server.RequestHandlerClass = _HardenedHandler
        await self.runtime.start()
        server.start()
        try:
            await self.app._register_webhook_endpoints(settings.webhook_url.rstrip("/"), settings.webhook_secret)
            await asyncio.Event().wait()
        finally:
            server.stop()
            await self.runtime.stop()


class _HardenedHandler(WebhookRequestHandler):
    timeout = 15

    def do_GET(self):  # noqa: N802 - stdlib naming
        ok = self.path == "/health"
        self._send_json(200 if ok else 404, {"ok": ok})

    def do_POST(self):  # noqa: N802 - stdlib naming
        length = self.headers.get("Content-Length") or ""
        if not length.isdigit() or int(length) > MAX_WEBHOOK_BODY:
            self.close_connection = True
            return self._send_json(413, {"ok": False})
        super().do_POST()
