const BRIDGE_URL = "http://127.0.0.1:9333";
let polling = false;
let connected = false;
let lastError = null;

const ICONS = {
  connected: {
    16: "icons/connected-16.png",
    48: "icons/connected-48.png",
    128: "icons/connected-128.png",
  },
  disconnected: {
    16: "icons/disconnected-16.png",
    48: "icons/disconnected-48.png",
    128: "icons/disconnected-128.png",
  },
};

async function authHeaders(extra = {}) {
  const { token = "" } = await chrome.storage.local.get("token");
  return { ...extra, "X-Bridge-Token": token };
}

function setConnectionState(isConnected, errMsg = null) {
  connected = isConnected;
  lastError = errMsg;
  chrome.action.setIcon({ path: isConnected ? ICONS.connected : ICONS.disconnected }).catch(() => {});
  chrome.action.setTitle({
    title: isConnected
      ? "Antigravity Brave Bridge (Connected)"
      : `Antigravity Brave Bridge (Disconnected${errMsg ? `: ${errMsg}` : ""})`,
  }).catch(() => {});
}

async function handleCommand(cmd) {
  const { id, action, params = {} } = cmd;
  try {
    let result;
    switch (action) {
      case "list_tabs": {
        const tabs = await chrome.tabs.query({});
        result = tabs.map((t) => ({
          id: t.id,
          windowId: t.windowId,
          active: t.active,
          title: t.title,
          url: t.url,
        }));
        break;
      }
      case "open_tab": {
        const tab = await chrome.tabs.create({
          url: params.url || "about:blank",
          active: params.active !== false,
        });
        result = { id: tab.id, url: tab.url, title: tab.title };
        break;
      }
      case "navigate": {
        const tabId = params.tabId;
        const tab = await chrome.tabs.update(tabId, { url: params.url });
        result = { id: tab.id, url: tab.url, title: tab.title };
        break;
      }
      case "activate_tab": {
        const tab = await chrome.tabs.update(params.tabId, { active: true });
        await chrome.windows.update(tab.windowId, { focused: true });
        result = { id: tab.id, url: tab.url, title: tab.title };
        break;
      }
      case "get_text": {
        const [{ result: textResult }] = await chrome.scripting.executeScript({
          target: { tabId: params.tabId },
          func: (maxLen) => ({
            title: document.title,
            url: location.href,
            text: (document.body?.innerText || "").slice(0, maxLen),
          }),
          args: [params.maxLen || 15000],
        });
        result = textResult;
        break;
      }
      case "eval": {
        const [{ result: evalResult }] = await chrome.scripting.executeScript({
          target: { tabId: params.tabId },
          world: params.world === "MAIN" ? "MAIN" : "ISOLATED",
          func: (code) => {
            // eslint-disable-next-line no-eval
            return (0, eval)(code);
          },
          args: [params.code],
        });
        result = evalResult;
        break;
      }
      case "click": {
        const [{ result: clickResult }] = await chrome.scripting.executeScript({
          target: { tabId: params.tabId },
          func: (selector) => {
            const el = document.querySelector(selector);
            if (!el) return { ok: false, error: `Selector not found: ${selector}` };
            el.scrollIntoView({ block: "center", inline: "center" });
            el.click();
            return { ok: true, tag: el.tagName, text: (el.innerText || "").slice(0, 120) };
          },
          args: [params.selector],
        });
        result = clickResult;
        break;
      }
      case "type": {
        const [{ result: typeResult }] = await chrome.scripting.executeScript({
          target: { tabId: params.tabId },
          func: (selector, text, clear) => {
            const el = document.querySelector(selector);
            if (!el) return { ok: false, error: `Selector not found: ${selector}` };
            el.focus();
            if (clear) el.value = "";
            el.value = (clear ? "" : el.value) + text;
            el.dispatchEvent(new Event("input", { bubbles: true }));
            el.dispatchEvent(new Event("change", { bubbles: true }));
            return { ok: true };
          },
          args: [params.selector, params.text ?? "", params.clear !== false],
        });
        result = typeResult;
        break;
      }
      case "screenshot": {
        const windowId = params.windowId;
        const dataUrl = await chrome.tabs.captureVisibleTab(windowId, { format: "png" });
        result = { dataUrl };
        break;
      }
      default:
        throw new Error(`Unknown action: ${action}`);
    }

    await fetch(`${BRIDGE_URL}/result`, {
      method: "POST",
      headers: await authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ id, ok: true, result }),
    });
  } catch (err) {
    await fetch(`${BRIDGE_URL}/result`, {
      method: "POST",
      headers: await authHeaders({ "Content-Type": "application/json" }),
      body: JSON.stringify({ id, ok: false, error: String(err?.message || err) }),
    }).catch(() => {});
  }
}

async function pollLoop() {
  if (polling) return;
  polling = true;
  try {
    // Quick health check so the icon turns colored immediately on connect
    const healthResp = await fetch(`${BRIDGE_URL}/health`, { method: "GET" });
    if (!healthResp.ok) throw new Error(`HTTP ${healthResp.status}`);
    const { token } = await chrome.storage.local.get("token");
    if (!token) throw new Error("paste the token in this popup");
    setConnectionState(true, null);

    while (true) {
      const resp = await fetch(`${BRIDGE_URL}/poll`, { method: "GET", headers: await authHeaders() });
      if (resp.status === 401) throw new Error("token missing or wrong");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      setConnectionState(true, null);
      const data = await resp.json();
      if (data && data.id) {
        await handleCommand(data);
      }
    }
  } catch (err) {
    setConnectionState(false, String(err?.message || err));
  } finally {
    polling = false;
  }
}

chrome.runtime.onInstalled.addListener(() => {
  chrome.alarms.create("bridge-keepalive", { periodInMinutes: 0.5 });
  pollLoop();
});

chrome.runtime.onStartup.addListener(() => {
  chrome.alarms.create("bridge-keepalive", { periodInMinutes: 0.5 });
  pollLoop();
});

chrome.alarms.onAlarm.addListener((alarm) => {
  if (alarm.name === "bridge-keepalive") {
    pollLoop();
  }
});

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg?.type === "status") {
    sendResponse({ connected, polling, lastError, bridgeUrl: BRIDGE_URL });
    return true;
  }
  if (msg?.type === "reconnect") {
    pollLoop();
    sendResponse({ started: true });
    return true;
  }
});

// Kick off immediately when service worker loads
chrome.alarms.create("bridge-keepalive", { periodInMinutes: 0.5 });
pollLoop();
