"""A local HTTP server that speaks the part of the Rubika Bot API used by IDKRubika.

It lets the unmodified library, the adapter and the whole pipeline run over real HTTP without a
token, an account or members. It is a mock: passing against it is not a live Rubika test.
"""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

TOKEN = "MOCKTOKEN0123456789ABCDEFGHIJKLMNOP"


class FakeRubika:
    def __init__(self, chats=None):
        self.chats, self.updates, self.sent, self.calls = chats or {}, [], [], []
        self.fail = []                         # [(method, http status or "drop")] consumed one by one
        self.lock = threading.Lock()
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def do_POST(self):  # noqa: N802 - stdlib naming
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                _, _, token, method = self.path.split("/", 3)
                status, data = outer.handle(token, method, body)
                if status == "drop":
                    self.close_connection = True
                    return self.connection.close()
                raw = json.dumps(data, ensure_ascii=False).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}/v3/"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()

    # ---------------------------------------------------------------- API
    def handle(self, token, method, body):
        with self.lock:
            self.calls.append(method)
            for i, (m, status) in enumerate(self.fail):
                if m == method:
                    del self.fail[i]
                    return status, {"status": "ERROR"}
            if token != TOKEN:
                return 200, {"status": "INVALID_ACCESS"}
            if method == "getMe":
                return 200, {"status": "OK", "data": {"bot": {"bot_id": "b_mock", "username": "falithm_mock_bot", "bot_title": "فالیتم"}}}
            if method == "getUpdates":
                start = int(body.get("offset_id") or 0)
                batch = self.updates[start:start + body.get("limit", 100)]
                return 200, {"status": "OK", "data": {"updates": batch, "next_offset_id": str(start + len(batch))}}
            if method == "getChat":
                chat = self.chats.get(body["chat_id"])
                return (200, {"status": "OK", "data": {"chat": chat}}) if chat else (200, {"status": "INVALID_INPUT"})
            if method == "sendMessage":
                self.sent.append({**body, "at": time.perf_counter()})
                return 200, {"status": "OK", "data": {"message_id": f"s{len(self.sent)}"}}
            return 200, {"status": "OK", "data": {"status": "Done"}}

    # ---------------------------------------------------------------- what members do
    def push(self, update):
        with self.lock:
            self.updates.append(update)

    @staticmethod
    def new_message(chat_id, sender_id, text, message_id, reply_to="", sender_type="User", **extra):
        return {"type": "NewMessage", "chat_id": chat_id,
                "new_message": {"message_id": message_id, "text": text, "time": str(int(time.time())), "is_edited": False,
                                "sender_type": sender_type, "sender_id": sender_id, "reply_to_message_id": reply_to, **extra}}

    def say(self, *args, **kw):
        self.push(self.new_message(*args, **kw))

    def edit(self, chat_id, sender_id, text, message_id):
        u = self.new_message(chat_id, sender_id, text, message_id)
        self.push({"type": "UpdatedMessage", "chat_id": chat_id, "updated_message": {**u["new_message"], "is_edited": True}})
