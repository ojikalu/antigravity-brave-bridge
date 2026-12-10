# Antigravity Brave Bridge

A lightweight Manifest V3 Chrome/Brave extension + zero-dependency Python bridge that lets AI agents (like Antigravity) inspect and control your **live, already-logged-in Brave or Chrome session** over localhost—without `--remote-debugging-port=9222`, without restarting your browser, and without re-logging in.

## Features
- **Works with your normal browser session**: Open Brave/Chrome normally from anywhere; the extension connects automatically.
- **Visual connection indicator**: Toolbar icon turns **blue with a green dot** when connected to the local bridge, and **grayed out** when disconnected.
- **Zero external Python dependencies**: Uses only Python's standard library (`http.server`, `urllib.request`) and automatically bypasses system HTTP/HTTPS proxies for `127.0.0.1:9333`.
- **Supported actions**:
  - `list_tabs` — list all open tabs (`id`, `windowId`, `active`, `title`, `url`)
  - `open_tab` — open a new tab
  - `navigate` — navigate an existing tab
  - `activate_tab` — focus a tab and its window
  - `get_text` — extract `title`, `url`, and `document.body.innerText`
  - `eval` — run JavaScript in a tab (`ISOLATED` or `MAIN` world)
  - `click` — click an element by CSS selector
  - `type` — fill/append text into an input by CSS selector
  - `screenshot` — capture the visible tab as a PNG data URL

## Quick Start

### 1. Load the extension in Brave / Chrome
1. Open `brave://extensions` (or `chrome://extensions`).
2. Enable **Developer mode** (top right).
3. Click **Load unpacked** and select the `extension/` folder.
4. Pin **Antigravity Brave Bridge** to your toolbar to see its live connected/disconnected icon.

### 2. Start the local bridge server
```bash
python bridge_server.py
```
The server listens on `http://127.0.0.1:9333`. The extension will connect automatically (within 30s, or immediately if you click **Reconnect Now** in the popup), turning the toolbar icon blue.

### 3. Send commands via CLI
```bash
python bridge_cli.py health
python bridge_cli.py list_tabs
python bridge_cli.py open_tab --url https://example.com
python bridge_cli.py get_text --tab-id 123456
python bridge_cli.py click --tab-id 123456 --selector "button.submit"
python bridge_cli.py type --tab-id 123456 --selector "input[name='q']" --text "hello"
```

## Security Notes
- The bridge binds strictly to `127.0.0.1:9333` (localhost only).
- Commands require a secret token, created on first start in `~/.brave-bridge-token`. Paste it once into the extension popup; `bridge_cli.py` reads it automatically.
- Requests carrying a web page's `Origin`, or an unexpected `Host`, are refused.
- Only install/run this on your personal machine for local automation you initiate.

## License
MIT
