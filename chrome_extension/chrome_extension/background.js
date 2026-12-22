// Privileged extension-origin fetch relay (bypasses Private Network Access blocks on http:// dialer pages)
chrome.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || msg.type !== "agent_fetch" || !msg.url) return;

  fetch(msg.url, msg.options || {})
    .then(async (res) => {
      const text = await res.text();
      sendResponse({ ok: res.ok, status: res.status, text });
    })
    .catch((err) => {
      sendResponse({ ok: false, status: 0, error: String(err) });
    });

  return true;
});
