import asyncio
import logging
import json
import time
from typing import List, Optional

from .bot import RubikaBot
from .context import Context, InlineContext
from .enums import UpdateEndpointTypeEnum
from .handlers import Handler, InlineHandler
from .models import InlineMessage, Update
from .serialization import to_jsonable
from .storage import OffsetStore
from .file_remove import remove_file
from .tunnel import Tunnel, start_tunnel, wait_until_reachable
from .webhook import WebhookServer, build_routes, webhook_path


def _ensure_logging() -> None:
    """Configure INFO logging once, without overriding user configuration."""
    if not logging.getLogger().handlers:
        logging.basicConfig(
            level=logging.INFO,
            format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
        )


class Application(RubikaBot):

    def __init__(self, token: str, temp_messages_database: bool = False ,timeout: int = 30, base_url: str = "https://botapi.rubika.ir/v3/"):
        _ensure_logging()
        self.temp_messages_database: bool = temp_messages_database
        super().__init__(token, temp_messages_database, timeout, base_url)
        self.handlers: List[Handler] = []
        self.inline_handlers: List[InlineHandler] = []
        self._offset_id = ""
        self._running = False
        self.bot_info = self.get_me()
        self.bot_username: str = self.bot_info.username or "unknown_bot"
        self.offset_store = OffsetStore()
        self._offset_id: str = self.offset_store.load(self.bot_username)
        self.message_database.create_table(
            "message",
            {
                "id": "TEXT",
                "chat_id": "TEXT", 
                "data": "TEXT"
            }
        )

        logging.info(
            "Loaded offset for @%s: %s", self.bot_username, self._offset_id or "(empty)"
        )


    def do_for_messages_database(self,update: Update):

        if update.new_message:
            message = update.new_message
        elif update.updated_message:
            message = update.updated_message
        else:
            if update.removed_message_id:
                self.message_database.remove(
                    "message",{"id": update.removed_message_id,"chat_id":update.chat_id}
                )
                return
            return
        
        self.message_database.set("message",{
            'id': message.message_id,
            'chat_id': update.chat_id,
            'data': json.dumps(to_jsonable(message.data), ensure_ascii=False)
        })
        
    

    def _save_offset(self):
        """offset فعلی رو روی دیسک ذخیره می‌کنه."""
        if self._offset_id:
            self.offset_store.save(self.bot_username, self._offset_id)
    def add_handler(self, handler: Handler):
        self.handlers.append(handler)

    def add_inline_handler(self, handler: InlineHandler):
        self.inline_handlers.append(handler)

    async def _process_update(self, update: Update):
        context = Context(self, update)
        for handler in self.handlers:
            if handler.check(update):
                try:
                    await handler.callback(update, context)
                except Exception as error:
                    logging.error("Error in handler: %s", error, exc_info=True)

    async def _handle_update(self, update: Update):
        message = update.new_message or update.updated_message
        logging.info(
            "Received update type=%s chat=%s message=%s",
            getattr(update.type, "value", update.type),
            update.chat_id,
            message.message_id if message else update.removed_message_id,
        )
        await self._process_update(update)
        self.do_for_messages_database(update)

    async def _process_inline(self, inline_message: InlineMessage):
        logging.info(
            "Inline click chat=%s message=%s sender=%s button=%s",
            inline_message.chat_id,
            inline_message.message_id,
            inline_message.sender_id,
            inline_message.button_id or "-",
        )
        context = InlineContext(self, inline_message)
        for handler in self.inline_handlers:
            if handler.check(inline_message):
                try:
                    result = await handler.callback(inline_message, context)
                except Exception as error:
                    logging.error("Error in inline handler: %s", error, exc_info=True)
                    continue
                if result is not None:
                    return result
        return None

    async def _drain_pending_updates(self, max_rounds: int = 20):
        """Discard old pending updates and keep the latest server offset."""
        logging.info("Draining pending updates...")
        probe_offset = self._offset_id  # از offset ذخیره‌شده شروع کن
        last_offset = self._offset_id

        for _ in range(max_rounds):
            try:
                updates, next_offset = await self.get_updates(
                    offset_id=probe_offset, limit=100
                )

                if not updates:
                    logging.info("No more pending updates. Drain complete.")
                    self._offset_id = next_offset or last_offset
                    self._save_offset()
                    return

                if not next_offset:
                    logging.warning(
                        "Drain stopped because the response did not contain next_offset_id."
                    )
                    self._offset_id = last_offset
                    self._save_offset()
                    return

                last_offset = next_offset
                probe_offset = next_offset
                self._offset_id = next_offset
                self._save_offset()
                logging.info(
                    "Drained %s pending updates, offset=%s", len(updates), last_offset
                )

            except Exception as error:
                logging.error("Error during drain: %s", error, exc_info=True)
                self._offset_id = last_offset
                self._save_offset()
                return

        logging.warning(
            "Drain reached max rounds; there might still be pending updates."
        )
        self._offset_id = last_offset
        self._save_offset()

    def run_polling(self, poll_interval: float = 1.0, drop_pending: bool = True):
        _ensure_logging()
        try:
            asyncio.run(self._run_polling(poll_interval, drop_pending))
        except KeyboardInterrupt:
            self.stop()

    async def _run_polling(self, poll_interval: float = 1.0, drop_pending: bool = True):
        if poll_interval < 0:
            raise ValueError("poll_interval cannot be negative")

        if drop_pending:
            await self._drain_pending_updates()

        self._running = True
        logging.info(
            "Bot @%s started polling from offset=%s",
            self.bot_username,
            self._offset_id or "(empty)",
        )

        while self._running:
            try:
                updates, next_offset = await self.get_updates(
                    offset_id=self._offset_id, limit=100
                )

                for update in updates:
                    await self._process_update(update)
                    self.do_for_messages_database(update)

                if next_offset:
                    self._offset_id = next_offset
                    self._save_offset()

                await asyncio.sleep(poll_interval)

            except Exception as error:
                logging.error("Polling error: %s", error, exc_info=True)
                await asyncio.sleep(5)
            

    def run_free_webhook(
        self,
        host: str = "127.0.0.1",
        port: int = 8787,
        public_url: Optional[str] = None,
        tunnel_mode: str = "auto",
        tunnel_token: Optional[str] = None,
        secret: str = "",
        cloudflared_bin: Optional[str] = None,
        register_endpoints: bool = True,
        register_attempts: int = 6,
        inline_sync: bool = False,
    ):
        """Run the bot in webhook mode, optionally behind a free public tunnel.

        - If ``public_url`` is provided, no tunnel is started and that URL is
          registered with Rubika.
        - Otherwise a free tunnel is opened (``tunnel_mode`` = ``auto``,
          ``quick``/``cloudflare``, ``ssh`` or ``none``).
        - Both ``ReceiveUpdate`` and ``ReceiveInlineMessage`` endpoints are
          registered automatically, so InlineKeypad (glass button) clicks are
          delivered to :class:`InlineHandler` callbacks.

        ``run_webhook`` is an alias for this method.
        """
        _ensure_logging()
        try:
            asyncio.run(
                self._run_webhook(
                    host=host,
                    port=port,
                    public_url=public_url,
                    tunnel_mode=tunnel_mode,
                    tunnel_token=tunnel_token,
                    secret=secret,
                    cloudflared_bin=cloudflared_bin,
                    register_endpoints=register_endpoints,
                    register_attempts=register_attempts,
                    inline_sync=inline_sync,
                )
            )
        except KeyboardInterrupt:
            self.stop()

    run_webhook = run_free_webhook

    def _make_webhook_handlers(self, loop: asyncio.AbstractEventLoop, inline_sync: bool = False):
        def on_update(payload: dict):
            data = payload.get("update", payload) if isinstance(payload, dict) else {}
            if not isinstance(data, dict):
                return None
            update = Update(data, self)
            future = asyncio.run_coroutine_threadsafe(self._handle_update(update), loop)
            future.add_done_callback(self._log_future_error)
            return None

        def on_inline(payload: dict):
            data = (
                payload.get("inline_message", payload)
                if isinstance(payload, dict)
                else {}
            )
            if not isinstance(data, dict):
                return None
            inline_message = InlineMessage(data, self)
            future = asyncio.run_coroutine_threadsafe(
                self._process_inline(inline_message), loop
            )
            if not inline_sync:
                # Answer Rubika immediately, run the handler in the background.
                future.add_done_callback(self._log_future_error)
                return None
            try:
                return future.result(timeout=30)
            except Exception as error:  # noqa: BLE001 - never break the webhook
                logging.error("Inline handler error: %s", error, exc_info=True)
                return None

        return on_update, on_inline

    @staticmethod
    def _log_future_error(future):
        try:
            error = future.exception()
        except Exception:  # noqa: BLE001 - cancelled/failed future
            return
        if error is not None:
            logging.error("Webhook update handler failed: %s", error, exc_info=error)

    async def _register_webhook_endpoints(
        self, base_url: str, secret: str = "", attempts: int = 6
    ):
        endpoints = (
            ("update", UpdateEndpointTypeEnum.ReceiveUpdate),
            ("inline", UpdateEndpointTypeEnum.ReceiveInlineMessage),
        )
        for kind, endpoint_type in endpoints:
            url = base_url + webhook_path(kind, secret)
            for attempt in range(1, attempts + 1):
                try:
                    result = await self.update_bot_endpoints(url, endpoint_type)
                except Exception as error:  # noqa: BLE001 - report and retry
                    logging.error(
                        "Could not register %s endpoint: %s", endpoint_type.value, error
                    )
                    break

                data = result.get("data") if isinstance(result, dict) else None
                status = (
                    data.get("status")
                    if isinstance(data, dict)
                    else (result.get("status") if isinstance(result, dict) else None)
                )
                if status == "Done":
                    logging.info(
                        "Registered %s -> %s", endpoint_type.value, url
                    )
                    break

                logging.warning(
                    "Register %s attempt %d/%d not accepted (%s)",
                    endpoint_type.value,
                    attempt,
                    attempts,
                    result,
                )
                await asyncio.sleep(3)
            else:
                logging.error(
                    "Gave up registering %s after %d attempts",
                    endpoint_type.value,
                    attempts,
                )

    async def _run_webhook(
        self,
        host: str = "127.0.0.1",
        port: int = 8787,
        public_url: Optional[str] = None,
        tunnel_mode: str = "auto",
        tunnel_token: Optional[str] = None,
        secret: str = "",
        cloudflared_bin: Optional[str] = None,
        register_endpoints: bool = True,
        register_attempts: int = 6,
        inline_sync: bool = False,
    ):
        loop = asyncio.get_running_loop()
        on_update, on_inline = self._make_webhook_handlers(loop, inline_sync=inline_sync)
        routes = build_routes(on_update, on_inline, secret=secret)

        server = WebhookServer((host, port), routes)
        server.start()
        logging.info("Webhook server listening on %s", server.url)

        tunnel: Optional[Tunnel] = None
        base_url = (public_url or "").rstrip("/")
        is_token_mode = (tunnel_mode or "").strip().lower() == "token"
        has_tunnel = (not base_url) or is_token_mode

        async def start_and_register() -> None:
            nonlocal tunnel, base_url
            if tunnel is not None:
                tunnel.stop()
                tunnel = None
            started = await asyncio.to_thread(
                start_tunnel, tunnel_mode, port, host, cloudflared_bin, tunnel_token
            )
            tunnel = started
            new_base = (tunnel.url or "").rstrip("/") if tunnel else ""
            if is_token_mode and not new_base:
                new_base = (public_url or "").rstrip("/")
            if new_base:
                base_url = new_base
            if base_url:
                await asyncio.to_thread(wait_until_reachable, base_url + "/health", 90)
            if register_endpoints and base_url:
                await self._register_webhook_endpoints(
                    base_url, secret=secret, attempts=register_attempts
                )
            logging.info(
                "Webhook update URL: %s", base_url + webhook_path("update", secret)
            )
            logging.info(
                "Webhook inline URL: %s", base_url + webhook_path("inline", secret)
            )

        async def refresh_registration() -> None:
            if register_endpoints and base_url:
                await self._register_webhook_endpoints(
                    base_url, secret=secret, attempts=register_attempts
                )

        try:
            if has_tunnel:
                try:
                    await start_and_register()
                except Exception as error:  # noqa: BLE001 - keep serving locally
                    logging.error("Could not start tunnel: %s", error)
                    if not is_token_mode:
                        base_url = ""
            elif base_url:
                try:
                    await refresh_registration()
                except Exception as error:  # noqa: BLE001
                    logging.error("Could not register endpoints: %s", error)
                logging.info(
                    "Webhook update URL: %s", base_url + webhook_path("update", secret)
                )
                logging.info(
                    "Webhook inline URL: %s", base_url + webhook_path("inline", secret)
                )

            if not base_url:
                logging.warning(
                    "No public URL available; Rubika cannot reach this server yet."
                )

            self._running = True
            last_health = time.time()
            logging.info("Webhook self-healer is on")
            while self._running:
                await asyncio.sleep(5)
                if not self._running:
                    break

                if not has_tunnel:
                    # Own proxy / fixed URL: just refresh registration occasionally.
                    if (
                        register_endpoints
                        and base_url
                        and time.time() - last_health >= 1800
                    ):
                        last_health = time.time()
                        try:
                            await refresh_registration()
                            logging.info("Re-registered endpoints for %s", base_url)
                        except Exception as error:  # noqa: BLE001
                            logging.error("Endpoint re-registration failed: %s", error)
                    continue

                need_restart = tunnel is None or not tunnel.is_alive()
                if not need_restart and base_url and time.time() - last_health >= 60:
                    last_health = time.time()
                    reachable = await asyncio.to_thread(
                        wait_until_reachable, base_url + "/health", 10
                    )
                    if not reachable:
                        logging.warning("Tunnel health check failed; restarting")
                        need_restart = True

                if not need_restart:
                    continue

                if tunnel is not None and not tunnel.is_alive():
                    logging.warning("Tunnel process died; restarting")
                try:
                    await start_and_register()
                    last_health = time.time()
                    logging.info("Tunnel restarted and endpoints re-registered")
                except Exception as error:  # noqa: BLE001 - retry on next tick
                    logging.error("Tunnel restart failed: %s", error)
                    tunnel = None
        finally:
            if tunnel is not None:
                tunnel.stop()
            server.stop()

    def stop(self):

        if self.temp_messages_database:
            remove_file(f"{self.database_name}.db")
            
        self._running = False
        logging.info("Bot stopped.")
