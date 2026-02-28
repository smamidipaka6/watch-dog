const WS_URL = "ws://localhost:8765";
const BACKOFF_INITIAL = 1000;   // ms
const BACKOFF_MAX = 30000;      // ms
const BUTTON_ID = "watchdog-btn";

let ws = null;
let armed = false;
let backoffDelay = BACKOFF_INITIAL;
let videoState = "idle"; // "idle" | "playing" | "paused"

// --- State sync ---

function syncState() {
  const connected = ws && ws.readyState === WebSocket.OPEN;
  chrome.storage.local.set({ watchdog: { connected, armed, videoState } });
  updateButton();
}

// --- WebSocket ---

function connect() {
  ws = new WebSocket(WS_URL);

  ws.onopen = () => {
    console.log("[WatchDog] Connected to tracker.");
    backoffDelay = BACKOFF_INITIAL;
    syncState();
  };

  ws.onmessage = ({ data }) => {
    const msg = data.trim();
    if (msg === "pause") {
      const video = document.querySelector("video");
      if (video) video.pause();
      videoState = "paused";
      syncState();
    } else if (msg === "play") {
      const video = document.querySelector("video");
      if (video) video.play();
      videoState = "playing";
      syncState();
    } else if (msg === "armed") {
      armed = true;
      syncState();
    } else if (msg === "disarmed") {
      armed = false;
      syncState();
    }
  };

  ws.onclose = () => {
    console.log(`[WatchDog] Disconnected. Reconnecting in ${backoffDelay}ms...`);
    armed = false;
    videoState = "idle";
    syncState();
    setTimeout(() => {
      backoffDelay = Math.min(backoffDelay * 2, BACKOFF_MAX);
      connect();
    }, backoffDelay);
  };

  ws.onerror = () => ws.close();
}

// --- Message listener (from popup) ---

chrome.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
  if (msg.type === "getState") {
    sendResponse({ connected: ws && ws.readyState === WebSocket.OPEN, armed });
  } else if (msg.type === "arm") {
    send("arm");
  } else if (msg.type === "disarm") {
    send("disarm");
  }
});

function send(msg) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(msg);
  }
}

// --- Button UI ---

function createButton() {
  const btn = document.createElement("button");
  btn.id = BUTTON_ID;
  btn.textContent = "🐶 Arm";
  Object.assign(btn.style, {
    position: "fixed",
    top: "24px",
    right: "24px",
    zIndex: "99999",
    padding: "10px 18px",
    borderRadius: "8px",
    border: "none",
    fontSize: "14px",
    fontWeight: "600",
    cursor: "pointer",
    backgroundColor: "#e50914",
    color: "#fff",
    boxShadow: "0 2px 8px rgba(0,0,0,0.4)",
    transition: "background-color 0.2s",
  });

  btn.addEventListener("click", () => {
    if (!ws || ws.readyState !== WebSocket.OPEN) return;
    if (armed) {
      send("disarm");
    } else {
      send("arm");
    }
  });

  document.body.appendChild(btn);
  return btn;
}

function updateButton() {
  const btn = document.getElementById(BUTTON_ID);
  if (!btn) return;

  const connected = ws && ws.readyState === WebSocket.OPEN;

  if (!connected) {
    btn.textContent = "🐶 Connecting...";
    btn.style.backgroundColor = "#555";
    btn.style.cursor = "not-allowed";
  } else if (armed) {
    btn.textContent = "🟢 Armed";
    btn.style.backgroundColor = "#1db954";
    btn.style.cursor = "pointer";
  } else {
    btn.textContent = "🐶 Arm";
    btn.style.backgroundColor = "#e50914";
    btn.style.cursor = "pointer";
  }
}

function ensureButton() {
  if (!document.getElementById(BUTTON_ID) && document.body) {
    createButton();
    syncState();
  }
}

// --- SPA navigation: re-inject button if removed from DOM ---

const observer = new MutationObserver(() => ensureButton());
observer.observe(document.documentElement, { childList: true, subtree: true });

// --- Init ---

ensureButton();
connect();
