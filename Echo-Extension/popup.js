const ECHO_BRIDGE_URL = "http://127.0.0.1:47392";

const urlInput = document.getElementById("urlInput");
const formatSelect = document.getElementById("formatSelect");
const qualitySelect = document.getElementById("qualitySelect");
const statusDot = document.getElementById("statusDot");
const statusText = document.getElementById("statusText");
const feedbackMsg = document.getElementById("feedbackMsg");

const btnDownloadNow = document.getElementById("btnDownloadNow");
const btnAddQueue = document.getElementById("btnAddQueue");
const btnThumb = document.getElementById("btnThumb");
const btnOpenEcho = document.getElementById("btnOpenEcho");
const btnToggleExclude = document.getElementById("btnToggleExclude");

let currentTabTitle = "";
let currentExclusions = [];

function wildcardMatch(target, pattern) {
  const esc = pattern.replace(/[.+^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*").replace(/\?/g, ".");
  return new RegExp(`^${esc}$`, "i").test(target);
}

function getMatchedPattern(url, patterns) {
  if (!url || !patterns.length) return "";
  let parsed;
  try {
    parsed = new URL(url);
  } catch {
    return "";
  }
  const host = parsed.hostname.toLowerCase();
  const noScheme = `${host}${parsed.pathname}${parsed.search}`.toLowerCase();
  const full = url.toLowerCase();
  for (const raw of patterns) {
    const p = raw.trim().toLowerCase();
    if (!p) continue;
    if (p.includes("/") || p.includes("://")) {
      const target = p.includes("://") ? full : noScheme;
      if (wildcardMatch(target, p) || wildcardMatch(noScheme, p.replace(/^\*+\//, ""))) return raw;
    } else if (p.includes("*") || p.includes("?")) {
      if (wildcardMatch(host, p)) return raw;
    } else if (host === p || host.endsWith(`.${p}`)) {
      return raw;
    }
  }
  return "";
}

function updateExcludeButton() {
  const url = urlInput.value.trim();
  const matched = getMatchedPattern(url, currentExclusions);
  if (matched) {
    btnToggleExclude.textContent = `Excluded (${matched}) — Click to Re-enable`;
    btnToggleExclude.classList.add("excluded");
    setFeedback("Site is in Exclusion List (browser downloads natively).", "");
  } else {
    btnToggleExclude.textContent = "Exclude This Site (Use Browser Downloader)";
    btnToggleExclude.classList.remove("excluded");
  }
}

function setFeedback(text, type = "") {
  feedbackMsg.textContent = text;
  feedbackMsg.className = `feedback ${type}`.trim();
}

function setBusy(busy) {
  btnDownloadNow.disabled = busy;
  btnAddQueue.disabled = busy;
  btnThumb.disabled = busy;
  btnOpenEcho.disabled = busy;
}

async function checkBridge() {
  try {
    const resp = await fetch(`${ECHO_BRIDGE_URL}/ping`);
    const data = await resp.json();
    if (resp.ok && data.ok) {
      statusDot.className = "dot online";
      statusText.textContent = "Connected";
      return true;
    }
  } catch {
    // Offline
  }
  statusDot.className = "dot offline";
  statusText.textContent = "Echo Offline";
  setFeedback("Open Echo Download Manager to receive downloads.", "err");
  return false;
}

async function loadActiveTab() {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    if (tab?.url && /^https?:\/\//i.test(tab.url)) {
      urlInput.value = tab.url;
      currentTabTitle = tab.title || "";
    }
  } catch {
    // Ignore
  }
}

async function sendAction(extra) {
  const url = urlInput.value.trim();
  if (!url) {
    setFeedback("Please enter a valid URL.", "err");
    return;
  }
  setBusy(true);
  setFeedback("Sending to Echo...");
  try {
    const resp = await fetch(`${ECHO_BRIDGE_URL}/add`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        url,
        title: currentTabTitle,
        format: formatSelect.value,
        quality: qualitySelect.value,
        ...extra,
      }),
    });
    const data = await resp.json();
    if (resp.ok && data.ok) {
      if (data.opened_modal) {
        setFeedback("Opened in Echo Download Manager.", "ok");
      } else {
        setFeedback(extra.start_now === false ? "Added to Echo queue." : "Download started in Echo!", "ok");
      }
      setTimeout(() => window.close(), 900);
    } else {
      setFeedback(data.error || "Failed to send to Echo.", "err");
    }
  } catch {
    setFeedback("Could not reach Echo Download Manager.", "err");
  } finally {
    setBusy(false);
  }
}

btnDownloadNow.addEventListener("click", () => sendAction({ start_now: true, force: true }));
btnAddQueue.addEventListener("click", () => sendAction({ start_now: false, force: true }));
btnThumb.addEventListener("click", () => sendAction({ thumbnail_only: true, start_now: true, force: true }));
btnOpenEcho.addEventListener("click", () => sendAction({ open_modal: true }));

btnToggleExclude.addEventListener("click", async () => {
  const url = urlInput.value.trim();
  if (!url) return;
  let host = "";
  try {
    host = new URL(url).hostname;
  } catch {
    return;
  }
  const matched = getMatchedPattern(url, currentExclusions);
  const action = matched ? "remove" : "add";
  const pattern = matched || host;
  try {
    const resp = await fetch(`${ECHO_BRIDGE_URL}/exclusions`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, pattern }),
    });
    const data = await resp.json();
    if (resp.ok && data.ok) {
      currentExclusions = data.exclusions || [];
      chrome.storage?.local?.set({ exclusions: currentExclusions });
      updateExcludeButton();
      if (action === "add") setFeedback(`Excluded ${pattern}`, "ok");
      else setFeedback(`Removed ${pattern} from exclusions`, "ok");
    }
  } catch {
    setFeedback("Echo must be running to update exclusions.", "err");
  }
});

document.addEventListener("DOMContentLoaded", async () => {
  await Promise.all([loadActiveTab(), checkBridge()]);
  try {
    const resp = await fetch(`${ECHO_BRIDGE_URL}/exclusions`);
    const data = await resp.json();
    if (resp.ok && data.ok) {
      currentExclusions = data.exclusions || [];
      chrome.storage?.local?.set({ exclusions: currentExclusions });
    }
  } catch {
    // Fallback to cached exclusions
  }
  updateExcludeButton();
});
