"""Local HTTP long-poll bridge server for Antigravity Brave Bridge."""

import json
import queue
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST = "127.0.0.1"
PORT = 9333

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
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_GET(self) -> None:
        global last_poll_time
        if self.path == "/health":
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
    server.serve_forever()


if __name__ == "__main__":
    main()
