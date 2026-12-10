"""CLI client for sending commands to Antigravity Brave Bridge."""

import argparse
import json
import urllib.request
from pathlib import Path

BRIDGE_URL = "http://127.0.0.1:9333"
TOKEN_FILE = Path.home() / ".brave-bridge-token"
# Bypass system HTTP_PROXY/HTTPS_PROXY for localhost calls
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def request_json(method: str, path: str, payload: dict | None = None, timeout: float = 35.0) -> dict:
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    if TOKEN_FILE.exists():
        headers["X-Bridge-Token"] = TOKEN_FILE.read_text(encoding="utf-8").strip()
    req = urllib.request.Request(f"{BRIDGE_URL}{path}", data=data, headers=headers, method=method)
    with OPENER.open(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def main() -> None:
    parser = argparse.ArgumentParser(description="Control Brave via Antigravity Brave Bridge")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("health")
    sub.add_parser("list_tabs")

    p_open = sub.add_parser("open_tab")
    p_open.add_argument("--url", required=True)
    p_open.add_argument("--background", action="store_true")

    p_nav = sub.add_parser("navigate")
    p_nav.add_argument("--tab-id", type=int, required=True)
    p_nav.add_argument("--url", required=True)

    p_act = sub.add_parser("activate_tab")
    p_act.add_argument("--tab-id", type=int, required=True)

    p_txt = sub.add_parser("get_text")
    p_txt.add_argument("--tab-id", type=int, required=True)
    p_txt.add_argument("--max-len", type=int, default=15000)

    p_eval = sub.add_parser("eval")
    p_eval.add_argument("--tab-id", type=int, required=True)
    p_eval.add_argument("--code", required=True)
    p_eval.add_argument("--world", choices=["ISOLATED", "MAIN"], default="ISOLATED")

    p_click = sub.add_parser("click")
    p_click.add_argument("--tab-id", type=int, required=True)
    p_click.add_argument("--selector", required=True)

    p_type = sub.add_parser("type")
    p_type.add_argument("--tab-id", type=int, required=True)
    p_type.add_argument("--selector", required=True)
    p_type.add_argument("--text", required=True)
    p_type.add_argument("--append", action="store_true")

    p_ss = sub.add_parser("screenshot")
    p_ss.add_argument("--window-id", type=int)

    args = parser.parse_args()
    if args.cmd == "health":
        print(json.dumps(request_json("GET", "/health"), indent=2))
        return

    params: dict = {}
    if args.cmd == "open_tab":
        params = {"url": args.url, "active": not args.background}
    elif args.cmd == "navigate":
        params = {"tabId": args.tab_id, "url": args.url}
    elif args.cmd == "activate_tab":
        params = {"tabId": args.tab_id}
    elif args.cmd == "get_text":
        params = {"tabId": args.tab_id, "maxLen": args.max_len}
    elif args.cmd == "eval":
        params = {"tabId": args.tab_id, "code": args.code, "world": args.world}
    elif args.cmd == "click":
        params = {"tabId": args.tab_id, "selector": args.selector}
    elif args.cmd == "type":
        params = {"tabId": args.tab_id, "selector": args.selector, "text": args.text, "clear": not args.append}
    elif args.cmd == "screenshot" and args.window_id is not None:
        params = {"windowId": args.window_id}

    res = request_json("POST", "/command", {"action": args.cmd, "params": params})
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()
