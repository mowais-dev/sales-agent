/**
 * Dynamic Solutions SMS - VICIdial Real Dialer Call Sync & Automation Content Script
 * Tailored specifically for: https://clientv81.tbsdialer.com/agc/vicidial.php#
 */

(() => {
  if (window.__ds_sms_active) return;

  // STRICT GUARD: Only activate on actual VICIdial agent interface or local test dialers
  const currentHref = (window.location.href || "").toLowerCase();
  if (currentHref.includes("viciphone.com") || currentHref.includes("viciphone.php")) {
    return; // Completely ignore standalone webphone popup to prevent CORS / Private Network errors
  }
  const isDialerPage = () => {
    if (currentHref.includes("agc/vicidial.php") || currentHref.includes("dialer_test") || currentHref.includes("simple_dialer")) return true;
    return !!(document.vicidial_form || document.getElementById("HangupControl") || document.getElementById("DispoSelectBox"));
  };
  if (!isDialerPage()) {
    return; // Ignore non-dialer tabs
  }

  window.__ds_sms_active = true;

  const LOCAL_AGENT_ENDPOINT = "http://127.0.0.1:8765/call_status";
  const COMMAND_ENDPOINT = "http://127.0.0.1:8765/extension_command";
  const ACK_ENDPOINT = "http://127.0.0.1:8765/extension_command_ack";
  const SNAPSHOT_ENDPOINT = "http://127.0.0.1:8765/dialer_snapshot";

  let lastState = "hangup";
  let isExecutingDispo = false;
  let isDispoInProgress = false;
  let lastHandledDispoCode = "NI";
  let isPollingCommands = false;
  let lastHandledCmdId = null;
  let isExtensionActive = true;
  let pendingDispoCode = null;

  let callConnectedAt = 0;
  let onCallStreak = 0;
  let deadStreak = 0;
  let offStreak = 0;

  let onCallSyncedToAgent = false;
  let lastOnCallAttemptAt = 0;

  const ON_CALL_STREAK_REQUIRED = 2;
  const DEAD_STREAK_REQUIRED = 2;
  const OFF_STREAK_REQUIRED = 16;
  const MIN_CALL_GRACE_PERIOD_MS = 4000;

  if (typeof chrome !== "undefined" && chrome.storage && chrome.storage.local) {
    chrome.storage.local.get(["extensionEnabled"], (res) => {
      if (res && typeof res.extensionEnabled === "boolean") {
        isExtensionActive = res.extensionEnabled;
        updateHudStatus();
      }
    });

    if (chrome.storage.onChanged) {
      chrome.storage.onChanged.addListener((changes, area) => {
        if (area === "local" && "extensionEnabled" in changes) {
          isExtensionActive = changes.extensionEnabled.newValue !== false;
          if (!isExtensionActive && lastState === "on_call") {
            lastState = "hangup";
            sendEvent("hangup");
          }
          updateHudStatus();
        }
      });
    }
  }

  console.log("[Dynamic Solutions SMS] 🚀 VICIdial Call Controller & Dispo Engine v3 active.");

  // =========================================================================
  // 1. CALL STATUS MONITOR
  // =========================================================================
  function findLiveCallImage(doc = document) {
    let img = doc.querySelector('img[name="LiveCall"]') ||
              doc.querySelector('img#LiveCall') ||
              doc.querySelector('img[alt="Live Call"]');
    if (img) return img;

    img = doc.querySelector('img[src*="agc_live_call_"]');
    if (img) return img;

    try {
      const frames = doc.querySelectorAll("iframe, frame");
      for (let i = 0; i < frames.length; i++) {
        try {
          const frameDoc = frames[i].contentDocument || frames[i].contentWindow?.document;
          if (frameDoc) {
            const fImg = findLiveCallImage(frameDoc);
            if (fImg) return fImg;
          }
        } catch (e) {}
      }
    } catch (e) {}

    return null;
  }

  function checkStatus() {
    if (!isExtensionActive) return;
    if (window !== window.top) return; // CRITICAL: Only the top dialer window monitors call status!

    const liveImg = findLiveCallImage();
    if (liveImg) {
      const src = (liveImg.src || "").toLowerCase();

      if (src.includes("agc_live_call_on")) {
        onCallStreak++;
        deadStreak = 0;
        offStreak = 0;

        if (onCallStreak >= ON_CALL_STREAK_REQUIRED && lastState !== "on_call") {
          lastState = "on_call";
          onCallSyncedToAgent = false;
          callConnectedAt = Date.now();
          isDispoInProgress = false;
          pendingDispoCode = null;
          lastHandledCmdId = null;
          isExecutingDispo = false;
          console.log("[Dynamic Solutions SMS] 🟢 [VICIdial] Verified Live Call (ON) -> Triggering AI Agent!");
          sendEvent("on_call");
          updateHudStatus();
        } else if (lastState === "on_call" && !onCallSyncedToAgent && (Date.now() - lastOnCallAttemptAt) > 1500) {
          sendEvent("on_call");
        }
        return;
      }

      if (src.includes("agc_live_call_dead")) {
        deadStreak++;
        onCallStreak = 0;
        offStreak = 0;

        if (deadStreak >= DEAD_STREAK_REQUIRED && lastState !== "hangup") {
          lastState = "hangup";
          console.log("[Dynamic Solutions SMS] 🔴 [VICIdial] Verified: Call DEAD -> Stopping AI Agent");
          sendEvent("hangup");
          updateHudStatus();

          // Auto-trigger hangup and dispo safety fallback after brief delay
          setTimeout(() => {
            if (lastState === "hangup" && !isExecutingDispo) {
              const dispoToApply = pendingDispoCode || "NI";
              console.log(`[Dynamic Solutions SMS] 🔄 Call DEAD detected -> Auto-finishing with Dispo '${dispoToApply}'...`);
              handleHangupAndDispo(dispoToApply);
            }
          }, 1200);
        }
        return;
      }

      if (src.includes("agc_live_call_off")) {
        offStreak++;
        deadStreak = 0;
        onCallStreak = 0;

        if (lastState === "on_call") {
          const callAge = Date.now() - callConnectedAt;
          if (callAge >= MIN_CALL_GRACE_PERIOD_MS && offStreak >= OFF_STREAK_REQUIRED) {
            lastState = "hangup";
            console.log("[Dynamic Solutions SMS] ⚪ [VICIdial] Sustained 'OFF' -> Call ended");
            sendEvent("hangup");
            updateHudStatus();
          }
        }
        return;
      }
    }

    const el = document.getElementById("call-status") || document.querySelector(".call-status");
    if (el) {
      const text = (el.innerText || el.textContent || "").trim().toLowerCase();
      if (text.includes("on call") || text === "connected") {
        if (lastState !== "on_call") {
          lastState = "on_call";
          callConnectedAt = Date.now();
          sendEvent("on_call");
          updateHudStatus();
        }
      } else if (text.includes("hangup") || text.includes("hang up") || text === "idle") {
        if (lastState !== "hangup") {
          lastState = "hangup";
          sendEvent("hangup");
          updateHudStatus();
        }
      }
    }
  }

  // =========================================================================
  // 2. LEAD DATA EXTRACTION
  // =========================================================================
  function extractLeadFromDocument(doc, lead) {
    if (!doc) return;

    if (!lead["phone_number"]) {
      const phoneCandidates = [
        doc.getElementById("phone_numberDISP"),
        doc.querySelector("#phone_numberDISP"),
        doc.querySelector('[name="phone_number"]'),
        doc.querySelector('[id="phone_number"]'),
        doc.querySelector('[name="phone_number_DISPLAY"]'),
        doc.querySelector('[name="phone"]'),
        doc.querySelector('#CustNumBox')
      ];
      for (const el of phoneCandidates) {
        if (el) {
          const val = (el.value || el.innerText || el.textContent || "").trim();
          if (val && /\d{7,}/.test(val)) {
            lead["phone_number"] = val.replace(/[^\d+]/g, '');
            break;
          }
        }
      }
    }

    const standardFields = [
      "first_name", "last_name", "address1", "city", "state", "province",
      "postal_code", "email", "vendor_lead_code", "comments", "lead_id"
    ];

    standardFields.forEach(field => {
      if (lead[field]) return;

      const dispEl = doc.getElementById(`${field}DISP`) || doc.querySelector(`#${field}DISP`);
      if (dispEl) {
        const val = (dispEl.value || dispEl.innerText || dispEl.textContent || "").trim();
        if (val) {
          lead[field] = val;
          return;
        }
      }

      const inputEl = doc.querySelector(`input[name="${field}"], input[id="${field}"], textarea[name="${field}"]`);
      if (inputEl) {
        const val = (inputEl.value || "").trim();
        if (val) {
          lead[field] = val;
          return;
        }
      }
    });

    try {
      const frames = doc.querySelectorAll("iframe, frame");
      frames.forEach(frame => {
        try {
          const frameDoc = frame.contentDocument || frame.contentWindow?.document;
          if (frameDoc) extractLeadFromDocument(frameDoc, lead);
        } catch (e) {}
      });
    } catch (e) {}
  }

  function extractLeadData() {
    const lead = {};
    extractLeadFromDocument(document, lead);
    if (window.parent && window.parent !== window) {
      try {
        extractLeadFromDocument(window.parent.document, lead);
      } catch (e) {}
    }
    return lead;
  }

  function agentFetchJson(url, options = {}) {
    if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.id && chrome.runtime.sendMessage) {
      return new Promise((resolve, reject) => {
        try {
          chrome.runtime.sendMessage({ type: "agent_fetch", url, options }, (resp) => {
            if (chrome.runtime.lastError) {
              reject(new Error(chrome.runtime.lastError.message));
              return;
            }
            if (!resp || !resp.ok) {
              reject(new Error((resp && resp.error) || `HTTP ${(resp && resp.status) || 0}`));
              return;
            }
            try {
              resolve(resp.text ? JSON.parse(resp.text) : {});
            } catch (e) {
              resolve({});
            }
          });
        } catch (err) {
          reject(err);
        }
      });
    }
    return fetch(url, options).then((res) => {
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.json();
    });
  }

  function sendEvent(status) {
    if (status === "on_call") {
      lastOnCallAttemptAt = Date.now();
    } else if (status === "hangup") {
      onCallSyncedToAgent = false;
    }
    const leadData = (status === "on_call") ? extractLeadData() : {};
    agentFetchJson(LOCAL_AGENT_ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ status: status, source: "vicidial_extension", lead_data: leadData })
    })
      .then(() => {
        if (status === "on_call" && lastState === "on_call") {
          onCallSyncedToAgent = true;
          updateHudStatus();
        }
        console.log(`[Dynamic Solutions SMS] ✅ Sent '${status}' to SarahAgent (127.0.0.1:8765).`);
      })
      .catch((err) => {
        if (status === "on_call") {
          onCallSyncedToAgent = false;
          updateHudStatus();
        }
        console.warn(`[Dynamic Solutions SMS] ⚠️ Failed sending '${status}' to SarahAgent:`, err);
      });
  }

  // =========================================================================
  // =========================================================================
  // 3. BULLETPROOF PRECISION HANGUP & DISPOSITION WITH MAIN WORLD BRIDGE
  // =========================================================================
  function doubleClickElement(el) {
    if (!el) return;
    try {
      el.focus();
      el.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true, view: window }));
      el.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, cancelable: true, view: window }));
      el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, view: window }));
      if (typeof el.click === 'function') el.click();

      setTimeout(() => {
        try {
          el.dispatchEvent(new MouseEvent('mousedown', { bubbles: true, cancelable: true, view: window }));
          el.dispatchEvent(new MouseEvent('mouseup', { bubbles: true, cancelable: true, view: window }));
          el.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true, view: window }));
          el.dispatchEvent(new MouseEvent('dblclick', { bubbles: true, cancelable: true, view: window }));
          if (typeof el.click === 'function') el.click();
        } catch(e) {}
      }, 50);
    } catch (e) {}
  }

  function executeHangup() {
    console.log("[Dynamic Solutions SMS] 🛑 Executing HANGUP on VICIdial...");
    dismissAlertBox();

    // 1. Signal Main World Bridge across all event mechanisms
    try { document.dispatchEvent(new CustomEvent("ds_native_hangup", { bubbles: true })); } catch(e) {}
    try { window.dispatchEvent(new CustomEvent("ds_native_hangup")); } catch(e) {}
    try { window.postMessage({ type: "DS_NATIVE_HANGUP" }, "*"); } catch(e) {}

    // 2. Direct DOM execution via script injection into main page context (instant, no bridge delay)
    try {
      const scr = document.createElement("script");
      scr.textContent = `
        try {
          if (typeof window.dialedcall_send_hangup === 'function') {
            window.dialedcall_send_hangup('', '', '', '', 'YES');
            console.log('[Dynamic Solutions SMS] ✅ Direct dialedcall_send_hangup executed!');
          }
        } catch(e) { console.error(e); }
        try {
          if (typeof window.bothcall_send_hangup === 'function') {
            window.bothcall_send_hangup('YES');
            console.log('[Dynamic Solutions SMS] ✅ Direct bothcall_send_hangup executed!');
          }
        } catch(e) { console.error(e); }
      `;
      (document.head || document.documentElement).appendChild(scr);
      scr.remove();
    } catch(e) {}

    // 2. Precision-target ONLY the actual HangupControl and HangupBothLines buttons
    const hangupSpan = document.getElementById("HangupControl");
    if (hangupSpan) {
      const a = hangupSpan.querySelector("a");
      if (a) {
        console.log("[Dynamic Solutions SMS] 🎯 Clicking HangupControl anchor:", a);
        doubleClickElement(a);
      }
    }
    const bothSpan = document.getElementById("HangupBothLines");
    if (bothSpan) {
      const a = bothSpan.querySelector("a");
      if (a) {
        console.log("[Dynamic Solutions SMS] 🎯 Clicking HangupBothLines anchor:", a);
        doubleClickElement(a);
      }
    }

    // 3. If running inside or containing VICIphone WebPhone, trigger SIP hangup
    if (window.location.hostname.includes("viciphone.com")) {
      const dialBtn = document.getElementById("dial");
      if (dialBtn) {
        console.log("[Dynamic Solutions SMS] 📞 Dropping VICIphone SIP channel...");
        dialBtn.click();
      }
    }

    // Check if CustomerGoneBox is visible and finish it
    const custGoneBox = document.getElementById("CustomerGoneBox");
    if (custGoneBox && custGoneBox.style.visibility !== "hidden") {
      const finishLink = Array.from(custGoneBox.querySelectorAll("a")).find(a => (a.innerText || "").includes("Finish"));
      if (finishLink) doubleClickElement(finishLink);
    }
  }

  function dismissAlertBox() {
    const alertBox = document.getElementById("AlertBox");
    if (alertBox && alertBox.style.visibility !== "hidden") {
      const alertBtn = document.getElementById("alert_button") || document.querySelector('button[name="alert_button"]');
      if (alertBtn) {
        try { alertBtn.click(); } catch(e) {}
      }
    }
  }

  function dismissNoneInSessionBox() {
    if (!isExtensionActive) return;
    const box = document.getElementById("NoneInSessionBox");
    if (!box) return;
    const styleVis = (box.style.visibility || "").toLowerCase();
    const comp = window.getComputedStyle ? window.getComputedStyle(box) : null;
    const isVisible = styleVis !== "hidden" && (!comp || (comp.visibility !== "hidden" && comp.display !== "none"));
    if (!isVisible) return;

    if (!window.__last_none_session_ok || (Date.now() - window.__last_none_session_ok) > 2500) {
      window.__last_none_session_ok = Date.now();
      console.log("[Dynamic Solutions SMS] 🔄 'No one is in your session' detected -> Clicking Call Agent Webphone (NoneInSessionCalL)...");
      const webphoneAnchor =
        box.querySelector('#NoneInSessionLink a') ||
        box.querySelector('a[onclick*="NoneInSessionCalL"]') ||
        Array.from(box.querySelectorAll("a")).find((a) => (a.innerText || a.textContent || "").toLowerCase().includes("call agent webphone")) ||
        box.querySelector('a[onclick*="NoneInSessionOK"]');
      if (webphoneAnchor) {
        try { webphoneAnchor.click(); } catch (e) {}
      }
      try { document.dispatchEvent(new CustomEvent("ds_none_in_session_ok", { bubbles: true })); } catch (e) {}
      try { window.dispatchEvent(new CustomEvent("ds_none_in_session_ok")); } catch (e) {}
      try { window.postMessage({ type: "DS_NONE_IN_SESSION_OK" }, "*"); } catch (e) {}
      showHudToast("📞 Reconnecting Agent WebPhone to session...", "#38bdf8");
    }
  }

  // Continuous Alert, Empty-Session & Dispo Watchdog
  setInterval(() => {
    dismissAlertBox();
    dismissNoneInSessionBox();

    // If Dispo screen is open and already highlighted, submit it
    const dispoBox = document.getElementById("DispoSelectBox");
    if (dispoBox && dispoBox.style.visibility !== "hidden") {
      const allAnchors = Array.from(document.querySelectorAll("#DispoSelectContent a, #DispoSelectBox a, a"));
      const highlightedAnchor = allAnchors.find(a => {
        const oc = a.getAttribute("onclick") || "";
        const parentFont = a.closest("font");
        const hasYellowBg = parentFont && (parentFont.getAttribute("style") || "").includes("#FFFFCC");
        return oc.includes("DispoSelect_submit") && hasYellowBg;
      });

      if (highlightedAnchor) {
        if (!window.__last_dispo_click2 || (Date.now() - window.__last_dispo_click2) > 900) {
          window.__last_dispo_click2 = Date.now();
          console.log("[Dynamic Solutions SMS] 🎯 Watchdog: Submitting highlighted dispo...");
          doubleClickElement(highlightedAnchor);
          window.dispatchEvent(new CustomEvent("ds_native_dispo", { detail: { code: pendingDispoCode || "NI" } }));
        }
      }
    }
  }, 180);

  function selectDisposition(dispoCode) {
    const code = (dispoCode || "NI").toUpperCase().trim();
    pendingDispoCode = code;
    lastHandledDispoCode = code;

    console.log(`[Dynamic Solutions SMS] 🎯 Disposition '${code}': Starting 2-click submission sequence...`);
    showHudToast(`🎯 Dispo '${code}' (Click 1: Select)...`, "#f59e0b");
    dismissAlertBox();

    // Signal Main World Bridge immediately across all event mechanisms
    try { document.dispatchEvent(new CustomEvent("ds_native_dispo", { detail: { code: code }, bubbles: true })); } catch(e) {}
    try { window.dispatchEvent(new CustomEvent("ds_native_dispo", { detail: { code: code } })); } catch(e) {}
    try { window.postMessage({ type: "DS_NATIVE_DISPO", code: code }, "*"); } catch(e) {}

    // Direct DOM execution for Dispo selection
    try {
      const scr = document.createElement("script");
      scr.textContent = `
        try {
          if (document.vicidial_form && document.vicidial_form.DispoSelection) {
            document.vicidial_form.DispoSelection.value = '${code}';
          }
          if (typeof window.DispoSelectContent_create === 'function') {
            window.DispoSelectContent_create('${code}', 'ADD', 'YES');
          }
        } catch(e) {}
      `;
      (document.head || document.documentElement).appendChild(scr);
      scr.remove();
    } catch(e) {}

    let attempts = 0;
    const maxAttempts = 50; // 5 seconds max

    const dispoInterval = setInterval(() => {
      attempts++;
      dismissAlertBox();

      const dispoBox = document.getElementById("DispoSelectBox");
      if (!dispoBox || dispoBox.style.visibility === "hidden") {
        // Re-issue executeHangup every 600ms if dispo screen hasn't appeared yet
        if (attempts % 6 === 0) {
          console.log(`[Dynamic Solutions SMS] ⏳ Waiting for Dispo screen (attempt ${attempts})... Re-issuing executeHangup()!`);
          executeHangup();
        }
        if (attempts >= maxAttempts) {
          clearInterval(dispoInterval);
          isDispoInProgress = false;
        }
        return;
      }

      // Dispo box is OPEN! Find dispo option link
      const allAnchors = Array.from(document.querySelectorAll("#DispoSelectContent a, #DispoSelectBox a, a"));
      const targetAnchor = allAnchors.find(a => {
        const oc = a.getAttribute("onclick") || "";
        const txt = (a.innerText || a.textContent || "").trim();
        return oc.includes(`'${code}'`) || txt.startsWith(`${code} -`) || txt.startsWith(`${code}-`) || txt === code;
      });

      if (targetAnchor) {
        clearInterval(dispoInterval);
        console.log(`[Dynamic Solutions SMS] 🎯 Found Dispo link '${code}', clicking...`, targetAnchor);
        doubleClickElement(targetAnchor);

        // Signal Main World bridge
        window.dispatchEvent(new CustomEvent("ds_native_dispo", { detail: { code: code } }));

        // Fire Click 2 (Submit) after 220ms
        setTimeout(() => {
          dismissAlertBox();
          const submitAnchor = allAnchors.find(a => {
            const txt = (a.innerText || a.textContent || "").trim().toUpperCase();
            const oc = a.getAttribute("onclick") || "";
            return txt === "SUBMIT" || (oc.includes("DispoSelect_submit") && !oc.includes(`'${code}'`));
          });
          if (submitAnchor) {
            console.log("[Dynamic Solutions SMS] 🚀 Firing Click 2 (Submit)...", submitAnchor);
            doubleClickElement(submitAnchor);
          }
          window.dispatchEvent(new CustomEvent("ds_native_dispo", { detail: { code: code } }));
          isDispoInProgress = false;
        }, 220);
      }
    }, 100);
  }

  function handleHangupAndDispo(dispoCode) {
    const code = (dispoCode || "NI").toUpperCase().trim();
    console.log(`[Dynamic Solutions SMS] 🔄 Hangup & Disposition Requested -> Dispo: '${code}'`);

    dismissAlertBox();

    const dispoBox = document.getElementById("DispoSelectBox");
    const isDispoAlreadyOpen = dispoBox && dispoBox.style.visibility !== "hidden";

    if (isDispoAlreadyOpen) {
      console.log("[Dynamic Solutions SMS] 📋 Dispo screen is already open! Selecting immediately...");
      selectDisposition(code);
    } else {
      executeHangup();
      setTimeout(() => {
        selectDisposition(code);
      }, 300);
    }
  }

  function applyTransferComment(commentText) {
    const cleanText = String(commentText || "").trim();
    if (!cleanText) return false;

    const docs = [document];
    try {
      document.querySelectorAll("iframe, frame").forEach((fr) => {
        try {
          if (fr.contentDocument) docs.push(fr.contentDocument);
        } catch (e) {}
      });
    } catch (e) {}

    let updated = false;
    for (const doc of docs) {
      try {
        const commentsEl =
          doc.getElementById("comments") ||
          doc.querySelector('textarea[name="comments"]') ||
          (doc.vicidial_form && doc.vicidial_form.comments);
        if (!commentsEl) continue;

        const prev = String(commentsEl.value || "").trim();
        const nextVal = prev
          ? (prev.includes(cleanText) ? prev : `${prev} | ${cleanText}`)
          : cleanText;

        if (commentsEl.value !== nextVal) {
          commentsEl.value = nextVal;
          try {
            commentsEl.dispatchEvent(new Event("input", { bubbles: true }));
            commentsEl.dispatchEvent(new Event("change", { bubbles: true }));
          } catch (e) {}
        }

        const otherTabEl =
          doc.getElementById("other_tab_comments") ||
          doc.querySelector('input[name="other_tab_comments"]');
        if (otherTabEl) otherTabEl.value = nextVal;

        const dispoCommentsEl =
          doc.getElementById("dispo_comments") ||
          doc.querySelector('textarea[name="dispo_comments"]');
        if (dispoCommentsEl) {
          dispoCommentsEl.value = nextVal;
          try {
            dispoCommentsEl.dispatchEvent(new Event("input", { bubbles: true }));
            dispoCommentsEl.dispatchEvent(new Event("change", { bubbles: true }));
          } catch (e) {}
        }

        updated = true;
        console.log("[Dynamic Solutions SMS] 📝 Populated VICIdial comments:", nextVal);
      } catch (e) {}
    }
    return updated;
  }

  function executeTransferCloser(commentText = "") {
    console.log("[Dynamic Solutions SMS] 🔀 Starting Transfer to Local Closer sequence...");
    showHudToast("🔀 Transferring to Local Closer...", "#38bdf8");
    applyTransferComment(commentText);
    dismissAlertBox();

    // 1. Dispatch custom events to Main World Bridge (and postMessage)
    try { document.dispatchEvent(new CustomEvent("ds_native_transfer_closer", { bubbles: true })); } catch(e) {}
    try { window.dispatchEvent(new CustomEvent("ds_native_transfer_closer")); } catch(e) {}
    try { window.postMessage({ type: "DS_NATIVE_TRANSFER_CLOSER" }, "*"); } catch(e) {}

    // 2. Direct DOM execution via injected script in page context
    try {
      const scr = document.createElement("script");
      scr.textContent = `
        try {
          if (typeof window.ShoWTransferMain === 'function') {
            window.ShoWTransferMain('ON', '', 'YES');
          }
          const sel = document.getElementById('XfeRGrouP');
          if (sel && sel.options && sel.options.length > 0) {
            if (sel.selectedIndex < 0) sel.selectedIndex = 0;
          }
          if (typeof window.XferAgentSelectLink === 'function') {
            window.XferAgentSelectLink();
          }
          setTimeout(() => {
            const lc = document.querySelector('#LocalCloser a');
            if (lc) {
              lc.click();
            } else if (typeof window.mainxfer_send_redirect === 'function') {
              const ch = window.lastcustchannel || '';
              const ip = window.lastcustserverip || '';
              window.mainxfer_send_redirect('XfeRLOCAL', ch, ip, '', '', '', 'YES');
            }
          }, 200);
        } catch(e) {
          console.error('[Dynamic Solutions SMS] Injected transfer error:', e);
        }
      `;
      (document.head || document.documentElement).appendChild(scr);
      scr.remove();
    } catch(e) {}

    // 3. Follow up with Dispo XFER selection
    setTimeout(() => {
      console.log("[Dynamic Solutions SMS] 🎯 Transfer executed -> Selecting Dispo 'XFER'...");
      selectDisposition("XFER");
    }, 900);
  }

    function captureDialerSnapshot() {
    showHudToast("📸 Capturing dialer snapshot...", "#38bdf8");

    try {
      const snapshot = {
        timestamp: new Date().toISOString(),
        url: window.location.href,
        title: document.title,
        userAgent: navigator.userAgent,
        lead_candidates: extractLeadData(),
        outer_html: document.documentElement.outerHTML,
        forms: [],
        standalone_inputs: [],
        buttons: [],
        images: [],
        frames_info: []
      };

      document.querySelectorAll("form").forEach((f, idx) => {
        const formData = {
          index: idx,
          id: f.id || "",
          name: f.name || "",
          action: f.action || "",
          method: f.method || "",
          inputs: []
        };
        f.querySelectorAll("input, select, textarea").forEach(inp => {
          formData.inputs.push({
            tagName: inp.tagName,
            type: inp.type || "",
            id: inp.id || "",
            name: inp.name || "",
            value: inp.value || "",
            placeholder: inp.placeholder || "",
            visible: !!(inp.offsetWidth || inp.offsetHeight || inp.getClientRects().length)
          });
        });
        snapshot.forms.push(formData);
      });

      document.querySelectorAll("input, select, textarea").forEach(inp => {
        if (!inp.closest("form")) {
          snapshot.standalone_inputs.push({
            tagName: inp.tagName,
            type: inp.type || "",
            id: inp.id || "",
            name: inp.name || "",
            value: inp.value || "",
            placeholder: inp.placeholder || ""
          });
        }
      });

      document.querySelectorAll("button, input[type='button'], input[type='submit'], a").forEach(b => {
        const text = (b.innerText || b.textContent || b.value || "").trim();
        const oc = b.getAttribute("onclick") || "";
        const href = b.getAttribute("href") || "";
        const id = b.id || "";
        const name = b.name || "";
        if (text || oc || id || name) {
          snapshot.buttons.push({
            tagName: b.tagName,
            id: id,
            name: name,
            text: text.slice(0, 80),
            onclick: oc.slice(0, 150),
            href: href.slice(0, 120),
            className: b.className || ""
          });
        }
      });

      document.querySelectorAll("img").forEach(img => {
        snapshot.images.push({
          id: img.id || "",
          name: img.name || "",
          alt: img.alt || "",
          src: img.src || "",
          currentSrc: img.currentSrc || "",
          width: img.width,
          height: img.height,
          visible: !!(img.offsetWidth || img.offsetHeight || img.getClientRects().length)
        });
      });

      document.querySelectorAll("iframe, frame").forEach((fr, idx) => {
        const frameInfo = {
          index: idx,
          id: fr.id || "",
          name: fr.name || "",
          src: fr.src || "",
          is_accessible: false
        };
        try {
          const fDoc = fr.contentDocument || fr.contentWindow?.document;
          if (fDoc) {
            frameInfo.is_accessible = true;
            frameInfo.inner_title = fDoc.title || "";
            frameInfo.inputs_count = fDoc.querySelectorAll("input, select, textarea").length;
            frameInfo.buttons_count = fDoc.querySelectorAll("button, a").length;
          }
        } catch (e) {
          frameInfo.error = e.message;
        }
        snapshot.frames_info.push(frameInfo);
      });

      agentFetchJson(SNAPSHOT_ENDPOINT, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(snapshot)
      })
      .then(() => {
        showHudToast("✅ Snapshot Saved! (python_app/dialer_snapshot.html)", "#10b981");
      })
      .catch(() => {
        showHudToast("⚠️ Saved to Downloads", "#f59e0b");
      });

      try {
        downloadBlob(snapshot.outer_html, "dialer_snapshot.html", "text/html");
        downloadBlob(JSON.stringify(snapshot, null, 2), "dialer_snapshot.json", "application/json");
      } catch (e) {}

    } catch (err) {
      showHudToast(`❌ Error: ${err.message}`, "#ef4444");
    }
  }

  function downloadBlob(content, filename, mimeType) {
    const blob = new Blob([content], { type: mimeType });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    setTimeout(() => {
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    }, 1000);
  }

  // =========================================================================
  // 6. FLOATING INTERACTIVE DIALER HUD
  // =========================================================================
  function createFloatingHud() {
    if (window.top !== window.self) return;
    if (document.getElementById("ds-sms-dialer-hud")) return;

    const hud = document.createElement("div");
    hud.id = "ds-sms-dialer-hud";
    hud.style.cssText = `
      position: fixed;
      top: 10px;
      right: 14px;
      z-index: 2147483647;
      display: flex;
      align-items: center;
      gap: 7px;
      background: rgba(11, 17, 32, 0.95);
      border: 1px solid rgba(255, 255, 255, 0.18);
      padding: 6px 12px;
      border-radius: 20px;
      box-shadow: 0 4px 20px rgba(0, 0, 0, 0.55);
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      font-size: 11.5px;
      color: #f8fafc;
      backdrop-filter: blur(8px);
      user-select: none;
      transition: all 0.2s ease;
    `;

    hud.innerHTML = `
      <div style="display:flex; align-items:center; gap:5px; font-weight:700;">
        <span id="ds-hud-dot" style="width:8px; height:8px; border-radius:50%; background:#94a3b8; display:inline-block;"></span>
        <span id="ds-hud-status" style="color:#94a3b8;">IDLE / READY</span>
      </div>
      <div style="height:14px; width:1px; background:rgba(255,255,255,0.2);"></div>
      <button id="ds-hud-btn-snap" title="Take Snapshot (Ctrl+Shift+S)" style="background:rgba(56,189,248,0.15); color:#38bdf8; border:1px solid rgba(56,189,248,0.35); padding:3px 7px; border-radius:10px; font-size:11px; font-weight:600; cursor:pointer;">
        📸 Snapshot
      </button>
      <button id="ds-hud-btn-hangup" title="Finish / Hangup Call" style="background:rgba(239,68,68,0.15); color:#f87171; border:1px solid rgba(239,68,68,0.35); padding:3px 7px; border-radius:10px; font-size:11px; font-weight:600; cursor:pointer;">
        🛑 Hangup
      </button>
      <button id="ds-hud-btn-dispo-ni" title="Select & Submit 'NI - Not Interested'" style="background:rgba(245,158,11,0.15); color:#fbbf24; border:1px solid rgba(245,158,11,0.35); padding:3px 7px; border-radius:10px; font-size:11px; font-weight:600; cursor:pointer;">
        🚫 NI
      </button>
      <button id="ds-hud-btn-dispo-a" title="Select & Submit 'A - Answering Machine'" style="background:rgba(168,85,247,0.15); color:#c084fc; border:1px solid rgba(168,85,247,0.35); padding:3px 7px; border-radius:10px; font-size:11px; font-weight:600; cursor:pointer;">
        🤖 AMD (A)
      </button>
      <button id="ds-hud-btn-transfer" title="Transfer Call to Local Closer & Dispo XFER" style="background:rgba(59,130,246,0.18); color:#60a5fa; border:1px solid rgba(59,130,246,0.45); padding:3px 7px; border-radius:10px; font-size:11px; font-weight:700; cursor:pointer;">
        🔀 Transfer (XFER)
      </button>
      <button id="ds-hud-btn-dispo-sale" title="Select & Submit 'SALE - Sale Made'" style="background:rgba(16,185,129,0.15); color:#34d399; border:1px solid rgba(16,185,129,0.35); padding:3px 7px; border-radius:10px; font-size:11px; font-weight:600; cursor:pointer;">
        💰 Sale
      </button>
      <button id="ds-hud-btn-lead" title="Inspect Lead Data" style="background:rgba(255,255,255,0.08); color:#cbd5e1; border:1px solid rgba(255,255,255,0.15); padding:3px 7px; border-radius:10px; font-size:11px; font-weight:600; cursor:pointer;">
        📋 Lead
      </button>
      <div id="ds-hud-toast" style="display:none; position:absolute; top:38px; right:0; background:#1e293b; color:#fff; border:1px solid rgba(255,255,255,0.15); padding:6px 12px; border-radius:8px; font-size:11px; font-weight:600; white-space:nowrap; box-shadow:0 4px 12px rgba(0,0,0,0.4);"></div>
    `;

    document.body.appendChild(hud);

    document.getElementById("ds-hud-btn-snap")?.addEventListener("click", captureDialerSnapshot);
    document.getElementById("ds-hud-btn-hangup")?.addEventListener("click", () => {
      executeHangup();
      showHudToast("🛑 Hangup / Finish Call clicked!", "#f87171");
    });
    document.getElementById("ds-hud-btn-dispo-ni")?.addEventListener("click", () => {
      handleHangupAndDispo("NI");
      showHudToast("🔄 Selecting & Submitting 'NI - Not Interested'...", "#fbbf24");
    });
    document.getElementById("ds-hud-btn-dispo-a")?.addEventListener("click", () => {
      handleHangupAndDispo("A");
      showHudToast("🔄 Selecting & Submitting 'A - Answering Machine'...", "#c084fc");
    });
    document.getElementById("ds-hud-btn-transfer")?.addEventListener("click", () => {
      executeTransferCloser();
    });
    document.getElementById("ds-hud-btn-dispo-sale")?.addEventListener("click", () => {
      handleHangupAndDispo("SALE");
      showHudToast("🔄 Selecting & Submitting 'SALE - Sale Made'...", "#34d399");
    });
    document.getElementById("ds-hud-btn-lead")?.addEventListener("click", () => {
      const data = extractLeadData();
      alert(`📋 Current Extracted Lead Data:\n\n` +
            `• Phone: ${data.phone_number || "N/A"}\n` +
            `• First Name: ${data.first_name || "N/A"}\n` +
            `• Last Name: ${data.last_name || "N/A"}\n` +
            `• City: ${data.city || "N/A"}\n` +
            `• Lead ID: ${data.lead_id || "N/A"}`);
    });

    updateHudStatus();
  }

  function updateHudStatus() {
    const dot = document.getElementById("ds-hud-dot");
    const statusText = document.getElementById("ds-hud-status");
    if (!dot || !statusText) return;

    if (!isExtensionActive) {
      dot.style.background = "#64748b";
      dot.style.boxShadow = "none";
      statusText.textContent = "SYNC OFF";
      statusText.style.color = "#64748b";
      return;
    }

    if (lastState === "on_call") {
      if (onCallSyncedToAgent) {
        dot.style.background = "#10b981";
        dot.style.boxShadow = "0 0 8px #10b981";
        statusText.textContent = "🟢 ON CALL (v1.2.5)";
        statusText.style.color = "#34d399";
      } else {
        dot.style.background = "#f59e0b";
        dot.style.boxShadow = "0 0 8px #f59e0b";
        statusText.textContent = "⏳ SYNCING CALL (v1.2.5)";
        statusText.style.color = "#fbbf24";
      }
    } else {
      dot.style.background = "#94a3b8";
      dot.style.boxShadow = "none";
      statusText.textContent = "⚪ IDLE / READY (v1.2.5)";
      statusText.style.color = "#94a3b8";
    }
  }

  function showHudToast(msg, color = "#fff") {
    const toast = document.getElementById("ds-hud-toast");
    if (!toast) return;
    toast.textContent = msg;
    toast.style.color = color;
    toast.style.display = "block";
    clearTimeout(window.__ds_toast_timer);
    window.__ds_toast_timer = setTimeout(() => {
      toast.style.display = "none";
    }, 3500);
  }

  window.addEventListener("keydown", (e) => {
    if ((e.ctrlKey || e.metaKey) && e.shiftKey && (e.key === "S" || e.key === "s")) {
      e.preventDefault();
      captureDialerSnapshot();
    }
  });

  if (typeof chrome !== "undefined" && chrome.runtime && chrome.runtime.onMessage) {
    chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
      if (msg.action === "take_snapshot") {
        captureDialerSnapshot();
        sendResponse({ ok: true });
      } else if (msg.action === "transfer_call" || msg.action === "transfer_closer") {
        executeTransferCloser(msg.comment || "");
        sendResponse({ ok: true });
      } else if (msg.action === "trigger_dispo") {
        handleHangupAndDispo(msg.dispo || "NI");
        sendResponse({ ok: true });
      }
    });
  }

  // =========================================================================
  // 7. COMMAND BRIDGE FROM LOCAL PYTHON AGENT
  // =========================================================================
  function pollCommands() {
    if (!isExtensionActive || isPollingCommands) return;
    if (window !== window.top) return; // CRITICAL: ONLY TOP DIALER WINDOW POLLS COMMANDS!
    isPollingCommands = true;
    agentFetchJson(COMMAND_ENDPOINT, { method: "GET", cache: "no-store" })
      .then(cmd => {
        if (!cmd || cmd.action === "none") return;
        if (cmd.id && cmd.id === lastHandledCmdId) return;
        lastHandledCmdId = cmd.id || `${cmd.action}_${Date.now()}`;

        console.log("[Dynamic Solutions SMS] 📥 Received command from Python:", cmd);

        if (cmd.action === "transfer_call" || cmd.action === "transfer_closer" || (cmd.action === "hangup_and_dispo" && cmd.dispo === "XFER")) {
          executeTransferCloser(cmd.comment || "");
          agentFetchJson(ACK_ENDPOINT, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: cmd.action, dispo: "XFER", id: lastHandledCmdId })
          }).catch(() => {});
        } else if (cmd.action === "hangup_and_dispo") {
          const dispo = (cmd.dispo || "NI").toUpperCase();
          handleHangupAndDispo(dispo);
          agentFetchJson(ACK_ENDPOINT, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: "hangup_and_dispo", dispo: dispo, id: lastHandledCmdId })
          }).catch(() => {});
        } else if (cmd.action === "hangup_only") {
          executeHangup();
          agentFetchJson(ACK_ENDPOINT, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: "hangup_only", id: lastHandledCmdId })
          }).catch(() => {});
        } else if (cmd.action === "dispo_only") {
          selectDisposition(cmd.dispo || "NI");
          agentFetchJson(ACK_ENDPOINT, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: "dispo_only", dispo: cmd.dispo || "NI", id: lastHandledCmdId })
          }).catch(() => {});
        }
      })
      .catch(() => {})
      .finally(() => {
        isPollingCommands = false;
      });
  }

  setInterval(checkStatus, 75);
  setInterval(pollCommands, 80);

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", () => {
      checkStatus();
      createFloatingHud();
    });
  } else {
    checkStatus();
    createFloatingHud();
  }
})();
