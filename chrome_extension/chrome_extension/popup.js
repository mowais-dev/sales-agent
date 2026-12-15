const AGENT_STATUS_URL = "http://127.0.0.1:8765/status";
const AGENT_CALL_URL = "http://127.0.0.1:8765/call_status";

const dot = document.getElementById("agent-dot");
const statusText = document.getElementById("agent-status-text");
const stateDisplay = document.getElementById("state-text");
const masterToggleBtn = document.getElementById("master-toggle-btn");
const toggleTitle = document.getElementById("toggle-status-title");
const toggleDesc = document.getElementById("toggle-status-desc");
const btnSimOnCall = document.getElementById("btn-sim-oncall");
const btnSimHangup = document.getElementById("btn-sim-hangup");
const btnSnapDialer = document.getElementById("btn-snap-dialer");
const snapStatus = document.getElementById("snapshot-status");

let isExtensionEnabled = true;

// Load stored settings
async function loadSettings() {
  if (typeof chrome !== "undefined" && chrome.storage && chrome.storage.local) {
    const data = await chrome.storage.local.get(["extensionEnabled"]);
    isExtensionEnabled = data.extensionEnabled !== false; // default to true
    updateToggleUI(isExtensionEnabled);
  }
}

function updateToggleUI(enabled) {
  if (!masterToggleBtn) return;
  if (enabled) {
    masterToggleBtn.className = "card toggle-card";
    if (toggleTitle) toggleTitle.textContent = "⚡ Sync Active";
    if (toggleDesc) toggleDesc.textContent = "Automated dialer detection active";
  } else {
    masterToggleBtn.className = "card toggle-card disabled";
    if (toggleTitle) toggleTitle.textContent = "🛑 Sync Paused (OFF)";
    if (toggleDesc) toggleDesc.textContent = "AI Agent dormant (Manual dialing mode)";
    if (stateDisplay) {
      stateDisplay.textContent = "🛑 Extension Disabled";
      stateDisplay.className = "state-disabled";
    }
  }
}

// Master Toggle Click Listener
if (masterToggleBtn) {
  masterToggleBtn.addEventListener("click", async () => {
    isExtensionEnabled = !isExtensionEnabled;
    updateToggleUI(isExtensionEnabled);
    if (typeof chrome !== "undefined" && chrome.storage && chrome.storage.local) {
      await chrome.storage.local.set({ extensionEnabled: isExtensionEnabled });
    }
    checkAgentHealth();
  });
}

// Check if Python Sales Agent is running
async function checkAgentHealth() {
  if (!isExtensionEnabled) {
    if (stateDisplay) {
      stateDisplay.textContent = "🛑 Extension Disabled";
      stateDisplay.className = "state-disabled";
    }
  }

  try {
    const res = await fetch(AGENT_STATUS_URL, { cache: "no-store" });
    if (res.ok) {
      const data = await res.json();
      if (dot) dot.className = "dot connected";
      if (statusText) statusText.textContent = "Agent Online";
      if (isExtensionEnabled && stateDisplay) {
        if (data.call_active) {
          stateDisplay.textContent = "🟢 ON CALL (Active)";
          stateDisplay.className = "state-on-call";
        } else {
          stateDisplay.textContent = "⚪ Idle / Ready";
          stateDisplay.className = "state-hangup";
        }
      }
      return;
    }
  } catch (err) {
    // Agent offline
  }

  if (dot) dot.className = "dot disconnected";
  if (statusText) statusText.textContent = "Agent Offline";
}

// Trigger Live Snapshot from popup
if (btnSnapDialer) {
  btnSnapDialer.addEventListener("click", async () => {
    if (snapStatus) {
      snapStatus.textContent = "Capturing snapshot from active tab...";
      snapStatus.style.color = "#38bdf8";
    }

    try {
      if (typeof chrome !== "undefined" && chrome.tabs) {
        const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
        if (!tab || !tab.id) {
          if (snapStatus) {
            snapStatus.textContent = "No active dialer tab found.";
            snapStatus.style.color = "#f87171";
          }
          return;
        }

        chrome.tabs.sendMessage(tab.id, { action: "take_snapshot" }, (res) => {
          if (chrome.runtime.lastError) {
            if (snapStatus) {
              snapStatus.textContent = "Make sure you are on the dialer tab and reload it!";
              snapStatus.style.color = "#f87171";
            }
          } else {
            if (snapStatus) {
              snapStatus.textContent = "✅ Snapshot saved to python_app & Downloads!";
              snapStatus.style.color = "#34d399";
            }
          }
        });
      }
    } catch (err) {
      if (snapStatus) {
        snapStatus.textContent = "Error: " + err.message;
        snapStatus.style.color = "#f87171";
      }
    }
  });
}

// Simulate On Call
if (btnSimOnCall) {
  btnSimOnCall.addEventListener("click", async () => {
    try {
      await fetch(AGENT_CALL_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: "on_call", manual: true, timestamp: Date.now() })
      });
      checkAgentHealth();
    } catch (err) {
      alert("Could not reach Python Agent at 127.0.0.1:8765. Make sure local_sales_agent.py is running!");
    }
  });
}

// Simulate Hangup
if (btnSimHangup) {
  btnSimHangup.addEventListener("click", async () => {
    try {
      await fetch(AGENT_CALL_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: "hangup", manual: true, timestamp: Date.now() })
      });
      checkAgentHealth();
    } catch (err) {
      alert("Could not reach Python Agent at 127.0.0.1:8765. Make sure local_sales_agent.py is running!");
    }
  });
}

// Initialize
loadSettings();
checkAgentHealth();
setInterval(checkAgentHealth, 1000);
