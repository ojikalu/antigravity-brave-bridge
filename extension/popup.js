async function refresh() {
  const el = document.getElementById("status");
  try {
    const res = await chrome.runtime.sendMessage({ type: "status" });
    if (res.connected) {
      el.className = "status ok";
      el.textContent = `Connected (${res.bridgeUrl})`;
    } else {
      el.className = "status wait";
      el.textContent = `Waiting for bridge (${res.lastError || "idle"})`;
    }
  } catch (e) {
    el.className = "status wait";
    el.textContent = "Service worker waking...";
  }
}

document.getElementById("save").addEventListener("click", async () => {
  const input = document.getElementById("token");
  await chrome.storage.local.set({ token: input.value.trim() });
  input.value = "";
  await chrome.runtime.sendMessage({ type: "reconnect" });
  setTimeout(refresh, 800);
});

document.getElementById("reconnect").addEventListener("click", async () => {
  await chrome.runtime.sendMessage({ type: "reconnect" });
  setTimeout(refresh, 300);
});

refresh();
