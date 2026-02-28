const trackerBadge = document.getElementById("tracker-badge");
const armedBadge   = document.getElementById("armed-badge");
const toggleBtn    = document.getElementById("toggle-btn");
const notNetflix   = document.getElementById("not-netflix-msg");

let isNetflixTab = false;
let currentState = { connected: false, armed: false };

function renderState({ connected, armed }) {
  currentState = { connected, armed };

  // Tracker badge
  if (connected) {
    trackerBadge.textContent = "Connected";
    trackerBadge.className = "badge green";
  } else {
    trackerBadge.textContent = "Disconnected";
    trackerBadge.className = "badge grey";
  }

  // Armed badge
  if (armed) {
    armedBadge.textContent = "On";
    armedBadge.className = "badge green";
  } else {
    armedBadge.textContent = "Off";
    armedBadge.className = "badge grey";
  }

  // Toggle button
  if (!isNetflixTab) {
    toggleBtn.textContent = "Open Netflix first";
    toggleBtn.className = "disabled";
  } else if (!connected) {
    toggleBtn.textContent = "Tracker not running";
    toggleBtn.className = "disabled";
  } else if (armed) {
    toggleBtn.textContent = "Disarm";
    toggleBtn.className = "disarm";
  } else {
    toggleBtn.textContent = "Arm";
    toggleBtn.className = "arm";
  }
}

function sendToContent(type) {
  chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
    if (tabs[0]) chrome.tabs.sendMessage(tabs[0].id, { type });
  });
}

toggleBtn.addEventListener("click", () => {
  if (!isNetflixTab || !currentState.connected) return;
  sendToContent(currentState.armed ? "disarm" : "arm");
});

// Poll storage for live updates while popup is open
function pollState() {
  chrome.storage.local.get("watchdog", ({ watchdog }) => {
    renderState(watchdog || { connected: false, armed: false });
  });
}

// Init: check if active tab is Netflix
chrome.tabs.query({ active: true, currentWindow: true }, (tabs) => {
  const url = tabs[0]?.url || "";
  isNetflixTab = url.includes("netflix.com");
  notNetflix.style.display = isNetflixTab ? "none" : "block";
  toggleBtn.style.display  = isNetflixTab ? "block" : "none";
  pollState();
});

// Refresh state every second while popup is open
setInterval(pollState, 1000);
