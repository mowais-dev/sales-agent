# 05 — Chrome Extension & VICIdial Integration

- **Folder:** `chrome_extension/chrome_extension/`
- **Name:** `Dynamic Solutions SMS (Sales Management System)` v1.2.0 (`manifest_version: 3`)
- **Primary Target:** VICIdial agent web interface (`https://clientv81.tbsdialer.com/agc/vicidial.php#`) and local test simulators (`dialer_test`, `simple_dialer`).

---

## 1. Files & Dual-World Injection (`manifest.json`)

Because Chrome MV3 extensions isolate content script variables from a page's `window.*` functions, this extension injects **two scripts into every frame**:

| File | Execution World & Timing | Purpose |
| :--- | :--- | :--- |
| `bridge_main.js` | `"world": "MAIN"`, `"run_at": "document_start"`, `all_frames: true` | Runs in VICIdial's actual page JS context to invoke native VICIdial functions directly (`dialedcall_send_hangup`, `bothcall_send_hangup`, `CustomerGoneHangup`, `DispoSelectContent_create`, `DispoSelect_submit`, `ShoWTransferMain`, `XferAgentSelectLink`, `mainxfer_send_redirect`). |
| `content.js` | `"world": "ISOLATED"`, `"run_at": "document_idle"`, `all_frames: true` | Monitors live call status image, extracts lead fields across iframes, renders floating HUD, polls `http://127.0.0.1:8765/extension_command` every `80ms`, triggers hangup/dispo/transfer, and captures DOM snapshots. |
| `popup.html` + `popup.js` | Extension Action Popup (`320px` wide) | Shows live `127.0.0.1:8765/status` health badge, **Master ON/OFF Sync Toggle** (`chrome.storage.local.extensionEnabled`), live call state, DOM Snapshot trigger, and manual simulator buttons (`On Call` / `Hangup`). |

### Critical WebPhone Safety Guard
Both `bridge_main.js` and `content.js` check `window.location.href` and **immediately abort** on `viciphone.com` or `viciphone.php` popups to prevent CORS / Private Network console errors, and status polling (`checkStatus` / `pollCommands`) runs **only** on `window === window.top`.

---

## 2. Call Lifecycle Detection & Debouncing (`content.js`)

Polled every **`75ms`** against VICIdial's live call indicator (`img[name="LiveCall"]`, `#LiveCall`, or `img[src*="agc_live_call_"]`, searching nested iframes):

| Image `src` Match | Required Streak | Action |
| :--- | :--- | :--- |
| `agc_live_call_on` | **2 ticks** (`ON_CALL_STREAK_REQUIRED = 2`) | Transitions `lastState = "on_call"`, clears pending dispo flags, scrapes lead data, `POST http://127.0.0.1:8765/call_status { status: "on_call", lead_data }`. |
| `agc_live_call_dead` | **2 ticks** (`DEAD_STREAK_REQUIRED = 2`) | Transitions `lastState = "hangup"`, sends `"hangup"` to Python; after `1.2s` if no dispo is running, auto-submits `pendingDispoCode || "NI"`. |
| `agc_live_call_off` | **16 ticks** + **`4,000ms` grace** (`MIN_CALL_GRACE_PERIOD_MS`) | Prevents transient visual flicker at call start from prematurely ending the call; sends `"hangup"` once sustained. |

Fallback: For local test simulators without VICIdial `LiveCall` images, checks `#call-status` / `.call-status` innerText for `"on call"` / `"connected"` / `"hangup"` / `"idle"`.

### Scraped Lead Fields (`extractLeadData()`)
Searches top document, parent document, and accessible frames for:
- `phone_number` (`#phone_numberDISP`, `[name="phone_number"]`, `#CustNumBox`, etc., stripped to digits/`+`)
- `first_name`, `last_name`, `address1`, `city`, `state`, `province`, `postal_code`, `email`, `vendor_lead_code`, `comments`, `lead_id` (via `<field>DISP` or form inputs).

---

## 3. Command Bridge & Native VICIdial Automation

Python queues actions via `queue_command(action, dispo, closer)` on `127.0.0.1:8765`. Every `80ms`, `content.js` polls `GET /extension_command`, executes once per `cmd.id`, and acknowledges via `POST /extension_command_ack`:

1. **Transfer to Local Closer (`transfer_closer` / `transfer_call` / `dispo === "XFER"`):**
   - Calls `ShoWTransferMain('ON', '', 'YES')` to open the Transfer-Conference panel.
   - Ensures `#XfeRGrouP` dropdown has index `0` (e.g., Closer group) selected and invokes `XferAgentSelectLink()`.
   - Clicks `#LocalCloser a` (or calls `mainxfer_send_redirect('XfeRLOCAL', lastcustchannel, lastcustserverip, '', '', '', 'YES')`).
   - Waits `700–900ms`, then executes two-click **`XFER`** disposition (`DispoSelectContent_create('XFER', 'ADD', 'YES')` + `DispoSelect_submit`).
2. **Hangup & Disposition (`hangup_and_dispo`):**
   - Used for **`NI`** (Not Interested), **`A`** (AMD), **`CALLBK`** (Callback/Referral), **`DAIR`** (Dead Air), **`SALE`**.
   - If `#DispoSelectBox` is hidden, fires `dialedcall_send_hangup('', '', '', '', 'YES')` + `bothcall_send_hangup('YES')` + DOM clicks (`#HangupControl a`, `#HangupBothLines a`, `#CustomerGoneBox Finish`), then polls up to `5s` (`100ms` ticks) for `#DispoSelectBox` to appear, double-clicks the matching dispo link, and clicks `SUBMIT` after `220ms`.
   - A continuous `180ms` watchdog auto-dismisses `#AlertBox` popups (`#alert_button`) and finishes highlighted (`#FFFFCC`) dispo items.

---

## 4. Floating Dialer HUD & Snapshot Diagnostics

Injected at top-right of the top VICIdial frame (`#ds-sms-dialer-hud`):
- **Status Indicator:** `IDLE / READY` (grey) | `🟢 ON CALL` (green) | `SYNC OFF` (paused via popup)
- **Manual Override Buttons:** `📸 Snapshot`, `🛑 Hangup`, `🚫 NI`, `🤖 AMD (A)`, `🔀 Transfer (XFER)`, `💰 Sale`, `📋 Lead`
- **Live DOM Snapshot (`Ctrl+Shift+S` or HUD/Popup button):** Captures full `documentElement.outerHTML`, forms, standalone inputs, buttons/onclicks, images, iframe metadata, and `lead_candidates`, then posts JSON to `http://127.0.0.1:8765/dialer_snapshot` (plus browser blob downloads `dialer_snapshot.html` and `dialer_snapshot.json`) for debugging VICIdial DOM selectors remotely.
