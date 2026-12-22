"""A tiny threaded HTTP server used to receive Rubika webhook events."""

import json
import logging
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Callable, Dict, Optional
from urllib.parse import urlparse

from .serialization import to_jsonable

log = logging.getLogger(__name__)

START_TIME = time.time()
STATS = {"received": 0, "handled": 0, "errors": 0}

WebhookCallback = Callable[[dict], Optional[dict]]


def webhook_path(kind: str, secret: str = "") -> str:
    """Build the path for an endpoint kind (``update`` or ``inline``)."""
    secret = (secret or "").strip("/")
    base = f"/webhook/{secret}" if secret else "/webhook"
    return f"{base}/{kind}"


def build_routes(
    update_handler: WebhookCallback,
    inline_handler: WebhookCallback,
    secret: str = "",
    extra_routes: Optional[Dict[str, WebhookCallback]] = None,
) -> Dict[str, WebhookCallback]:
    routes: Dict[str, WebhookCallback] = {
        webhook_path("update", secret): update_handler,
        webhook_path("inline", secret): inline_handler,
    }
    if extra_routes:
        routes.update(extra_routes)
    return routes


class _Handler(BaseHTTPRequestHandler):
    server_version = "IDKRubikaWebhook/1.0"
    protocol_version = "HTTP/1.1"

    def _send_json(self, code: int, payload: Any) -> None:
        data = json.dumps(to_jsonable(payload), ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _read_body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        raw = self.rfile.read(length) if length else b""
        if not raw:
            return {}
        try:
            return json.loads(raw.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {"_raw": raw.decode("utf-8", "replace")}

    def log_message(self, fmt: str, *args) -> None:
        log.debug("%s - %s", self.address_string(), fmt % args)

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        path = urlparse(self.path).path
        if path == "/health":
            self._send_json(
                200,
                {
                    "ok": True,
                    "uptime_seconds": round(time.time() - START_TIME, 1),
                    "stats": dict(STATS),
                },
            )
        elif path == "/":
            self._send_json(
                200,
                {
                    "name": "IDKRubika Webhook",
                    "routes": sorted(self.server.routes.keys()),  # type: ignore[attr-defined]
                    "stats": dict(STATS),
                },
            )
        else:
            self._send_json(404, {"ok": False, "error": "not found"})

    def do_POST(self) -> None:  # noqa: N802 - stdlib naming
        path = urlparse(self.path).path
        body = self._read_body()
        STATS["received"] += 1
        log.info("Webhook POST %s", path)
        log.debug("Webhook body: %s", body)

        handler = self.server.routes.get(path)  # type: ignore[attr-defined]
        if handler is None:
            log.warning("Unknown webhook path: %s", path)
            self._send_json(404, {"ok": False, "error": "unknown path"})
            return

        result = None
        try:
            result = handler(body)
            STATS["handled"] += 1
        except Exception:  # noqa: BLE001 - a webhook must never crash the server
            STATS["errors"] += 1
            log.exception("Error while handling webhook event")

        self._send_json(200, {"ok": True} if result is None else result)


class WebhookServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, routes: Dict[str, WebhookCallback]) -> None:
        self.routes = routes
        self._thread: Optional[threading.Thread] = None
        super().__init__(address, _Handler)

    @property
    def url(self) -> str:
        host, port = self.server_address[:2]
        return f"http://{host}:{port}"

    def start(self) -> "WebhookServer":
        self._thread = threading.Thread(
            target=self.serve_forever, name="rubika-webhook", daemon=True
        )
        self._thread.start()
        return self

    def stop(self) -> None:
        try:
            self.shutdown()
        finally:
            self.server_close()