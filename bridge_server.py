"""Local HTTP long-poll bridge server for Antigravity Brave Bridge."""

import hmac
import json
import queue
import secrets
import threading
import time
import uuid
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "127.0.0.1"
PORT = 9333
# Shared secret, kept outside the repo. The CLI reads it; paste it once into the extension popup.
TOKEN_FILE = Path.home() / ".brave-bridge-token"


def load_token() -> str:
    if TOKEN_FILE.exists():
        token = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if len(token) >= 32:
            return token
    token = secrets.token_urlsafe(32)
    TOKEN_FILE.write_text(token, encoding="utf-8")
    return token


TOKEN = load_token()

cmd_queue: "queue.Queue[dict]" = queue.Queue()
results: dict[str, dict] = {}
result_events: dict[str, threading.Event] = {}
state_lock = threading.Lock()
last_poll_time: float | None = None


class BridgeHandler(BaseHTTPRequestHandler):
    """Handles extension long-polling and local CLI command dispatch."""

    def log_message(self, format: str, *args) -> None:
        return  # Keep stdout clean

    def _send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _local_caller(self) -> bool:
        """Block web pages: they always send their own Origin, and DNS rebinding changes Host."""
        if self.headers.get("Host", "") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
            return False
        origin = self.headers.get("Origin")
        return origin is None or origin.startswith("chrome-extension://")

    def _authorized(self) -> bool:
        if not self._local_caller():
            self._send_json(403, {"ok": False, "error": "Forbidden"})
            return False
        given = self.headers.get("X-Bridge-Token", "")
        if not hmac.compare_digest(given.encode("utf-8"), TOKEN.encode("utf-8")):
            self._send_json(401, {"ok": False, "error": "Missing or wrong token"})
            return False
        return True

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self) -> None:
        origin = self.headers.get("Origin", "")
        if not origin.startswith("chrome-extension://") or not self._local_caller():
            self.send_response(403)
            self.end_headers()
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", origin)
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Bridge-Token")
        self.end_headers()

    def do_GET(self) -> None:
        global last_poll_time
        if self.path == "/health":
            if not self._local_caller():
                self._send_json(403, {"ok": False, "error": "Forbidden"})
                return
            with state_lock:
                age = (time.time() - last_poll_time) if last_poll_time else None
            self._send_json(
                200,
                {
                    "ok": True,
                    "extension_connected": age is not None and age < 25.0,
                    "last_poll_age_sec": round(age, 2) if age is not None else None,
                },
            )
            return

        if self.path == "/poll":
            if not self._authorized():
                return
            with state_lock:
                last_poll_time = time.time()
            try:
                cmd = cmd_queue.get(timeout=20.0)
                self._send_json(200, cmd)
            except queue.Empty:
                self._send_json(200, {})
            return

        self._send_json(404, {"ok": False, "error": "Not found"})

    def do_POST(self) -> None:
        if not self._authorized():
            return

        if self.path == "/result":
            data = self._read_json()
            cmd_id = data.get("id")
            if not cmd_id:
                self._send_json(400, {"ok": False, "error": "Missing id"})
                return
            with state_lock:
                results[cmd_id] = data
                ev = result_events.get(cmd_id)
            if ev:
                ev.set()
            self._send_json(200, {"ok": True})
            return

        if self.path == "/command":
            data = self._read_json()
            action = data.get("action")
            if not action:
                self._send_json(400, {"ok": False, "error": "Missing action"})
                return
            timeout = float(data.get("timeout", 30.0))
            cmd_id = str(uuid.uuid4())
            ev = threading.Event()
            with state_lock:
                result_events[cmd_id] = ev
            cmd_queue.put({"id": cmd_id, "action": action, "params": data.get("params", {})})

            if not ev.wait(timeout=timeout):
                with state_lock:
                    result_events.pop(cmd_id, None)
                    results.pop(cmd_id, None)
                self._send_json(504, {"ok": False, "error": "Timed out waiting for extension"})
                return

            with state_lock:
                result_events.pop(cmd_id, None)
                res = results.pop(cmd_id, {"ok": False, "error": "Missing result"})
            self._send_json(200, res)
            return

        self._send_json(404, {"ok": False, "error": "Not found"})


def main() -> None:
    server = ThreadingHTTPServer((HOST, PORT), BridgeHandler)
    print(f"Antigravity Brave Bridge listening on http://{HOST}:{PORT}", flush=True)
    print(f"Token file (paste its contents into the extension popup once): {TOKEN_FILE}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
