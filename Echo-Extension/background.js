const ECHO_BRIDGE_URL = "http://127.0.0.1:47392";

function setupContextMenus() {
  chrome.contextMenus.removeAll(() => {
    chrome.contextMenus.create({
      id: "echo-root",
      title: "Send to Echo",
      contexts: ["page", "link", "video", "audio", "image"],
    });

    chrome.contextMenus.create({
      id: "echo-download-now",
      parentId: "echo-root",
      title: "Download Now",
      contexts: ["page", "link", "video", "audio", "image"],
    });

    chrome.contextMenus.create({
      id: "echo-add-queue",
      parentId: "echo-root",
      title: "Add to Queue",
      contexts: ["page", "link", "video", "audio", "image"],
    });

    chrome.contextMenus.create({
      id: "echo-download-thumb",
      parentId: "echo-root",
      title: "Download Thumbnail",
      contexts: ["page", "link", "video"],
    });

    chrome.contextMenus.create({
      id: "echo-open-modal",
      parentId: "echo-root",
      title: "Open in Echo...",
      contexts: ["page", "link", "video", "audio", "image"],
    });
  });
}

chrome.runtime.onInstalled.addListener(setupContextMenus);
chrome.runtime.onStartup.addListener(setupContextMenus);

function flashBadge(text, color) {
  chrome.action.setBadgeText({ text });
  chrome.action.setBadgeBackgroundColor({ color });
  setTimeout(() => {
    chrome.action.setBadgeText({ text: "" });
  }, 2500);
}

async function sendToEcho(payload) {
  try {
    const resp = await fetch(`${ECHO_BRIDGE_URL}/add`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const data = await resp.json();
    if (resp.ok && data.ok) {
      flashBadge("OK", "#16a34a");
      return data;
    }
    if (data.excluded) {
      flashBadge("IGN", "#f59e0b");
      return data;
    }
    flashBadge("!", "#dc2626");
    return data;
  } catch (err) {
    flashBadge("OFF", "#dc2626");
    return { ok: false, error: "Echo Download Manager is not running." };
  }
}

chrome.contextMenus.onClicked.addListener(async (info, tab) => {
  const targetUrl = info.srcUrl || info.linkUrl || info.pageUrl || tab?.url || "";
  if (!targetUrl || !/^https?:\/\//i.test(targetUrl)) {
    flashBadge("!", "#dc2626");
    return;
  }

  const title = info.linkUrl ? "" : (tab?.title || "");

  if (info.menuItemId === "echo-download-now") {
    await sendToEcho({ url: targetUrl, title, format: "AUTO", start_now: true });
  } else if (info.menuItemId === "echo-add-queue") {
    await sendToEcho({ url: targetUrl, title, format: "AUTO", start_now: false });
  } else if (info.menuItemId === "echo-download-thumb") {
    await sendToEcho({ url: targetUrl, title, thumbnail_only: true, start_now: true });
  } else if (info.menuItemId === "echo-open-modal") {
    await sendToEcho({ url: targetUrl, open_modal: true });
  }
});
