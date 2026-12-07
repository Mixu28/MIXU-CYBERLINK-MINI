"""Bounded same-origin HTTP access to the desktop-owned HostEngine."""

from collections import defaultdict, deque
from hmac import compare_digest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import socket
from threading import Event, Lock, Thread

ROOT = Path(__file__).resolve().parents[1]
STATIC = Path(__file__).with_name("static")
GOLD = ROOT / "resources/CYBER-INTRO-GOLD"
PORT = 8765
LOOPBACK = "127.0.0.1"
MAX_BODY = 128
ASSETS = {
    "/": (STATIC / "index.html", "text/html; charset=utf-8"),
    "/ui.css": (STATIC / "ui.css", "text/css; charset=utf-8"),
    "/ui.js": (STATIC / "ui.js", "text/javascript; charset=utf-8"),
    "/scene.js": (STATIC / "scene.js", "text/javascript; charset=utf-8"),
    "/translations.json": (ROOT / "mini_desktop/translations.json", "application/json"),
    "/font.ttf": (GOLD / "fonts/dejavu/DejaVuSansMono.ttf", "font/ttf"),
    "/font-bold.ttf": (GOLD / "fonts/dejavu/DejaVuSansMono-Bold.ttf", "font/ttf"),
    "/logo.png": (GOLD / "reference/assets/icons/mixu-cyberlink-256.png", "image/png"),
    "/scene.json": (STATIC / "gold/scene.json", "application/json"),
    **{f"/gold/{name}.png": (STATIC / f"gold/{name}.png", "image/png")
       for name in ("background", "hero", "eyes", "matrix", "mark", "de", "en", "pl")},
}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
       "font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


class MiniHTTPServer(ThreadingHTTPServer):
    daemon_threads = False
    block_on_close = True
    request_queue_size = 12

    def __init__(self, port, engine, submit, language):
        self.engine, self.submit, self.language = engine, submit, language
        self.token = secrets.token_hex(32)
        self.closed = Event()
        self.sockets, self.guard = set(), Lock()
        self.series_guard = Lock()
        self.series = defaultdict(lambda: deque(maxlen=60))
        self.last_sample = self.session = None
        super().__init__((LOOPBACK, port), Handler)
        self.authority = f"{LOOPBACK}:{self.server_port}"
        self.origin = f"http://{self.authority}"

    def process_request(self, request, address):
        with self.guard:
            if self.closed.is_set() or len(self.sockets) >= 8:
                self.shutdown_request(request)
                return
            self.sockets.add(request)
        request.settimeout(2.0)
        try:
            super().process_request(request, address)
        except Exception:
            with self.guard:
                self.sockets.discard(request)
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            with self.guard:
                self.sockets.discard(request)

    def interrupt_requests(self):
        with self.guard:
            for connection in tuple(self.sockets):
                try:
                    connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

    def state(self):
        with self.series_guard:
            snapshot = self.engine.snapshot()
            sample = snapshot.get("sample") or {}
            session = snapshot["transport"]["session"]
            stamp = snapshot["sample_at"]
            if session != self.session:
                self.series.clear()
                self.session, self.last_sample = session, None
            if stamp and stamp != self.last_sample:
                self.last_sample = stamp
                adapters = (sample.get("wlan") or {}).get("adapters", [])[:32]
                for item in adapters:
                    self.series[item["name"]].append([item.get("rx_bps"), item.get("tx_bps")])
                for name in self.series.keys() - {item["name"] for item in adapters}:
                    del self.series[name]
            return {"snapshot": snapshot, "history": self.engine.history(limit=60),
                    "wifi_history": {name: list(rows) for name, rows in self.series.items()}}


class Handler(BaseHTTPRequestHandler):
    server_version = "MIXU-MINI"
    sys_version = ""

    def log_message(self, *_):
        pass

    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError, TimeoutError):
            pass

    def header(self, name):
        values = self.headers.get_all(name, [])
        return values[0] if len(values) == 1 else None

    def allowed(self):
        if self.header("Host") != self.server.authority:
            self.reject(421, "web_host")
        elif self.requestline.split()[1] != self.path or len(self.path) > 160:
            self.reject(400, "web_request")
        elif self.server.closed.is_set():
            self.reject(503, "web_closing")
        elif self.header("Sec-Fetch-Site") not in (None, "none", "same-origin"):
            self.reject(403, "web_origin")
        else:
            return True
        return False

    def send(self, code, data, content_type, cache=False):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "private, max-age=600" if cache else "no-store")
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Referrer-Policy", "no-referrer")
        self.end_headers()
        self.wfile.write(data)

    def json(self, code, data):
        self.send(code, json.dumps(data, ensure_ascii=False, allow_nan=False).encode(), "application/json; charset=utf-8")

    def reject(self, code, reason):
        self.json(code, {"error": reason})

    def do_GET(self):
        if not self.allowed():
            return
        if self.path == "/api/session":
            self.json(200, {"token": self.server.token, "language": self.server.language})
        elif self.path == "/api/state":
            self.json(200, self.server.state())
        elif self.path in ASSETS:
            path, media = ASSETS[self.path]
            try:
                data = path.read_bytes()
            except OSError:
                self.reject(404, "web_resource")
            else:
                self.send(200, data, media, cache=self.path.startswith("/gold/") or self.path.endswith(".ttf"))
        elif self.path == "/api/host":
            self.reject(405, "web_request")
        else:
            self.reject(404, "web_resource")

    def do_POST(self):
        if not self.allowed():
            return
        if self.path != "/api/host":
            self.reject(404, "web_resource")
            return
        if self.header("Origin") != self.server.origin:
            self.reject(403, "web_origin")
            return
        token = self.header("X-Mini-CSRF") or ""
        if not token.isascii() or not compare_digest(token, self.server.token):
            self.reject(403, "web_csrf")
            return
        if "Transfer-Encoding" in self.headers or self.header("Content-Type") != "application/json":
            self.reject(415, "web_request")
            return
        size = self.header("Content-Length") or ""
        if not size.isascii() or not size.isdecimal():
            self.reject(411, "web_request")
            return
        if len(size) > 3 or int(size) > MAX_BODY:
            self.reject(413, "web_request")
            return
        try:
            body = json.loads(self.rfile.read(int(size)).decode("utf-8"), object_pairs_hook=self.unique)
        except (UnicodeError, ValueError, RecursionError):
            self.reject(400, "web_request")
            return
        if not isinstance(body, dict) or set(body) != {"action"} or body["action"] not in ("start", "stop"):
            self.reject(400, "web_request")
            return
        if self.server.closed.is_set() or not self.server.submit(body["action"]):
            self.reject(409, "web_busy")
            return
        self.json(202, {"accepted": True})

    @staticmethod
    def unique(items):
        result = dict(items)
        if len(items) != len(result):
            raise ValueError("Duplicate JSON member")
        return result


class LocalWeb:
    def __init__(self, engine, submit, port=PORT):
        self.engine, self.submit, self.port = engine, submit, port
        self.server = self.thread = None

    def start(self, language):
        if self.server is None:
            self.server = MiniHTTPServer(self.port, self.engine, self.submit, language)
            self.thread = Thread(target=self.server.serve_forever, kwargs={"poll_interval": .15}, name="mini05-web")
            self.thread.start()
        return self.server.origin

    def seal(self):
        if self.server is not None:
            self.server.closed.set()

    def stop(self):
        if self.server is not None:
            self.seal()
            self.server.shutdown()
            self.server.interrupt_requests()
            self.server.server_close()
            self.thread.join()
            self.server = self.thread = None
        return True
