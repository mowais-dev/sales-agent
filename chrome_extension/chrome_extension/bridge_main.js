/**
 * Dynamic Solutions SMS - Main World VICIdial Execution Bridge
 * Runs in "world": "MAIN" to directly access VICIdial's window functions
 */
(() => {
  if (window.__ds_main_bridge_active) return;

  const currentHref = (window.location.href || "").toLowerCase();
  if (currentHref.includes("viciphone.com") || currentHref.includes("viciphone.php")) {
    return;
  }
  const isDialerPage = () => {
    if (currentHref.includes("agc/vicidial.php") || currentHref.includes("dialer_test") || currentHref.includes("simple_dialer")) return true;
    return !!(document.vicidial_form || document.getElementById("HangupControl") || document.getElementById("DispoSelectBox"));
  };
  if (!isDialerPage()) {
    return;
  }

  window.__ds_main_bridge_active = true;

  console.log("[Dynamic Solutions SMS] 🚀 Main World Bridge active on:", window.location.href);

  function executeNativeHangup() {
    console.log("[Dynamic Solutions SMS] 🛑 [Main World] Executing Native dialedcall_send_hangup('', '', '', '', 'YES')...");
    
    // 1. Direct dialedcall_send_hangup with confirmation 'YES' (PRIMARY HANGUP)
    try {
      if (typeof window.dialedcall_send_hangup === "function") {
        window.dialedcall_send_hangup('', '', '', '', 'YES');
        console.log("[Dynamic Solutions SMS] ✅ dialedcall_send_hangup('', '', '', '', 'YES') executed!");
      } else {
        console.warn("[Dynamic Solutions SMS] ⚠️ window.dialedcall_send_hangup is not a function on this window");
      }
    } catch (err) {
      console.error("[Dynamic Solutions SMS] ❌ dialedcall_send_hangup error:", err);
    }

    // 2. Direct bothcall_send_hangup with confirmation 'YES' (BACKUP HANGUP)
    try {
      if (typeof window.bothcall_send_hangup === "function") {
        window.bothcall_send_hangup('YES');
        console.log("[Dynamic Solutions SMS] ✅ bothcall_send_hangup('YES') executed!");
      }
    } catch (err) {
      console.error("[Dynamic Solutions SMS] ❌ bothcall_send_hangup error:", err);
    }

    // 3. CustomerGoneBox check
    try {
      const cgb = document.getElementById("CustomerGoneBox");
      if (cgb && cgb.style.visibility !== "hidden") {
        if (typeof window.CustomerGoneHangup === "function") {
          window.CustomerGoneHangup();
          console.log("[Dynamic Solutions SMS] ✅ CustomerGoneHangup() invoked!");
        }
      }
    } catch (err) {
      console.error("[Dynamic Solutions SMS] ❌ CustomerGoneHangup error:", err);
    }
  }

  function executeNativeDispo(code) {
    const dispo = (code || "NI").toUpperCase().trim();
    console.log(`[Dynamic Solutions SMS] 🎯 [Main World] Executing Native Dispo '${dispo}'...`);
    
    try {
      if (document.vicidial_form && document.vicidial_form.DispoSelection) {
        document.vicidial_form.DispoSelection.value = dispo;
      }
    } catch(e) {}

    try {
      if (typeof window.DispoSelectContent_create === "function") {
        window.DispoSelectContent_create(dispo, 'ADD', 'YES');
        console.log(`[Dynamic Solutions SMS] ✅ DispoSelectContent_create('${dispo}', 'ADD', 'YES') executed!`);
      }
    } catch (err) {
      console.error("[Dynamic Solutions SMS] ❌ DispoSelectContent_create error:", err);
    }

    setTimeout(() => {
      try {
        if (typeof window.DispoSelect_submit === "function") {
          window.DispoSelect_submit('', '', 'YES');
          console.log(`[Dynamic Solutions SMS] 🚀 DispoSelect_submit('', '', 'YES') executed!`);
        }
      } catch (err) {
        console.error("[Dynamic Solutions SMS] ❌ DispoSelect_submit error:", err);
      }
    }, 200);
  }

  function executeNativeTransferCloser() {
    console.log("[Dynamic Solutions SMS] 🔀 [Main World] Executing Native Transfer to Local Closer & Dispo XFER...");

    // Step 1: Open Transfer - Conference panel if not already open
    try {
      if (typeof window.ShoWTransferMain === "function") {
        window.ShoWTransferMain('ON', '', 'YES');
        console.log("[Dynamic Solutions SMS] ✅ ShoWTransferMain('ON','','YES') executed!");
      }
    } catch (err) {
      console.warn("[Dynamic Solutions SMS] ⚠️ ShoWTransferMain error:", err);
    }

    // Step 2: Ensure XfeRGrouP select dropdown has the first option (e.g. 3000 - Dynamic) selected
    try {
      const xferSelect = document.getElementById("XfeRGrouP") || (document.vicidial_form && document.vicidial_form.XfeRGrouP);
      if (xferSelect && xferSelect.options && xferSelect.options.length > 0) {
        if (xferSelect.selectedIndex < 0) {
          xferSelect.selectedIndex = 0;
        }
        console.log(`[Dynamic Solutions SMS] 📋 Selected Transfer Group: value='${xferSelect.value}', text='${xferSelect.options[xferSelect.selectedIndex]?.text}'`);
      }
      if (typeof window.XferAgentSelectLink === "function") {
        window.XferAgentSelectLink();
      }
    } catch (err) {
      console.warn("[Dynamic Solutions SMS] ⚠️ XfeRGrouP select error:", err);
    }

    // Step 3: Trigger Local Closer redirect
    setTimeout(() => {
      let triggered = false;
      try {
        const localCloserAnchor = document.querySelector("#LocalCloser a");
        if (localCloserAnchor) {
          localCloserAnchor.click();
          triggered = true;
          console.log("[Dynamic Solutions SMS] 🚀 Clicked #LocalCloser a directly!");
        }
      } catch(e) {}

      if (!triggered) {
        try {
          if (typeof window.mainxfer_send_redirect === "function") {
            const ch = window.lastcustchannel || (document.vicidial_form && document.vicidial_form.callchannel && document.vicidial_form.callchannel.value) || '';
            const ip = window.lastcustserverip || (document.vicidial_form && document.vicidial_form.callserverip && document.vicidial_form.callserverip.value) || '';
            window.mainxfer_send_redirect('XfeRLOCAL', ch, ip, '', '', '', 'YES');
            console.log(`[Dynamic Solutions SMS] 🚀 mainxfer_send_redirect('XfeRLOCAL', '${ch}', '${ip}', '', '', '', 'YES') invoked!`);
            triggered = true;
          }
        } catch (err) {
          console.error("[Dynamic Solutions SMS] ❌ mainxfer_send_redirect error:", err);
        }
      }

      // Step 4: After transfer redirect completes, trigger XFER dispo
      setTimeout(() => {
        executeNativeDispo('XFER');
      }, 700);
    }, 250);
  }

  // Attach global functions to window so they can be called directly or from console
  window.__ds_native_hangup = executeNativeHangup;
  window.__ds_native_dispo = executeNativeDispo;
  window.__ds_native_transfer_closer = executeNativeTransferCloser;

  function dismissNativeNoneInSession() {
    try {
      const box = document.getElementById("NoneInSessionBox");
      if (box && box.style.visibility !== "hidden") {
        if (typeof window.NoneInSessionCalL === "function") {
          window.NoneInSessionCalL("LOGIN");
          console.log("[Dynamic Solutions SMS] ✅ [Main World] NoneInSessionCalL('LOGIN') executed!");
        } else if (typeof window.NoneInSessionOK === "function") {
          window.NoneInSessionOK();
          console.log("[Dynamic Solutions SMS] ✅ [Main World] NoneInSessionOK() executed!");
        }
      }
    } catch (err) {
      console.error("[Dynamic Solutions SMS] ❌ NoneInSessionCalL error:", err);
    }
  }
  window.__ds_none_in_session_ok = dismissNativeNoneInSession;

  // Listen to CustomEvents on both document and window
  document.addEventListener("ds_native_hangup", executeNativeHangup);
  window.addEventListener("ds_native_hangup", executeNativeHangup);

  document.addEventListener("ds_native_dispo", (e) => {
    executeNativeDispo(e.detail && e.detail.code);
  });
  window.addEventListener("ds_native_dispo", (e) => {
    executeNativeDispo(e.detail && e.detail.code);
  });

  document.addEventListener("ds_native_transfer_closer", executeNativeTransferCloser);
  window.addEventListener("ds_native_transfer_closer", executeNativeTransferCloser);

  document.addEventListener("ds_none_in_session_ok", dismissNativeNoneInSession);
  window.addEventListener("ds_none_in_session_ok", dismissNativeNoneInSession);

  // Listen to postMessage across worlds and iframes
  window.addEventListener("message", (e) => {
    if (!e.data) return;
    if (e.data.type === "DS_NATIVE_HANGUP") {
      executeNativeHangup();
    } else if (e.data.type === "DS_NATIVE_DISPO") {
      executeNativeDispo(e.data.code);
    } else if (e.data.type === "DS_NATIVE_TRANSFER_CLOSER") {
      executeNativeTransferCloser();
    } else if (e.data.type === "DS_NONE_IN_SESSION_OK") {
      dismissNativeNoneInSession();
    }
  });
})();