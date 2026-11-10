# -*- coding: utf-8 -*-
"""اجرای FaLithmV:
    python main.py                      # گفتگوی تعاملی (خروجی JSON)
    python main.py "سلام پایتخت ایران چیه؟"
    python main.py --serve 8000         # رابط وب:  http://127.0.0.1:8000/
                                         #  POST /ask         {"text": "..."}  -> JSON
                                         #  POST /ask/stream  {"text": "..."}  -> SSE (رویدادِ زنده)
"""
import argparse
import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from falithmv import FaLithmV, Config

WEB = Path(__file__).resolve().parent / "web"
STATIC = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
}


def serve(core, port, host="127.0.0.1", max_ask=4):
    # چند پرسش هم‌زمان اجرا شوند؛ فقط تعدادشان محدود است (نه یکی یکی)
    slots = threading.BoundedSemaphore(max(1, int(max_ask)))

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        # -------------------------------------------------- فایل‌های رابط وب
        def do_GET(self):
            path = urlparse(self.path).path
            if path == "/api/algorithms":
                data = json.dumps([alg.info() for alg in core], ensure_ascii=False).encode("utf-8")
                return self._plain(200, data, "application/json; charset=utf-8")
            name, ctype = STATIC.get(path, (None, None))
            if name is None:
                return self._plain(404, b"not found", "text/plain")
            try:
                data = (WEB / name).read_bytes()
            except OSError:
                return self._plain(404, b"missing ui files", "text/plain")
            return self._plain(200, data, ctype, cache="no-cache")

        def do_HEAD(self):
            path = urlparse(self.path).path
            if path == "/api/algorithms" or path in STATIC:
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8" if path in ("/", "/index.html")
                                 else "application/octet-stream")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
            else:
                self._plain(404, b"", "text/plain")

        # -------------------------------------------------- API
        def do_POST(self):
            path = urlparse(self.path).path
            if path not in ("/ask", "/ask/stream"):
                return self._plain(404, b'{"error":"not found"}', "application/json")
            body = self.rfile.read(int(self.headers.get("Content-Length", 0) or 0))
            try:
                text = json.loads(body.decode("utf-8")).get("text", "")
            except Exception:
                text = body.decode("utf-8", "ignore")
            if not isinstance(text, str):
                text = str(text)
            if path == "/ask":                     # سازگار با قبل: یک JSON کامل
                out = json.dumps(core.ask(text), ensure_ascii=False).encode("utf-8")
                return self._plain(200, out, "application/json; charset=utf-8")
            return self._stream(text)

        # رویدادهای زنده: هر قدمِ هسته همان لحظه به مرورگر می‌رود
        def _stream(self, text):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            dead = {"v": False}

            def send(obj):
                if dead["v"]:
                    return
                try:
                    blob = json.dumps(obj, ensure_ascii=False).encode("utf-8")
                    self.wfile.write(b"data: " + blob + b"\n\n")
                    self.wfile.flush()
                except Exception:
                    dead["v"] = True          # مرورگر رفت؛ محاسبه را بی‌صدا تمام کن

            send({"type": "start", "text": text})
            try:
                with slots:
                    result = core.ask(text, on_step=send)
                send({"type": "result", "data": result})
            except Exception as e:
                send({"type": "error", "message": f"{type(e).__name__}: {e}"})

        # -------------------------------------------------- کمکی‌ها
        def _plain(self, code, data, ctype, cache=None):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            if cache:
                self.send_header("Cache-Control", cache)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Connection", "close")
            self.end_headers()
            self.close_connection = True
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    class Srv(ThreadingHTTPServer):
        daemon_threads = True
        allow_reuse_address = True

    print(f"FaLithmV  ->  http://{host}:{port}/")
    print(f"          POST http://{host}:{port}/ask        (JSON)")
    print(f"          POST http://{host}:{port}/ask/stream (SSE)")
    Srv((host, port), H).serve_forever()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("text", nargs="?")
    ap.add_argument("--db", default=None)
    ap.add_argument("--serve", type=int, default=0)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--max-ask", type=int, default=4, help="چند پرسش هم‌زمان پردازش شود")
    ap.add_argument("--compact", action="store_true", help="فقط پاسخ و شماره‌ی الگوریتم")
    a = ap.parse_args()
    cfg = Config(**({"db_path": a.db} if a.db else {}))
    core = FaLithmV(cfg)
    for e in core.load_errors:
        print("هشدار:", e, file=sys.stderr)

    def show(t):
        r = core.ask(t)
        if a.compact:
            print(f"[Algorithm {r['Algorithm']}] {r['response']}")
        else:
            print(json.dumps(r, ensure_ascii=False, indent=2))

    if a.serve:
        return serve(core, a.serve, a.host, a.max_ask)
    if a.text:
        return show(a.text)
    print(f"FaLithmV آماده است — {len(core)} الگوریتم بار شد. (خروج: Ctrl+C)")
    while True:
        try:
            t = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if t:
            show(t)


if __name__ == "__main__":
    main()
