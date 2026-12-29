// Satish browser extension: background service worker.
// - The toolbar button opens Satish in the side panel.
// - Right-click "Pay with Satish" on lightning:/bitcoin: links or a selected
//   invoice/address hands it to the app through chrome.storage.session.
// No content scripts, and the extension never reads the pages you visit.

const PENDING = "satish_pending";
const PAYABLE = /^(lightning:|bitcoin:|lnbc|lntb|lntbs|lnbcrt|lnurl|bc1|tb1)/i;

chrome.runtime.onInstalled.addListener(() => {
  chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: "pay-link",
      title: "Pay with Satish",
      contexts: ["link"],
      targetUrlPatterns: ["lightning:*", "bitcoin:*", "LIGHTNING:*", "BITCOIN:*"],
    });
    chrome.contextMenus.create({ id: "pay-selection", title: "Pay this with Satish", contexts: ["selection"] });
  });
});

async function hand(tab, action) {
  // Open the panel first: it must happen inside the click (user gesture).
  const opening = tab && tab.windowId !== undefined ? chrome.sidePanel.open({ windowId: tab.windowId }).catch(() => {}) : null;
  if (action) await chrome.storage.session.set({ [PENDING]: { ...action, at: Date.now() } });
  await opening;
}

chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (info.menuItemId === "pay-link") return void hand(tab, { type: "pay", uri: info.linkUrl || "" });
  if (info.menuItemId === "pay-selection") {
    const sel = (info.selectionText || "").trim().replace(/\s+/g, "");
    // Not a payment: just open Satish, so you can paste it into Send yourself.
    return void hand(tab, PAYABLE.test(sel) ? { type: "pay", uri: sel } : null);
  }
});
