(() => {
  const VIDEO_FORMATS = new Set(["MP4", "MKV", "WEBM", "MOV"]);
  const AUDIO_FORMATS = new Set(["MP3", "WAV"]);
  const IMAGE_FORMATS = new Set(["PNG", "JPG", "JPEG", "WEBP", "GIF", "BMP", "SVG", "AVIF", "ICO", "PDF"]);

  const MEDIA_FORMAT_OPTIONS = [
    { value: "MP4", label: "MP4 (Video)" },
    { value: "MKV", label: "MKV (Matroska)" },
    { value: "WEBM", label: "WebM" },
    { value: "MOV", label: "MOV (QuickTime)" },
    { value: "MP3", label: "MP3 (Audio)" },
    { value: "WAV", label: "WAV (Lossless Audio)" },
  ];

  const IMAGE_FORMAT_OPTIONS = [
    { value: "PNG", label: "PNG" },
    { value: "JPG", label: "JPG" },
    { value: "JPEG", label: "JPEG" },
    { value: "GIF", label: "GIF" },
    { value: "SVG", label: "SVG" },
    { value: "PDF", label: "PDF" },
    { value: "ICO", label: "ICO" },
    { value: "WEBP", label: "WebP" },
    { value: "AVIF", label: "AVIF" },
  ];

  function setFormatOptions(isImageLink, preferredFormat = "") {
    const sel = document.getElementById("addFormat");
    if (!sel) return;
    const opts = isImageLink ? IMAGE_FORMAT_OPTIONS : MEDIA_FORMAT_OPTIONS;
    sel.innerHTML = opts.map((o) => `<option value="${o.value}">${o.label}</option>`).join("");
    const pref = (preferredFormat || "").toUpperCase();
    if (pref && opts.some((o) => o.value === pref)) {
      sel.value = pref;
    }
    syncQualityVisibility();
  }

  function isImageDownload(dl) {
    const fmt = (dl?.format || "").toUpperCase();
    if (fmt === "PDF") return false;
    if (IMAGE_FORMATS.has(fmt)) return true;
    const path = (dl?.filename || dl?.url || "").toLowerCase().split("?")[0];
    return /\.(png|jpe?g|webp|gif|bmp|svg|avif|ico)$/i.test(path);
  }

  const t = (key) => (window.BabyloneI18n ? window.BabyloneI18n.t(key) : key);
  const currentLang = () => (window.BabyloneI18n ? window.BabyloneI18n.getLang() : "en");

  const FILTER_LABEL_KEYS = {
    all: ["flt_all_title", "flt_all_sub"],
    downloading: ["flt_downloading_title", "flt_downloading_sub"],
    paused: ["flt_paused_title", "flt_paused_sub"],
    queued: ["flt_queued_title", "flt_queued_sub"],
    completed: ["flt_completed_title", "flt_completed_sub"],
    failed: ["flt_failed_title", "flt_failed_sub"],
    "cat-video": ["flt_video_title", "flt_video_sub"],
    "cat-audio": ["flt_audio_title", "flt_audio_sub"],
  };

  function applyLanguage(langName) {
    if (!window.BabyloneI18n) return;
    window.BabyloneI18n.setLanguage(langName);
    lastHomeSig = null;
    lastQueueSig = null;
    lastHistorySig = null;
    if (state.snapshot) {
      renderCountsAndStatus(state.snapshot);
      if (state.activeView === "home") renderHome(state.snapshot);
      else if (state.activeView === "queue") renderQueue(state.snapshot);
      else if (state.activeView === "history") renderHistory(state.snapshot);
    }
  }

  const state = {
    snapshot: null,
    activeView: "home",
    homeFilter: "all",
    searchQuery: "",
    homeSort: "newest",
    analyzedMeta: null,
    draggedId: null,
  };

  function api() {
    return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
  }

  function formatBytes(bytes) {
    if (!bytes || bytes <= 0) return "—";
    const units = ["B", "KB", "MB", "GB", "TB"];
    let i = 0;
    let val = bytes;
    while (val >= 1024 && i < units.length - 1) {
      val /= 1024;
      i++;
    }
    return `${val.toFixed(val >= 100 || i === 0 ? 0 : 1)} ${units[i]}`;
  }

  function formatSpeed(bps) {
    if (!bps || bps <= 0) return "—";
    return `${formatBytes(bps)}/s`;
  }

  function formatEta(sec) {
    if (!sec || sec <= 0) return "—";
    const h = Math.floor(sec / 3600);
    const m = Math.floor((sec % 3600) / 60);
    const s = Math.floor(sec % 60);
    if (h > 0) return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  function formatTime(ts) {
    if (!ts) return "—";
    const d = new Date(ts * 1000);
    return d.toLocaleString([], { month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit" });
  }

  function escapeHtml(str) {
    return String(str || "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function renderPlatformIcon(platform) {
    const p = (platform || "").toLowerCase();
    if (p.includes("instagram")) {
      return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="2" y="2" width="20" height="20" rx="5" ry="5"/><path d="M16 11.37A4 4 0 1 1 12.63 8 4 4 0 0 1 16 11.37z"/><line x1="17.5" y1="6.5" x2="17.51" y2="6.5"/></svg>`;
    }
    if (p.includes("tiktok")) {
      return `<svg viewBox="0 0 24 24" fill="currentColor"><path d="M19.59 6.69a4.83 4.83 0 0 1-3.77-4.25V2h-3.45v13.67a2.89 2.89 0 0 1-2.88 2.5 2.89 2.89 0 0 1-2.89-2.89 2.89 2.89 0 0 1 2.89-2.89c.28 0 .54.04.79.1V9.01a6.33 6.33 0 0 0-.79-.05 6.34 6.34 0 0 0-6.34 6.34 6.34 6.34 0 0 0 6.34 6.34 6.34 6.34 0 0 0 6.33-6.34V8.69a8.18 8.18 0 0 0 4.78 1.52V6.75a4.85 4.85 0 0 1-1.01-.06z"/></svg>`;
    }
    if (p.includes("facebook")) {
      return `<svg viewBox="0 0 24 24" fill="currentColor"><path d="M18 2h-3a5 5 0 0 0-5 5v3H7v4h3v8h4v-8h3l1-4h-4V7a1 1 0 0 1 1-1h3z"/></svg>`;
    }
    if (p.includes("telegram")) {
      return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m22 2-7 20-4-9-9-4Z"/><path d="M22 2 11 13"/></svg>`;
    }
    if (p.includes("pinterest")) {
      return `<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2C6.48 2 2 6.48 2 12c0 4.24 2.65 7.86 6.39 9.29-.09-.78-.17-1.98.04-2.83.18-.77 1.21-5.13 1.21-5.13s-.31-.62-.31-1.54c0-1.44.84-2.52 1.88-2.52.89 0 1.32.67 1.32 1.47 0 .89-.57 2.23-.86 3.47-.25 1.04.52 1.88 1.54 1.88 1.85 0 3.27-1.95 3.27-4.76 0-2.49-1.79-4.23-4.35-4.23-2.96 0-4.7 2.22-4.7 4.52 0 .89.34 1.85.77 2.37.08.1.1.19.07.3-.08.33-.26 1.04-.29 1.18-.05.19-.15.23-.35.14-1.31-.61-2.13-2.52-2.13-4.06 0-3.31 2.4-6.35 6.93-6.35 3.64 0 6.47 2.59 6.47 6.06 0 3.61-2.28 6.52-5.44 6.52-1.06 0-2.06-.55-2.4-1.2l-.65 2.49c-.24.91-.88 2.06-1.31 2.76.99.31 2.03.47 3.12.47 5.52 0 10-4.48 10-10S17.52 2 12 2z"/></svg>`;
    }
    if (p.includes("spotify")) {
      return `<svg viewBox="0 0 24 24" fill="currentColor"><path d="M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm4.59 14.42a.62.62 0 0 1-.86.21c-2.35-1.44-5.31-1.76-8.8-.96a.62.62 0 1 1-.28-1.22c3.82-.87 7.1-.5 9.73 1.11.29.18.39.57.21.86zm1.22-2.72a.78.78 0 0 1-1.07.26c-2.69-1.65-6.79-2.13-9.97-1.17a.78.78 0 1 1-.45-1.49c3.63-1.1 8.15-.57 11.23 1.33.37.23.49.7.26 1.07zm.11-2.83c-3.22-1.91-8.54-2.09-11.62-1.15a.93.93 0 1 1-.54-1.79c3.53-1.07 9.41-.86 13.11 1.33a.93.93 0 0 1-.95 1.61z"/></svg>`;
    }
    let icon = "globe";
    if (p === "images") icon = "image";
    else if (p.includes("youtube")) icon = "youtube";
    else if (p.includes("vimeo")) icon = "video";
    else if (p.includes("soundcloud") || p.includes("suno")) icon = "music";
    else if (p.includes("twitch")) icon = "tv";
    else if (p.includes("github")) icon = "github";
    else if (p.includes("twitter") || p.includes("x /")) icon = "at-sign";
    return `<i data-lucide="${icon}"></i>`;
  }

  function showToast(msg) {
    const el = document.getElementById("toast");
    el.textContent = msg;
    el.classList.add("show");
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(() => el.classList.remove("show"), 2500);
  }

  function applyTheme(theme) {
    document.documentElement.setAttribute("data-theme", theme === "light" ? "light" : "dark");
    const btn = document.getElementById("btnThemeToggle");
    if (btn && window.lucide) {
      btn.innerHTML = `<i data-lucide="${theme === "light" ? "moon" : "sun"}"></i>`;
      lucide.createIcons();
    }
  }

  function buildActionButtons(dl) {
    const s = dl.status;
    const btns = [];

    if (s === "downloading" || s === "fetching") {
      btns.push(`<button class="icon-btn" data-act="pause" data-id="${dl.id}" data-tooltip="${t("act_pause")}"><i data-lucide="pause"></i></button>`);
      btns.push(`<button class="icon-btn danger" data-act="cancel" data-id="${dl.id}" data-tooltip="${t("act_cancel")}"><i data-lucide="x-circle"></i></button>`);
    } else if (s === "paused") {
      btns.push(`<button class="icon-btn success" data-act="resume" data-id="${dl.id}" data-tooltip="${t("act_resume")}"><i data-lucide="play"></i></button>`);
      btns.push(`<button class="icon-btn danger" data-act="cancel" data-id="${dl.id}" data-tooltip="${t("act_cancel")}"><i data-lucide="x-circle"></i></button>`);
    } else if (s === "queued") {
      btns.push(`<button class="icon-btn success" data-act="start" data-id="${dl.id}" data-tooltip="${t("act_start_now")}"><i data-lucide="play"></i></button>`);
      btns.push(`<button class="icon-btn" data-act="pause" data-id="${dl.id}" data-tooltip="${t("act_pause")}"><i data-lucide="pause"></i></button>`);
      btns.push(`<button class="icon-btn danger" data-act="cancel" data-id="${dl.id}" data-tooltip="${t("act_cancel")}"><i data-lucide="x-circle"></i></button>`);
    } else if (s === "failed" || s === "cancelled") {
      btns.push(`<button class="icon-btn" data-act="retry" data-id="${dl.id}" data-tooltip="${t("act_retry")}"><i data-lucide="rotate-cw"></i></button>`);
    } else if (s === "completed") {
      btns.push(`<button class="icon-btn success" data-act="open-file" data-id="${dl.id}" data-tooltip="${t("act_open_file")}"><i data-lucide="external-link"></i></button>`);
      btns.push(`<button class="icon-btn" data-act="open-folder" data-id="${dl.id}" data-tooltip="${t("act_open_folder")}"><i data-lucide="folder-open"></i></button>`);
    }

    btns.push(`<button class="icon-btn danger" data-act="delete" data-id="${dl.id}" data-tooltip="${t("act_delete")}"><i data-lucide="trash-2"></i></button>`);
    return btns.join("");
  }

  function renderThumb(dl) {
    const showThumbs = state.snapshot?.settings?.appearance?.showThumbnails !== false;
    if (showThumbs && dl.thumbnail) {
      return `<div class="thumb-box"><img src="${escapeHtml(dl.thumbnail)}" alt="" /></div>`;
    }
    const isAudio = AUDIO_FORMATS.has((dl.format || "").toUpperCase());
    return `<div class="thumb-box"><i data-lucide="${isAudio ? "music" : "film"}"></i></div>`;
  }

  function renderCountsAndStatus(snap) {
    const c = snap.counts;
    const dls = snap.downloads || [];

    document.getElementById("hdrVersion").textContent = `v${snap.app.version}`;
    renderPlatformCategories(dls);

    document.getElementById("sbVersion").textContent = `Echo Download Manager v${snap.app.version}`;
    document.getElementById("sbBuild").textContent = snap.app.build;
    document.getElementById("sbActivity").textContent =
      c.active > 0
        ? `${c.active} ${t("sb_active")} • ${formatSpeed(snap.totalSpeedBps)}`
        : t("sb_idle");

    updateSparkline(snap.totalSpeedBps || 0);
  }

  const speedHistory = new Array(36).fill(0);
  let peakSpeedBps = 0;

  function updateSparkline(bps) {
    speedHistory.push(bps);
    if (speedHistory.length > 36) speedHistory.shift();
    if (bps > peakSpeedBps) peakSpeedBps = bps;

    const elCur = document.getElementById("statCurSpeed");
    const elPeak = document.getElementById("statPeakSpeed");
    if (elCur) elCur.textContent = bps > 0 ? formatSpeed(bps) : "0 B/s";
    if (elPeak) elPeak.textContent = peakSpeedBps > 0 ? formatSpeed(peakSpeedBps) : "0 B/s";

    const poly = document.getElementById("sparkLine");
    if (!poly) return;
    const maxVal = Math.max(1024, ...speedHistory);
    const w = 180;
    const h = 36;
    const pts = speedHistory
      .map((v, idx) => {
        const x = ((idx / (speedHistory.length - 1)) * w).toFixed(1);
        const y = (h - 2 - (v / maxVal) * (h - 6)).toFixed(1);
        return `${x},${y}`;
      })
      .join(" ");
    poly.setAttribute("points", pts);
  }

  let lastPlatSig = null;

  function renderPlatformCategories(downloads) {
    const counts = new Map([
      ["YouTube", 0],
      ["Instagram", 0],
      ["TikTok", 0],
      ["Facebook", 0],
      ["Telegram", 0],
      ["Pinterest", 0],
      ["Spotify", 0],
      ["Images", 0],
    ]);
    for (const d of downloads) {
      if (isImageDownload(d)) {
        counts.set("Images", (counts.get("Images") || 0) + 1);
        if (d.platform && d.platform !== "Direct HTTP") {
          counts.set(d.platform, (counts.get(d.platform) || 0) + 1);
        }
      } else {
        const p = d.platform || "Direct HTTP";
        counts.set(p, (counts.get(p) || 0) + 1);
      }
    }

    const entries = [...counts.entries()];
    const sig = entries.map(([p, n]) => `${p}:${n}`).join("|") + `|${state.homeFilter}|${state.activeView}`;
    if (sig === lastPlatSig) return;
    lastPlatSig = sig;

    const listEl = document.getElementById("platformCategoriesList");
    if (!listEl) return;
    listEl.innerHTML = entries
      .map(([plat, cnt]) => {
        const filterVal = `plat:${plat}`;
        const isActive = state.activeView === "home" && state.homeFilter === filterVal;
        return `
          <button class="side-item ${isActive ? "active" : ""}" data-filter="${escapeHtml(filterVal)}">
            <span class="side-item-left">${renderPlatformIcon(plat)}<span>${escapeHtml(plat)}</span></span>
            <span class="side-count tabular">${cnt}</span>
          </button>
        `;
      })
      .join("");
    if (window.lucide) lucide.createIcons();
  }

  let lastHomeSig = null;
  let lastQueueSig = null;
  let lastHistorySig = null;

  const imageDataCache = new Map();
  let currentGalleryItems = [];

  async function hydratePhotoSrc(dl, imgEl) {
    if (!imgEl) return;
    if (imageDataCache.has(dl.id)) {
      imgEl.src = imageDataCache.get(dl.id);
      return;
    }
    if (dl.status === "completed" && api()?.read_image_data_url) {
      const res = await api().read_image_data_url(dl.id);
      if (res && res.ok && res.src) {
        imageDataCache.set(dl.id, res.src);
        imgEl.src = res.src;
        return;
      }
    }
    if (dl.thumbnail || dl.url) {
      imgEl.src = dl.thumbnail || dl.url;
    }
  }

  function renderHome(snap) {
    const isImagesView = state.homeFilter === "plat:Images";
    const tableShell = document.getElementById("homeTableShell");
    const photosGrid = document.getElementById("photosGrid");

    if (isImagesView) {
      document.getElementById("homeViewTitle").textContent = "Images";
      document.getElementById("homeViewSub").textContent = t("flt_images_sub");
    } else if (state.homeFilter.startsWith("plat:")) {
      const plat = state.homeFilter.slice(5);
      document.getElementById("homeViewTitle").textContent = plat;
      document.getElementById("homeViewSub").textContent = `${t("flt_plat_sub")} ${plat}`;
    } else {
      const [titleKey, subKey] = FILTER_LABEL_KEYS[state.homeFilter] || FILTER_LABEL_KEYS.all;
      document.getElementById("homeViewTitle").textContent = t(titleKey);
      document.getElementById("homeViewSub").textContent = t(subKey);
    }

    let items = [...snap.downloads];

    if (isImagesView) {
      items = items.filter(isImageDownload);
    } else if (state.homeFilter.startsWith("plat:")) {
      const plat = state.homeFilter.slice(5).toLowerCase();
      items = items.filter((d) => (d.platform || "Direct HTTP").toLowerCase() === plat);
    } else if (state.homeFilter === "downloading") {
      items = items.filter((d) => d.status === "downloading" || d.status === "fetching");
    } else if (state.homeFilter === "paused") {
      items = items.filter((d) => d.status === "paused");
    } else if (state.homeFilter === "queued") {
      items = items.filter((d) => d.status === "queued");
    } else if (state.homeFilter === "completed") {
      items = items.filter((d) => d.status === "completed");
    } else if (state.homeFilter === "failed") {
      items = items.filter((d) => d.status === "failed" || d.status === "cancelled");
    }

    const q = state.searchQuery.trim().toLowerCase();
    if (q) {
      items = items.filter(
        (d) =>
          (d.title || "").toLowerCase().includes(q) ||
          (d.filename || "").toLowerCase().includes(q) ||
          (d.platform || "").toLowerCase().includes(q)
      );
    }

    if (state.homeSort === "name") {
      items.sort((a, b) => (a.title || "").localeCompare(b.title || ""));
    } else if (state.homeSort === "progress") {
      items.sort((a, b) => (b.progress || 0) - (a.progress || 0));
    } else if (state.homeSort === "size") {
      items.sort((a, b) => (b.size_bytes || 0) - (a.size_bytes || 0));
    } else if (state.homeSort === "speed") {
      items.sort((a, b) => (b.speed_bps || 0) - (a.speed_bps || 0));
    } else if (state.homeSort === "status") {
      items.sort((a, b) => (a.status || "").localeCompare(b.status || ""));
    } else {
      items.sort((a, b) => (b.created_at || 0) - (a.created_at || 0));
    }

    if (tableShell) tableShell.style.display = isImagesView ? "none" : "";
    if (photosGrid) {
      photosGrid.hidden = !isImagesView;
      photosGrid.style.display = isImagesView ? (items.length === 0 ? "flex" : "grid") : "none";
      if (!isImagesView) {
        photosGrid.classList.remove("is-empty");
        photosGrid.innerHTML = "";
      }
    }

    if (isImagesView && photosGrid) {
      currentGalleryItems = items;
      photosGrid.classList.toggle("is-empty", items.length === 0);
      const sig = `img|${currentLang()}|${state.homeSort}|${q}|` + items.map((d) => `${d.id}:${d.status}:${d.title}`).join(",");
      if (sig === lastHomeSig) return;
      lastHomeSig = sig;

      if (items.length === 0) {
        photosGrid.innerHTML = `<div class="empty-state"><i data-lucide="image"></i><strong>${t("empty_images_title")}</strong><span>${t("empty_images_sub")}</span></div>`;
        if (window.lucide) lucide.createIcons();
        return;
      }

      photosGrid.innerHTML = items
        .map((dl) => {
          const cachedSrc = imageDataCache.get(dl.id) || dl.thumbnail || dl.url || "";
          const badge = dl.status !== "completed" ? `<span class="status-badge status-${dl.status}" style="font-size:10px;padding:1px 6px">${t(`st_${dl.status}`)}</span>` : `<span class="fmt-badge">${escapeHtml(dl.format)}</span>`;
          return `
            <div class="photo-card dl-row" data-row-id="${dl.id}" data-photo-id="${dl.id}">
              ${cachedSrc ? `<img data-photo-img="${dl.id}" src="${escapeHtml(cachedSrc)}" alt="${escapeHtml(dl.title)}" />` : `<div class="photo-placeholder"><i data-lucide="image"></i></div>`}
              <div class="photo-actions">${buildActionButtons(dl)}</div>
              <div class="photo-overlay">
                <span class="photo-name" title="${escapeHtml(dl.title)}">${escapeHtml(dl.title)}</span>
                ${badge}
              </div>
            </div>
          `;
        })
        .join("");
      if (window.lucide) lucide.createIcons();
      for (const dl of items) {
        const imgEl = photosGrid.querySelector(`img[data-photo-img="${dl.id}"]`);
        if (imgEl && !imageDataCache.has(dl.id) && dl.status === "completed") {
          hydratePhotoSrc(dl, imgEl);
        }
      }
      return;
    }

    const body = document.getElementById("homeTableBody");
    const sig = `${currentLang()}|${state.homeFilter}|${state.homeSort}|${q}|` + items.map((d) => `${d.id}:${d.status}:${d.format}:${d.title}`).join(",");

    if (sig === lastHomeSig) {
      // Fast in-place update for active progress/speed/ETA without rebuilding DOM
      for (const dl of items) {
        if (dl.status !== "downloading" && dl.status !== "fetching") continue;
        const row = body.querySelector(`.dl-row[data-row-id="${dl.id}"]`);
        if (!row) continue;
        const sizeLabel = dl.size_bytes > 0 ? `${formatBytes(dl.downloaded_bytes)} / ${formatBytes(dl.size_bytes)}` : formatBytes(dl.size_bytes);
        const pct = Number(dl.progress || 0).toFixed(1);
        const elSize = row.querySelector(".js-size");
        const elPct = row.querySelector(".js-pct");
        const elFill = row.querySelector(".js-fill");
        const elSpeed = row.querySelector(".js-speed");
        const elEta = row.querySelector(".js-eta");
        if (elSize) elSize.textContent = sizeLabel;
        if (elPct) elPct.textContent = `${pct}%`;
        if (elFill) elFill.style.width = `${Math.min(100, Math.max(0, dl.progress || 0))}%`;
        if (elSpeed) elSpeed.textContent = formatSpeed(dl.speed_bps);
        if (elEta) elEta.textContent = formatEta(dl.eta_seconds);
      }
      return;
    }

    lastHomeSig = sig;
    if (items.length === 0) {
      body.innerHTML = `<div class="empty-state"><i data-lucide="inbox"></i><strong>${t("empty_home_title")}</strong><span>${t("empty_home_sub")}</span></div>`;
      if (window.lucide) lucide.createIcons();
      return;
    }

    body.innerHTML = items
      .map((dl) => {
        const subText = dl.status === "failed" && dl.error ? escapeHtml(dl.error) : escapeHtml(dl.filename || dl.creator || "");
        const subClass = dl.status === "failed" && dl.error ? "dl-sub error-text" : "dl-sub";
        const sizeLabel =
          dl.status === "downloading" && dl.size_bytes > 0
            ? `${formatBytes(dl.downloaded_bytes)} / ${formatBytes(dl.size_bytes)}`
            : formatBytes(dl.size_bytes);
        const pct = Number(dl.progress || 0).toFixed(1);
        const statusLabel = t(`st_${dl.status}`);
        const activeClass = dl.status === "downloading" ? "is-active" : "";

        return `
          <div class="dl-row home-grid ${activeClass}" data-row-id="${dl.id}">
            <div class="cell-name">
              ${renderThumb(dl)}
              <div class="name-meta">
                <div class="dl-title" title="${escapeHtml(dl.title)}">${escapeHtml(dl.title)}</div>
                <div class="${subClass}" title="${subText}">${subText}</div>
              </div>
            </div>
            <div class="cell-platform">
              ${renderPlatformIcon(dl.platform)}
              <span>${escapeHtml(dl.platform)}</span>
            </div>
            <div><span class="fmt-badge">${escapeHtml(dl.format)}</span></div>
            <div class="tabular js-size" style="font-size:12px;color:var(--text-secondary)">${sizeLabel}</div>
            <div class="cell-progress">
              <div class="prog-top">
                <span class="tabular js-pct">${pct}%</span>
              </div>
              <div class="prog-track">
                <div class="prog-fill js-fill ${dl.status}" style="width:${Math.min(100, Math.max(0, dl.progress || 0))}%"></div>
              </div>
            </div>
            <div class="tabular js-speed" style="font-size:12px;color:var(--text-secondary)">${formatSpeed(dl.speed_bps)}</div>
            <div class="tabular js-eta" style="font-size:12px;color:var(--text-secondary)">${formatEta(dl.eta_seconds)}</div>
            <div><span class="status-badge status-${dl.status}"><span class="s-dot"></span>${statusLabel}</span></div>
            <div class="cell-actions">${buildActionButtons(dl)}</div>
          </div>
        `;
      })
      .join("");
    if (window.lucide) lucide.createIcons();
  }

  function renderQueue(snap) {
    const queueItems = snap.downloads
      .filter((d) => ["downloading", "fetching", "queued", "paused"].includes(d.status))
      .sort((a, b) => (a.queue_order || 9999) - (b.queue_order || 9999));

    const body = document.getElementById("queueTableBody");
    const sig = `${currentLang()}|` + queueItems.map((d, i) => `${i}:${d.id}:${d.status}:${Math.round(d.progress || 0)}`).join(",");
    if (sig === lastQueueSig) return;
    lastQueueSig = sig;

    if (queueItems.length === 0) {
      body.innerHTML = `<div class="empty-state"><i data-lucide="list-ordered"></i><strong>${t("empty_queue_title")}</strong><span>${t("empty_queue_sub")}</span></div>`;
      if (window.lucide) lucide.createIcons();
      return;
    }

    body.innerHTML = queueItems
      .map((dl, idx) => {
        const isProc = dl.status === "downloading" || dl.status === "fetching";
        const qStatusClass = isProc ? "status-processing" : dl.status === "paused" ? "status-paused" : "status-waiting";
        const qStatusText = isProc ? t("st_processing") : dl.status === "paused" ? t("st_paused") : t("st_waiting");

        return `
          <div class="dl-row queue-grid ${isProc ? "is-active" : ""}" draggable="true" data-queue-id="${dl.id}">
            <div class="queue-pos tabular">
              <i data-lucide="grip-vertical"></i>
              <span>#${idx + 1}</span>
            </div>
            <div class="cell-name">
              ${renderThumb(dl)}
              <div class="name-meta">
                <div class="dl-title">${escapeHtml(dl.title)}</div>
                <div class="dl-sub">${escapeHtml(dl.filename)} • ${Number(dl.progress || 0).toFixed(1)}%</div>
              </div>
            </div>
            <div class="cell-platform">
              ${renderPlatformIcon(dl.platform)}
              <span>${escapeHtml(dl.platform)}</span>
            </div>
            <div><span class="fmt-badge">${escapeHtml(dl.format)}</span></div>
            <div class="tabular" style="font-size:12px;color:var(--text-secondary)">${formatBytes(dl.size_bytes)}</div>
            <div><span class="status-badge ${qStatusClass}"><span class="s-dot"></span>${qStatusText}</span></div>
            <div class="cell-actions">${buildActionButtons(dl)}</div>
          </div>
        `;
      })
      .join("");

    attachQueueDragHandlers();
    if (window.lucide) lucide.createIcons();
  }

  function renderHistory(snap) {
    const q = state.searchQuery.trim().toLowerCase();
    let items = snap.history || [];
    if (q) {
      items = items.filter((h) => (h.title || "").toLowerCase().includes(q) || (h.platform || "").toLowerCase().includes(q));
    }

    const body = document.getElementById("historyTableBody");
    const sig = `${currentLang()}|${q}|` + items.map((h) => h.id).join(",");
    if (sig === lastHistorySig) return;
    lastHistorySig = sig;

    if (items.length === 0) {
      body.innerHTML = `<div class="empty-state"><i data-lucide="history"></i><strong>${t("empty_history_title")}</strong><span>${t("empty_history_sub")}</span></div>`;
      if (window.lucide) lucide.createIcons();
      return;
    }

    body.innerHTML = items
      .map((h) => {
        const statusLabel = t(`st_${h.status || "completed"}`);
        return `
          <div class="dl-row history-grid">
            <div class="cell-name">
              <div class="thumb-box"><i data-lucide="file"></i></div>
              <div class="name-meta">
                <div class="dl-title">${escapeHtml(h.title)}</div>
                <div class="dl-sub">${escapeHtml(h.url)}</div>
              </div>
            </div>
            <div class="cell-platform">
              ${renderPlatformIcon(h.platform)}
              <span>${escapeHtml(h.platform)}</span>
            </div>
            <div><span class="fmt-badge">${escapeHtml(h.format)}</span></div>
            <div class="tabular" style="font-size:12px;color:var(--text-secondary)">${formatBytes(h.size_bytes)}</div>
            <div><span class="status-badge status-${h.status}"><span class="s-dot"></span>${statusLabel}</span></div>
            <div class="tabular" style="font-size:12px;color:var(--text-secondary)">${formatTime(h.timestamp)}</div>
            <div class="cell-actions">
              <button class="icon-btn" data-readd-url="${escapeHtml(h.url)}" data-tooltip="Re-add URL"><i data-lucide="rotate-cw"></i></button>
            </div>
          </div>
        `;
      })
      .join("");
    if (window.lucide) lucide.createIcons();
  }

  function populateSettingsForm(settings, appInfo) {
    document.getElementById("set-launchOnStartup").checked = !!settings.general.launchOnStartup;
    document.getElementById("set-minimizeToTray").checked = settings.general.minimizeToTray !== false;
    document.getElementById("set-clipboardMonitor").checked = !!settings.general.clipboardMonitor;
    document.getElementById("set-confirmClearAll").checked = !!settings.general.confirmClearAll;
    const savedLang = settings.general.language || "English";
    document.getElementById("set-language").value = (savedLang === "Français" || savedLang === "العربية") ? savedLang : "English";

    document.getElementById("set-outputFolder").value = settings.downloads.outputFolder || "";
    document.getElementById("set-maxConcurrent").value = settings.downloads.maxConcurrent || 2;
    document.getElementById("set-speedLimitKbps").value = settings.downloads.speedLimitKbps || 0;
    document.getElementById("set-autoRetryCount").value = settings.downloads.autoRetryCount ?? 2;
    document.getElementById("set-proxyUrl").value = settings.downloads.proxyUrl || "";
    const exclEl = document.getElementById("set-excludedDomains");
    if (exclEl) exclEl.value = settings.downloads.excludedDomains || "";

    document.getElementById("set-defaultFormat").value = settings.formats.defaultFormat || "MP4";
    document.getElementById("set-defaultQuality").value = settings.formats.defaultQuality || "1080p";
    document.getElementById("set-embedMetadata").checked = !!settings.formats.embedMetadata;
    document.getElementById("set-embedThumbnail").checked = !!settings.formats.embedThumbnail;

    document.getElementById("set-autoStartQueue").checked = !!settings.queue.autoStartQueue;
    document.getElementById("set-autoResumeOnStartup").checked = settings.queue.autoResumeOnStartup !== false;
    document.getElementById("set-maxQueueSize").value = settings.queue.maxQueueSize || 100;
    document.getElementById("set-onCompleteAction").value = settings.queue.onCompleteAction || "None";

    document.getElementById("set-notifyOnComplete").checked = !!settings.notifications.notifyOnComplete;
    document.getElementById("set-notifyOnError").checked = !!settings.notifications.notifyOnError;
    document.getElementById("set-playSound").checked = !!settings.notifications.playSound;

    document.getElementById("set-theme").value = settings.appearance.theme || "dark";
    document.getElementById("set-showThumbnails").checked = !!settings.appearance.showThumbnails;
    document.getElementById("set-autoCleanTemp").checked = !!settings.storage.autoCleanTemp;

    if (appInfo) {
      document.getElementById("aboutMeta").textContent = `Version ${appInfo.version} • ${appInfo.build} • yt-dlp ${appInfo.ytDlpVersion}`;
    }
  }

  async function refreshStorageInfo() {
    if (!api()) return;
    const info = await api().get_storage_info();
    document.getElementById("storageFolderPath").textContent = info.outputFolder || "—";
    document.getElementById("storageUsedBadge").textContent = `${formatBytes(info.folderBytes)} • ${info.fileCount} files`;
    document.getElementById("storageDiskFree").textContent = `${formatBytes(info.diskFree)} free of ${formatBytes(info.diskTotal)}`;
  }

  function attachQueueDragHandlers() {
    const rows = document.querySelectorAll("#queueTableBody .dl-row[draggable='true']");
    rows.forEach((row) => {
      row.addEventListener("dragstart", (e) => {
        state.draggedId = row.getAttribute("data-queue-id");
        row.classList.add("dragging");
        e.dataTransfer.effectAllowed = "move";
      });
      row.addEventListener("dragend", () => {
        row.classList.remove("dragging");
        document.querySelectorAll(".dl-row.drag-over").forEach((r) => r.classList.remove("drag-over"));
      });
      row.addEventListener("dragover", (e) => {
        e.preventDefault();
        if (row.getAttribute("data-queue-id") !== state.draggedId) {
          row.classList.add("drag-over");
        }
      });
      row.addEventListener("dragleave", () => row.classList.remove("drag-over"));
      row.addEventListener("drop", async (e) => {
        e.preventDefault();
        row.classList.remove("drag-over");
        const targetId = row.getAttribute("data-queue-id");
        if (!state.draggedId || !targetId || state.draggedId === targetId) return;

        const allRows = [...document.querySelectorAll("#queueTableBody .dl-row[data-queue-id]")];
        const ids = allRows.map((r) => r.getAttribute("data-queue-id"));
        const fromIdx = ids.indexOf(state.draggedId);
        const toIdx = ids.indexOf(targetId);
        if (fromIdx === -1 || toIdx === -1) return;

        ids.splice(fromIdx, 1);
        ids.splice(toIdx, 0, state.draggedId);
        if (api()) {
          await api().reorder_queue(ids);
          await refreshSnapshot();
          showToast("Queue order updated");
        }
      });
    });
  }

  let initialSettingsLoaded = false;

  let pollTimer = null;
  let snapshotInFlight = false;

  async function refreshSnapshot() {
    if (!api() || snapshotInFlight) return;
    snapshotInFlight = true;
    try {
      const snap = await api().get_snapshot();
      state.snapshot = snap;

      if (!initialSettingsLoaded) {
        applyTheme(snap.settings.appearance.theme);
        applyLanguage(snap.settings.general.language);
        populateSettingsForm(snap.settings, snap.app);
        initialSettingsLoaded = true;
      }

      renderCountsAndStatus(snap);
      if (state.activeView === "home") renderHome(snap);
      else if (state.activeView === "queue") renderQueue(snap);
      else if (state.activeView === "history") renderHistory(snap);
    } catch (err) {
      console.error(err);
    } finally {
      snapshotInFlight = false;
    }
  }

  async function pollLoop() {
    await refreshSnapshot();
    const isActive = (state.snapshot?.counts?.active || 0) > 0;
    pollTimer = setTimeout(pollLoop, isActive ? 600 : 2500);
  }

  function setActiveSidebarItem(selectorAttr, value) {
    document.querySelectorAll(".ab-sidebar .side-item").forEach((el) => {
      el.classList.toggle("active", el.getAttribute(selectorAttr) === value);
    });
  }

  function switchView(viewName) {
    state.activeView = viewName;
    document.querySelectorAll(".view-section").forEach((s) => {
      s.classList.toggle("active", s.id === `view-${viewName}`);
    });
    if (viewName === "home") {
      setActiveSidebarItem("data-filter", state.homeFilter);
    } else {
      setActiveSidebarItem("data-nav", viewName);
    }

    if (viewName === "settings" && state.snapshot) {
      populateSettingsForm(state.snapshot.settings, state.snapshot.app);
      refreshStorageInfo();
    } else if (state.snapshot) {
      refreshSnapshot();
    }
  }

  // ---------- Add URL Modal (Instant Analyze + Audio Hides Quality) ----------
  let analyzeTimer = null;
  let analyzeSeq = 0;
  let lastAnalyzedUrl = "";

  function syncQualityVisibility() {
    const fmt = (document.getElementById("addFormat").value || "").toUpperCase();
    const isImg = IMAGE_FORMATS.has(fmt);
    const hideQuality = AUDIO_FORMATS.has(fmt) || isImg;
    const qualityField = document.getElementById("qualityField");
    const clipRangeField = document.getElementById("clipRangeField");
    const formGrid = document.getElementById("addFormGrid");

    if (qualityField) qualityField.style.display = hideQuality ? "none" : "";
    if (clipRangeField) clipRangeField.style.display = isImg ? "none" : "";
    if (formGrid) formGrid.classList.toggle("one-col", hideQuality);
  }

  function openAddUrlModal(prefillUrl = "") {
    const modal = document.getElementById("addUrlModal");
    const card = document.getElementById("addUrlModalCard");
    if (card) {
      const savedW = parseInt(localStorage.getItem("echo_add_modal_width") || "0", 10);
      if (savedW >= 480) {
        card.style.width = `${Math.min(savedW, Math.max(480, window.innerWidth - 32))}px`;
      }
    }
    modal.classList.add("open");
    const inp = document.getElementById("addUrlInput");
    inp.value = prefillUrl;
    state.analyzedMeta = null;
    lastAnalyzedUrl = "";
    document.getElementById("addClipStart").value = "";
    document.getElementById("addClipEnd").value = "";

    const defFmt = state.snapshot?.settings?.formats?.defaultFormat || "MP4";
    setFormatOptions(false, defFmt);
    if (state.snapshot?.settings) {
      document.getElementById("addQuality").value = state.snapshot.settings.formats.defaultQuality || "1080p";
      document.getElementById("addOutputFolder").value = state.snapshot.settings.downloads.outputFolder || "";
    }

    document.getElementById("previewTitle").textContent = "Paste a URL to auto-detect media";
    document.getElementById("previewDesc").textContent = "Supports YouTube, Vimeo, TikTok, SoundCloud, Twitch, X, and direct HTTP file links.";
    document.getElementById("previewThumb").innerHTML = `<i data-lucide="film"></i>`;
    document.getElementById("chipPlatform").querySelector("span").textContent = "Auto-detect";
    document.getElementById("chipCreator").querySelector("span").textContent = "—";
    document.getElementById("chipDuration").querySelector("span").textContent = "00:00";
    const dlThumbBtn = document.getElementById("btnDownloadThumb");
    if (dlThumbBtn) dlThumbBtn.style.display = "none";
    lucide.createIcons();
    setTimeout(() => inp.focus(), 50);
    if (prefillUrl) analyzeCurrentUrl();
  }

  window.__echoOpenAddUrl = (url) => openAddUrlModal(url || "");
  window.__echoRefreshSnapshot = () => refreshSnapshot();

  function closeAddUrlModal() {
    clearTimeout(analyzeTimer);
    document.getElementById("addUrlModal").classList.remove("open");
  }

  function scheduleInstantAnalyze(immediate = false) {
    clearTimeout(analyzeTimer);
    const url = document.getElementById("addUrlInput").value.trim();
    if (!url) {
      lastAnalyzedUrl = "";
      state.analyzedMeta = null;
      setFormatOptions(false, state.snapshot?.settings?.formats?.defaultFormat || "MP4");
      document.getElementById("previewTitle").textContent = "Paste a URL to auto-detect media";
      document.getElementById("previewDesc").textContent = "Supports YouTube, Vimeo, TikTok, SoundCloud, Twitch, X, and direct HTTP file links.";
      document.getElementById("previewThumb").innerHTML = `<i data-lucide="film"></i>`;
      document.getElementById("chipPlatform").querySelector("span").textContent = "Auto-detect";
      document.getElementById("chipCreator").querySelector("span").textContent = "—";
      document.getElementById("chipDuration").querySelector("span").textContent = "00:00";
      const dlThumbBtn = document.getElementById("btnDownloadThumb");
      if (dlThumbBtn) dlThumbBtn.style.display = "none";
      lucide.createIcons();
      return;
    }
    if (/\.(png|jpe?g|webp|gif|bmp|svg|avif|ico)(\?.*)?$/i.test(url)) {
      const m = url.match(/\.([a-z0-9]+)(?:\?.*)?$/i);
      setFormatOptions(true, m ? m[1].toUpperCase() : "PNG");
    }
    if (url === lastAnalyzedUrl) return;
    analyzeTimer = setTimeout(() => analyzeCurrentUrl(), immediate ? 10 : 320);
  }

  async function analyzeCurrentUrl() {
    const url = document.getElementById("addUrlInput").value.trim();
    if (!url || !api()) return;

    const seq = ++analyzeSeq;
    lastAnalyzedUrl = url;
    document.getElementById("previewTitle").textContent = "Analyzing URL...";
    document.getElementById("previewDesc").textContent = "Fetching media metadata and stream details...";

    try {
      const res = await api().analyze_url(url);
      if (seq !== analyzeSeq) return;
      if (res.ok) {
        state.analyzedMeta = res;
        document.getElementById("previewTitle").textContent = res.title || "Untitled Media";
        document.getElementById("previewDesc").textContent = res.description || "Ready to download.";
        document.getElementById("chipPlatform").querySelector("span").textContent = res.platform || "Direct HTTP";
        document.getElementById("chipCreator").querySelector("span").textContent = res.creator || "—";
        document.getElementById("chipDuration").querySelector("span").textContent = res.duration || "—";

        const thumbBox = document.getElementById("previewThumb");
        if (res.thumbnail) {
          thumbBox.innerHTML = `<img src="${escapeHtml(res.thumbnail)}" alt="" />`;
        } else {
          thumbBox.innerHTML = `<i data-lucide="film"></i>`;
        }
        const isImg = Boolean(res.is_image || (res.suggestedFormat && IMAGE_FORMATS.has(res.suggestedFormat.toUpperCase()) && res.suggestedFormat.toUpperCase() !== "PDF"));
        setFormatOptions(isImg, res.suggestedFormat || (isImg ? "PNG" : "MP4"));
        const dlThumbBtn = document.getElementById("btnDownloadThumb");
        if (dlThumbBtn) {
          dlThumbBtn.style.display = res.thumbnail && !isImg ? "inline-flex" : "none";
        }
      } else {
        document.getElementById("previewTitle").textContent = "Unable to preview URL";
        document.getElementById("previewDesc").textContent = res.error || "Check the link and try again.";
        const dlThumbBtn = document.getElementById("btnDownloadThumb");
        if (dlThumbBtn) dlThumbBtn.style.display = "none";
      }
    } finally {
      if (seq === analyzeSeq) lucide.createIcons();
    }
  }

  function inferThumbFormat(thumbUrl) {
    const m = (thumbUrl || "").split("?")[0].match(/\.([a-z0-9]+)$/i);
    if (m) {
      const ext = m[1].toUpperCase();
      if (ext === "JPEG") return "JPG";
      if (IMAGE_FORMATS.has(ext) && ext !== "PDF") return ext;
    }
    return "JPG";
  }

  let pendingDuplicate = null;

  async function submitDownload(startNow, dupAction = "ask", overridePayload = null) {
    const url = overridePayload ? overridePayload.url : document.getElementById("addUrlInput").value.trim();
    if (!url) {
      showToast("Please enter a URL");
      return;
    }
    const meta = state.analyzedMeta || {};
    const fmt = overridePayload ? overridePayload.format : document.getElementById("addFormat").value;
    const payload = overridePayload
      ? { ...overridePayload, duplicate_action: dupAction }
      : {
          url,
          title: meta.title || url.split("/").pop() || "New Download",
          platform: meta.platform || "",
          thumbnail: meta.thumbnail || "",
          creator: meta.creator || "",
          duration: meta.duration || "—",
          size_bytes: meta.size_bytes || 0,
          format: fmt,
          quality: document.getElementById("addQuality").value,
          mode: AUDIO_FORMATS.has(fmt.toUpperCase()) ? "audio" : "video+audio",
          clip_start: document.getElementById("addClipStart").value.trim(),
          clip_end: document.getElementById("addClipEnd").value.trim(),
          output_folder: document.getElementById("addOutputFolder").value,
          duplicate_action: dupAction,
        };

    const res = await api().add_download(payload, startNow);
    if (res.ok) {
      pendingDuplicate = null;
      document.getElementById("duplicateModal").classList.remove("open");
      closeAddUrlModal();
      switchView("home");
      await refreshSnapshot();
      showToast(startNow ? t("toast_dl_started") : t("toast_dl_queued"));
    } else if (res.duplicate) {
      pendingDuplicate = { payload, startNow };
      document.getElementById("dupMessage").textContent =
        res.reason === "file"
          ? `File already exists: "${res.existing_filepath}"`
          : `URL already exists in downloads: "${res.existing_title}"`;
      document.getElementById("duplicateModal").classList.add("open");
      if (window.lucide) lucide.createIcons();
    } else {
      showToast(res.error || "Failed to add download");
    }
  }

  function bindEvents() {
    document.getElementById("btnMinimize").addEventListener("click", () => api()?.window_minimize());
    document.getElementById("btnMaximize").addEventListener("click", () => api()?.window_toggle_maximize());
    document.getElementById("btnClose").addEventListener("click", () => api()?.window_close());

    document.getElementById("btnThemeToggle").addEventListener("click", async () => {
      const current = document.documentElement.getAttribute("data-theme") || "dark";
      const next = current === "dark" ? "light" : "dark";
      applyTheme(next);
      document.getElementById("set-theme").value = next;
      if (api()) {
        await api().update_settings({ appearance: { theme: next } });
      }
    });

    // Sidebar status & dynamic platform category filters (delegated)
    document.querySelector(".ab-sidebar").addEventListener("click", (e) => {
      const filterBtn = e.target.closest(".side-item[data-filter]");
      if (filterBtn) {
        const clicked = filterBtn.getAttribute("data-filter");
        state.homeFilter = (state.activeView === "home" && state.homeFilter === clicked && clicked !== "all") ? "all" : clicked;
        switchView("home");
        return;
      }
      const navBtn = e.target.closest(".side-item[data-nav]");
      if (navBtn) {
        switchView(navBtn.getAttribute("data-nav"));
      }
    });

    // Toolbar actions
    document.getElementById("btnOpenAddUrl").addEventListener("click", () => openAddUrlModal());
    document.getElementById("btnResumeAll").addEventListener("click", async () => {
      await api()?.resume_all();
      await refreshSnapshot();
      showToast(t("toast_resumed_all"));
    });
    document.getElementById("btnStopAll").addEventListener("click", async () => {
      await api()?.stop_all();
      await refreshSnapshot();
      showToast("All active downloads paused");
    });
    document.getElementById("btnClearAll").addEventListener("click", async () => {
      await api()?.clear_all();
      await refreshSnapshot();
      showToast("Download list cleared");
    });
    document.getElementById("btnClearCompleted").addEventListener("click", async () => {
      await api()?.clear_completed();
      await refreshSnapshot();
      showToast("Completed downloads cleared");
    });
    document.getElementById("btnClearErrors").addEventListener("click", async () => {
      await api()?.clear_errors();
      await refreshSnapshot();
      showToast("Failed and cancelled items cleared");
    });

    document.getElementById("globalSearch").addEventListener("input", (e) => {
      state.searchQuery = e.target.value;
      if (state.snapshot) {
        if (state.activeView === "home") renderHome(state.snapshot);
        else if (state.activeView === "history") renderHistory(state.snapshot);
      }
    });

    document.getElementById("homeSort").addEventListener("change", (e) => {
      state.homeSort = e.target.value;
      if (state.snapshot && state.activeView === "home") {
        renderHome(state.snapshot);
      }
    });

    document.getElementById("btnClearHistory").addEventListener("click", async () => {
      await api()?.clear_history();
      await refreshSnapshot();
      showToast("History cleared");
    });

    document.getElementById("btnStartQueueAll").addEventListener("click", async () => {
      await api()?.resume_all();
      await refreshSnapshot();
      showToast(t("toast_queue_resumed"));
    });

    // Shared action executor (inline buttons + right-click context menu)
    async function handleRowAction(act, id) {
      if (!api() || !id) return;
      const dl = state.snapshot?.downloads?.find((d) => d.id === id);

      if (act === "pause") await api().pause_download(id);
      else if (act === "resume" || act === "start") await api().resume_download(id);
      else if (act === "cancel") await api().cancel_download(id);
      else if (act === "retry") await api().retry_download(id);
      else if (act === "delete") {
        if (dl) openDeleteConfirmModal(dl);
        return;
      } else if (act === "delete-list") {
        await api().delete_download(id, false);
        showToast("Removed from list");
      } else if (act === "delete-completely") {
        const res = await api().delete_download(id, true);
        showToast(res?.deleted_file ? "Deleted from list and disk" : "Removed from list");
      } else if (act === "open-file") {
        const res = await api().open_file(id);
        if (!res.ok) showToast(res.error || "File not found on disk");
      } else if (act === "open-folder") {
        const res = await api().open_folder(id);
        if (!res.ok) showToast(res.error || "Folder not found");
      } else if (act === "copy-url") {
        if (dl?.url) {
          try {
            await navigator.clipboard.writeText(dl.url);
            showToast("URL copied to clipboard");
          } catch {
            showToast("Could not copy URL");
          }
        }
      } else if (act === "download-thumb") {
        if (dl?.thumbnail) {
          await submitDownload(true, "auto_rename", {
            url: dl.thumbnail,
            title: `${dl.title || "Media"} (Thumbnail)`,
            platform: dl.platform || "",
            thumbnail: dl.thumbnail,
            creator: dl.creator || "",
            duration: "—",
            size_bytes: 0,
            format: inferThumbFormat(dl.thumbnail),
            quality: "Original",
            mode: "image",
            output_folder: dl.output_folder || state.snapshot?.settings?.downloads?.outputFolder || "",
          });
          return;
        }
      } else if (act === "rename") {
        if (dl) openRenameModal(dl);
        return;
      } else if (act === "update-url") {
        if (dl) openUpdateUrlModal(dl);
        return;
      } else if (act === "checksum") {
        await openChecksumModal(id);
        return;
      } else if (act === "send-phone") {
        await openQrShareModal(id);
        return;
      } else if (act === "convert-image") {
        if (dl) openConvertImageModal(dl);
        return;
      } else if (act === "strip-exif") {
        const res = await api().strip_image_exif(id);
        if (res.ok) {
          imageDataCache.delete(id);
          lastHomeSig = null;
          showToast(`EXIF stripped (${formatBytes(res.size_bytes)})`);
        } else {
          showToast(res.error || "Failed to strip EXIF");
        }
      } else if (act === "change-location") {
        const pick = await api().pick_folder();
        if (pick && pick.ok && pick.path) {
          const res = await api().change_location(id, pick.path);
          if (res.ok) showToast("File location updated");
          else showToast(res.error || "Failed to change location");
        }
      }
      await refreshSnapshot();
    }

    // Delete Confirmation Modal helpers
    let deleteTargetId = null;
    function openDeleteConfirmModal(dl) {
      deleteTargetId = dl.id;
      const modal = document.getElementById("deleteConfirmModal");
      const msg = document.getElementById("deleteConfirmMsg");
      if (msg) {
        msg.textContent = `"${dl.title || dl.filename || "Download"}" — ${t("modal_del_desc")}`;
      }
      modal.classList.add("open");
      if (window.lucide) lucide.createIcons();
    }
    function closeDeleteConfirmModal() {
      deleteTargetId = null;
      document.getElementById("deleteConfirmModal").classList.remove("open");
    }

    // Rename Modal helpers
    let renameTargetId = null;
    function openRenameModal(dl) {
      renameTargetId = dl.id;
      const modal = document.getElementById("renameModal");
      const inp = document.getElementById("renameInput");
      inp.value = dl.title || "";
      modal.classList.add("open");
      setTimeout(() => {
        inp.focus();
        inp.select();
      }, 40);
    }
    function closeRenameModal() {
      renameTargetId = null;
      document.getElementById("renameModal").classList.remove("open");
    }
    async function confirmRename() {
      if (!renameTargetId || !api()) return;
      const val = document.getElementById("renameInput").value.trim();
      if (!val) {
        showToast("Name cannot be empty");
        return;
      }
      const res = await api().rename_download(renameTargetId, val);
      if (res.ok) {
        closeRenameModal();
        await refreshSnapshot();
        showToast("Renamed successfully");
      } else {
        showToast(res.error || "Rename failed");
      }
    }

    document.getElementById("btnCloseRenameModal").addEventListener("click", closeRenameModal);
    document.getElementById("btnCancelRename").addEventListener("click", closeRenameModal);
    document.getElementById("btnConfirmRename").addEventListener("click", confirmRename);
    document.getElementById("renameModal").addEventListener("click", (e) => {
      if (e.target.id === "renameModal") closeRenameModal();
    });
    document.getElementById("renameInput").addEventListener("keydown", (e) => {
      if (e.key === "Enter") confirmRename();
      else if (e.key === "Escape") closeRenameModal();
    });

    // Duplicate Detection Modal
    const closeDupModal = () => {
      pendingDuplicate = null;
      document.getElementById("duplicateModal").classList.remove("open");
    };
    document.getElementById("btnCloseDupModal").addEventListener("click", closeDupModal);
    document.getElementById("btnDupCancel").addEventListener("click", closeDupModal);
    document.getElementById("duplicateModal").addEventListener("click", (e) => {
      if (e.target.id === "duplicateModal") closeDupModal();
    });
    document.getElementById("btnDupAutoRename").addEventListener("click", async () => {
      if (!pendingDuplicate) return;
      const { payload, startNow } = pendingDuplicate;
      await submitDownload(startNow, "auto_rename", payload);
    });
    document.getElementById("btnDupOverwrite").addEventListener("click", async () => {
      if (!pendingDuplicate) return;
      const { payload, startNow } = pendingDuplicate;
      await submitDownload(startNow, "overwrite", payload);
    });

    // Checksum Verifier Modal
    function updateChecksumMatch() {
      const expected = document.getElementById("csExpectedInput").value.trim().toLowerCase();
      const badge = document.getElementById("csMatchBadge");
      if (!expected) {
        badge.className = "status-badge status-queued";
        badge.textContent = "—";
        return;
      }
      const vals = [
        document.getElementById("csSha256").value.toLowerCase(),
        document.getElementById("csMd5").value.toLowerCase(),
        document.getElementById("csSha1").value.toLowerCase(),
      ];
      if (vals.includes(expected)) {
        badge.className = "status-badge status-completed";
        badge.textContent = "Match ✓";
      } else {
        badge.className = "status-badge status-failed";
        badge.textContent = "Mismatch ✗";
      }
    }

    async function openQrShareModal(dlId) {
      if (!api()) return;
      const res = await api().start_qr_share(dlId);
      if (!res || !res.ok) {
        showToast(res?.error || "Could not start Wi-Fi share");
        return;
      }
      document.getElementById("qrFileName").textContent = `${res.filename} (${formatBytes(res.size_bytes)})`;
      document.getElementById("qrCodeImg").src = res.qr_data_url;
      document.getElementById("qrShareUrl").value = res.url;
      document.getElementById("qrShareModal").classList.add("open");
      if (window.lucide) lucide.createIcons();
    }

    async function closeQrShareModal() {
      document.getElementById("qrShareModal").classList.remove("open");
      document.getElementById("qrCodeImg").src = "";
      await api()?.stop_qr_share();
    }

    async function openChecksumModal(dlId) {
      if (!api()) return;
      document.getElementById("csFileName").textContent = "Computing hashes...";
      document.getElementById("csSha256").value = "";
      document.getElementById("csMd5").value = "";
      document.getElementById("csSha1").value = "";
      document.getElementById("csExpectedInput").value = "";
      updateChecksumMatch();
      document.getElementById("checksumModal").classList.add("open");

      const res = await api().compute_checksum(dlId);
      if (res.ok) {
        document.getElementById("csFileName").textContent = `${res.filename} (${formatBytes(res.size_bytes)})`;
        document.getElementById("csSha256").value = res.sha256;
        document.getElementById("csMd5").value = res.md5;
        document.getElementById("csSha1").value = res.sha1;
      } else {
        document.getElementById("checksumModal").classList.remove("open");
        showToast(res.error || "Could not compute checksum");
      }
    }

    const closeCsModal = () => document.getElementById("checksumModal").classList.remove("open");
    document.getElementById("btnCloseChecksumModal").addEventListener("click", closeCsModal);
    document.getElementById("btnDoneChecksum").addEventListener("click", closeCsModal);
    document.getElementById("checksumModal").addEventListener("click", (e) => {
      if (e.target.id === "checksumModal") closeCsModal();
    });
    document.getElementById("btnCloseQrModal")?.addEventListener("click", closeQrShareModal);
    document.getElementById("btnDoneQrModal")?.addEventListener("click", closeQrShareModal);
    document.getElementById("qrShareModal")?.addEventListener("click", (e) => {
      if (e.target.id === "qrShareModal") closeQrShareModal();
    });
    document.getElementById("btnCopyQrUrl")?.addEventListener("click", async () => {
      const val = document.getElementById("qrShareUrl")?.value;
      if (val) {
        await navigator.clipboard.writeText(val);
        showToast(t("toast_copied"));
      }
    });
    document.getElementById("csExpectedInput").addEventListener("input", updateChecksumMatch);
    document.querySelectorAll("[data-copy-cs]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const val = document.getElementById(btn.getAttribute("data-copy-cs")).value;
        if (!val) return;
        try {
          await navigator.clipboard.writeText(val);
          showToast("Hash copied to clipboard");
        } catch {
          showToast("Copy failed");
        }
      });
    });

    // Convert Image Modal
    let convertTargetId = null;
    function openConvertImageModal(dl) {
      convertTargetId = dl.id;
      document.getElementById("convFileName").textContent = dl.filename || dl.title || "Image";
      const curFmt = (dl.format || "PNG").toUpperCase();
      document.getElementById("convTargetFormat").value = curFmt === "PNG" ? "JPG" : "PNG";
      document.getElementById("convertImageModal").classList.add("open");
    }
    const closeConvertModal = () => {
      convertTargetId = null;
      document.getElementById("convertImageModal").classList.remove("open");
    };
    document.getElementById("btnCloseConvertModal").addEventListener("click", closeConvertModal);
    document.getElementById("btnCancelConvert").addEventListener("click", closeConvertModal);
    document.getElementById("convertImageModal").addEventListener("click", (e) => {
      if (e.target.id === "convertImageModal") closeConvertModal();
    });
    document.getElementById("btnConfirmConvert").addEventListener("click", async () => {
      if (!convertTargetId || !api()) return;
      const fmt = document.getElementById("convTargetFormat").value;
      const res = await api().convert_image(convertTargetId, fmt);
      if (res.ok) {
        closeConvertModal();
        lastHomeSig = null;
        await refreshSnapshot();
        showToast(`Converted to ${res.filename}`);
      } else {
        showToast(res.error || "Conversion failed");
      }
    });

    // Update Expired Download URL Modal
    let updateUrlTargetId = null;
    function openUpdateUrlModal(dl) {
      updateUrlTargetId = dl.id;
      const modal = document.getElementById("updateUrlModal");
      const inp = document.getElementById("updUrlInput");
      inp.value = dl.url || "";
      modal.classList.add("open");
      setTimeout(() => {
        inp.focus();
        inp.select();
      }, 40);
    }
    const closeUpdUrlModal = () => {
      updateUrlTargetId = null;
      document.getElementById("updateUrlModal").classList.remove("open");
    };
    async function confirmUpdateUrl() {
      if (!updateUrlTargetId || !api()) return;
      const newUrl = document.getElementById("updUrlInput").value.trim();
      if (!newUrl) {
        showToast("Please enter a URL");
        return;
      }
      const res = await api().update_download_url(updateUrlTargetId, newUrl);
      if (res.ok) {
        closeUpdUrlModal();
        await refreshSnapshot();
        showToast(t("toast_dl_started"));
      } else {
        showToast(res.error || "Failed to update URL");
      }
    }
    document.getElementById("btnCloseUpdUrlModal").addEventListener("click", closeUpdUrlModal);
    document.getElementById("btnCancelUpdUrl").addEventListener("click", closeUpdUrlModal);
    document.getElementById("btnConfirmUpdUrl").addEventListener("click", confirmUpdateUrl);
    document.getElementById("updateUrlModal").addEventListener("click", (e) => {
      if (e.target.id === "updateUrlModal") closeUpdUrlModal();
    });
    document.getElementById("updUrlInput").addEventListener("keydown", (e) => {
      if (e.key === "Enter") confirmUpdateUrl();
      else if (e.key === "Escape") closeUpdUrlModal();
    });

    // Drag & Drop URL / .txt Batch Dropzone
    const dropOverlay = document.getElementById("dropOverlay");
    let dragDepth = 0;

    document.addEventListener("dragenter", (e) => {
      if (state.draggedId) return; // Ignore internal queue row reordering
      e.preventDefault();
      dragDepth++;
      dropOverlay.classList.add("open");
    });
    document.addEventListener("dragover", (e) => {
      if (state.draggedId) return;
      e.preventDefault();
    });
    document.addEventListener("dragleave", () => {
      if (state.draggedId) return;
      dragDepth = Math.max(0, dragDepth - 1);
      if (dragDepth === 0) dropOverlay.classList.remove("open");
    });
    document.addEventListener("drop", async (e) => {
      if (state.draggedId) return;
      e.preventDefault();
      dragDepth = 0;
      dropOverlay.classList.remove("open");

      const files = [...(e.dataTransfer?.files || [])];
      const txtFiles = files.filter((f) => f.name.toLowerCase().endsWith(".txt"));
      if (txtFiles.length > 0 && api()) {
        const urls = [];
        for (const f of txtFiles) {
          const text = await f.text();
          for (const line of text.split(/\r?\n/)) {
            const trimmed = line.trim();
            if (/^https?:\/\//i.test(trimmed)) urls.push(trimmed);
          }
        }
        if (urls.length > 0) {
          const res = await api().batch_add_urls(urls);
          await refreshSnapshot();
          showToast(`Queued ${res.added || urls.length} URL(s)`);
        } else {
          showToast("No valid URLs found in .txt file");
        }
        return;
      }

      const rawText = e.dataTransfer?.getData("text/uri-list") || e.dataTransfer?.getData("text/plain") || "";
      const urls = rawText
        .split(/\r?\n/)
        .map((l) => l.trim())
        .filter((l) => l && !l.startsWith("#") && /^https?:\/\//i.test(l));

      if (urls.length === 1) {
        openAddUrlModal(urls[0]);
      } else if (urls.length > 1 && api()) {
        const res = await api().batch_add_urls(urls);
        await refreshSnapshot();
        showToast(`Queued ${res.added || urls.length} URL(s)`);
      }
    });

    // Right-Click Context Menu
    const ctxMenu = document.getElementById("rowContextMenu");
    function closeContextMenu() {
      ctxMenu.classList.remove("open");
      ctxMenu.innerHTML = "";
    }

    function openContextMenu(dl, clientX, clientY) {
      const s = dl.status;
      const items = [];

      if (s === "completed") {
        items.push({ act: "open-file", icon: "external-link", label: t("act_open_file") });
        items.push({ act: "open-folder", icon: "folder-open", label: t("act_open_containing") });
        if (isImageDownload(dl)) {
          items.push({ act: "convert-image", icon: "repeat", label: t("act_convert_img") });
          items.push({ act: "strip-exif", icon: "eraser", label: t("act_strip_exif") });
        }
        items.push({ act: "send-phone", icon: "smartphone", label: t("act_send_phone") });
        items.push({ act: "checksum", icon: "shield-check", label: t("act_checksum") });
        items.push({ sep: true });
      } else {
        if (s === "downloading" || s === "fetching") {
          items.push({ act: "pause", icon: "pause", label: t("act_pause_dl") });
        } else if (s === "paused") {
          items.push({ act: "resume", icon: "play", label: t("act_resume_dl") });
        } else if (s === "queued") {
          items.push({ act: "start", icon: "play", label: t("act_start_now") });
        } else if (s === "failed" || s === "cancelled") {
          items.push({ act: "retry", icon: "rotate-cw", label: t("act_retry_dl") });
        }
        items.push({ act: "open-folder", icon: "folder-open", label: t("act_open_folder") });
        items.push({ sep: true });
      }

      items.push({ act: "rename", icon: "pencil", label: t("act_rename") });
      if (s === "paused" || s === "failed" || s === "cancelled") {
        items.push({ act: "update-url", icon: "refresh-cw", label: t("act_update_url") });
      }
      items.push({ act: "change-location", icon: "folder-input", label: t("act_change_loc") });
      if (dl.thumbnail && !isImageDownload(dl)) {
        items.push({ act: "download-thumb", icon: "image", label: t("act_dl_thumb") });
      }
      items.push({ act: "copy-url", icon: "copy", label: t("act_copy_url") });
      items.push({ sep: true });
      items.push({ act: "delete", icon: "trash-2", label: t("act_remove"), danger: true });

      ctxMenu.innerHTML = items
        .map((it) =>
          it.sep
            ? `<div class="ctx-sep"></div>`
            : `<button class="ctx-item ${it.danger ? "danger" : ""}" data-ctx-act="${it.act}" data-ctx-id="${dl.id}"><i data-lucide="${it.icon}"></i><span>${it.label}</span></button>`
        )
        .join("");

      ctxMenu.classList.add("open");
      if (window.lucide) lucide.createIcons();

      // Clamp menu inside viewport
      const rect = ctxMenu.getBoundingClientRect();
      const left = Math.min(clientX, window.innerWidth - rect.width - 8);
      const top = Math.min(clientY, window.innerHeight - rect.height - 8);
      ctxMenu.style.left = `${Math.max(8, left)}px`;
      ctxMenu.style.top = `${Math.max(8, top)}px`;
    }

    ctxMenu.addEventListener("click", async (e) => {
      const btn = e.target.closest("[data-ctx-act]");
      if (!btn) return;
      const act = btn.getAttribute("data-ctx-act");
      const id = btn.getAttribute("data-ctx-id");
      closeContextMenu();
      await handleRowAction(act, id);
    });

    document.querySelector(".main-content").addEventListener("contextmenu", (e) => {
      const row = e.target.closest(".dl-row[data-row-id], .dl-row[data-queue-id]");
      if (!row) return;
      e.preventDefault();
      const id = row.getAttribute("data-row-id") || row.getAttribute("data-queue-id");
      const dl = state.snapshot?.downloads?.find((d) => d.id === id);
      if (!dl) return;
      openContextMenu(dl, e.clientX, e.clientY);
    });

    document.addEventListener("click", (e) => {
      if (!e.target.closest("#rowContextMenu")) closeContextMenu();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape") closeContextMenu();
    });
    window.addEventListener("blur", closeContextMenu);

    // Photos App Lightbox Viewer
    let pvIndex = -1;
    function openPhotoViewer(dlId) {
      const idx = currentGalleryItems.findIndex((d) => d.id === dlId);
      if (idx === -1) return;
      pvIndex = idx;
      renderPhotoViewer();
      document.getElementById("photoViewerModal").classList.add("open");
      if (window.lucide) lucide.createIcons();
    }
    function renderPhotoViewer() {
      const dl = currentGalleryItems[pvIndex];
      if (!dl) return;
      document.getElementById("pvTitle").textContent = dl.title || dl.filename || "Image";
      document.getElementById("pvMeta").textContent = `${dl.format || "IMG"} • ${formatBytes(dl.size_bytes)}`;
      const imgEl = document.getElementById("pvImage");
      imgEl.src = imageDataCache.get(dl.id) || dl.thumbnail || dl.url || "";
      hydratePhotoSrc(dl, imgEl);
    }
    const closePhotoViewer = () => {
      pvIndex = -1;
      document.getElementById("photoViewerModal").classList.remove("open");
    };
    document.getElementById("btnClosePhotoViewer").addEventListener("click", closePhotoViewer);
    document.getElementById("photoViewerModal").addEventListener("click", (e) => {
      if (e.target.id === "photoViewerModal") closePhotoViewer();
    });
    document.getElementById("btnPhotoPrev").addEventListener("click", () => {
      if (currentGalleryItems.length === 0) return;
      pvIndex = (pvIndex - 1 + currentGalleryItems.length) % currentGalleryItems.length;
      renderPhotoViewer();
    });
    document.getElementById("btnPhotoNext").addEventListener("click", () => {
      if (currentGalleryItems.length === 0) return;
      pvIndex = (pvIndex + 1) % currentGalleryItems.length;
      renderPhotoViewer();
    });
    document.getElementById("btnPvOpenFile").addEventListener("click", () => {
      const dl = currentGalleryItems[pvIndex];
      if (dl) handleRowAction("open-file", dl.id);
    });
    document.getElementById("btnPvOpenFolder").addEventListener("click", () => {
      const dl = currentGalleryItems[pvIndex];
      if (dl) handleRowAction("open-folder", dl.id);
    });
    document.getElementById("photosGrid").addEventListener("click", (e) => {
      if (e.target.closest("[data-act]")) return;
      const card = e.target.closest(".photo-card[data-photo-id]");
      if (card) openPhotoViewer(card.getAttribute("data-photo-id"));
    });
    document.addEventListener("keydown", (e) => {
      if (pvIndex === -1) return;
      if (e.key === "Escape") closePhotoViewer();
      else if (e.key === "ArrowLeft") document.getElementById("btnPhotoPrev").click();
      else if (e.key === "ArrowRight") document.getElementById("btnPhotoNext").click();
    });

    // Webpage Image Extractor (Bulk Photo Grabber)
    let extImages = [];
    const extSelected = new Set();

    function renderExtractorGrid() {
      const grid = document.getElementById("extractorGrid");
      const status = document.getElementById("extStatusText");
      status.textContent = `${extImages.length} image(s) found • ${extSelected.size} selected`;
      grid.innerHTML = extImages
        .map((img, i) => {
          const sel = extSelected.has(i) ? "selected" : "";
          return `
            <div class="ext-card ${sel}" data-ext-idx="${i}">
              <img src="${escapeHtml(img.url)}" loading="lazy" alt="${escapeHtml(img.title)}" />
              <div class="ext-check">${sel ? "✓" : ""}</div>
              <span class="ext-ext">${escapeHtml(img.ext)}</span>
            </div>
          `;
        })
        .join("");
    }

    function openExtractorModal() {
      extImages = [];
      extSelected.clear();
      document.getElementById("extPageUrlInput").value = "";
      document.getElementById("extStatusText").textContent = "Paste a webpage URL and click Scan Page";
      document.getElementById("extractorGrid").innerHTML = "";
      document.getElementById("imageExtractorModal").classList.add("open");
      setTimeout(() => document.getElementById("extPageUrlInput").focus(), 40);
    }

    const closeExtractorModal = () => document.getElementById("imageExtractorModal").classList.remove("open");

    async function scanExtractorPage() {
      const url = document.getElementById("extPageUrlInput").value.trim();
      if (!url || !api()) return;
      const btn = document.getElementById("btnScanPageImages");
      btn.disabled = true;
      document.getElementById("extStatusText").textContent = "Scanning webpage for images...";
      try {
        const res = await api().extract_webpage_images(url);
        if (res.ok) {
          extImages = res.images || [];
          extSelected.clear();
          extImages.forEach((_, idx) => extSelected.add(idx));
          renderExtractorGrid();
        } else {
          document.getElementById("extStatusText").textContent = res.error || "Scan failed";
        }
      } finally {
        btn.disabled = false;
      }
    }

    document.getElementById("btnOpenImageExtractor").addEventListener("click", openExtractorModal);
    document.getElementById("btnCloseExtModal").addEventListener("click", closeExtractorModal);
    document.getElementById("btnCancelExt").addEventListener("click", closeExtractorModal);
    document.getElementById("imageExtractorModal").addEventListener("click", (e) => {
      if (e.target.id === "imageExtractorModal") closeExtractorModal();
    });
    document.getElementById("btnScanPageImages").addEventListener("click", scanExtractorPage);
    document.getElementById("extPageUrlInput").addEventListener("keydown", (e) => {
      if (e.key === "Enter") scanExtractorPage();
    });
    document.getElementById("extractorGrid").addEventListener("click", (e) => {
      const card = e.target.closest(".ext-card[data-ext-idx]");
      if (!card) return;
      const idx = parseInt(card.getAttribute("data-ext-idx"), 10);
      if (extSelected.has(idx)) extSelected.delete(idx);
      else extSelected.add(idx);
      renderExtractorGrid();
    });
    document.getElementById("btnExtSelectAll").addEventListener("click", () => {
      if (extSelected.size === extImages.length) extSelected.clear();
      else extImages.forEach((_, i) => extSelected.add(i));
      renderExtractorGrid();
    });
    document.getElementById("btnExtDownloadSelected").addEventListener("click", async () => {
      if (!api() || extSelected.size === 0) return;
      let count = 0;
      for (const idx of extSelected) {
        const img = extImages[idx];
        if (!img) continue;
        const res = await api().add_download(
          {
            url: img.url,
            title: img.title || `Image ${idx + 1}`,
            platform: "Direct HTTP",
            thumbnail: img.url,
            format: img.ext || "PNG",
            mode: "video+audio",
            duplicate_action: "auto_rename",
          },
          true
        );
        if (res.ok) count++;
      }
      closeExtractorModal();
      state.homeFilter = "plat:Images";
      switchView("home");
      await refreshSnapshot();
      showToast(`Downloading ${count} image(s)`);
    });

    // Delegated row actions
    document.querySelector(".main-content").addEventListener("click", async (e) => {
      const readdBtn = e.target.closest("[data-readd-url]");
      if (readdBtn) {
        openAddUrlModal(readdBtn.getAttribute("data-readd-url"));
        return;
      }

      const btn = e.target.closest("[data-act]");
      if (!btn || !api()) return;
      const act = btn.getAttribute("data-act");
      const id = btn.getAttribute("data-id");
      if (act === "delete" && e.shiftKey) {
        await handleRowAction("delete-completely", id);
        return;
      }
      await handleRowAction(act, id);
    });

    document.getElementById("btnCloseDeleteModal")?.addEventListener("click", closeDeleteConfirmModal);
    document.getElementById("btnDelCancel")?.addEventListener("click", closeDeleteConfirmModal);
    document.getElementById("deleteConfirmModal")?.addEventListener("click", (e) => {
      if (e.target.id === "deleteConfirmModal") closeDeleteConfirmModal();
    });
    document.getElementById("btnDelListOnly")?.addEventListener("click", async () => {
      const id = deleteTargetId;
      closeDeleteConfirmModal();
      if (id) await handleRowAction("delete-list", id);
    });
    document.getElementById("btnDelCompletely")?.addEventListener("click", async () => {
      const id = deleteTargetId;
      closeDeleteConfirmModal();
      if (id) await handleRowAction("delete-completely", id);
    });

    let hoveredRowId = null;
    document.querySelector(".main-content")?.addEventListener("mouseover", (e) => {
      const row = e.target.closest(".dl-row[data-row-id], .dl-row[data-queue-id]");
      hoveredRowId = row ? (row.getAttribute("data-row-id") || row.getAttribute("data-queue-id")) : null;
    });
    document.addEventListener("keydown", async (e) => {
      if (e.key !== "Delete" || !hoveredRowId || !api()) return;
      const tag = (e.target?.tagName || "").toUpperCase();
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      e.preventDefault();
      if (e.shiftKey) {
        await handleRowAction("delete-completely", hoveredRowId);
      } else {
        await handleRowAction("delete", hoveredRowId);
      }
    });

    // Modal events
    document.getElementById("btnCloseModal").addEventListener("click", closeAddUrlModal);
    document.getElementById("addUrlModal").addEventListener("click", (e) => {
      if (e.target.id === "addUrlModal") closeAddUrlModal();
    });

    // Horizontal edge resize for Add URL modal (persists width in localStorage)
    (() => {
      const card = document.getElementById("addUrlModalCard");
      if (!card) return;
      let resizing = false;
      let startX = 0;
      let startW = 650;
      let dir = 1;
      let activeHandle = null;

      card.querySelectorAll(".modal-resize-handle").forEach((handle) => {
        handle.addEventListener("mousedown", (e) => {
          e.preventDefault();
          resizing = true;
          startX = e.clientX;
          startW = card.getBoundingClientRect().width;
          dir = parseInt(handle.getAttribute("data-resize-dir") || "1", 10);
          activeHandle = handle;
          handle.classList.add("dragging");
          document.body.style.cursor = "ew-resize";
        });
        handle.addEventListener("dblclick", () => {
          card.style.width = "650px";
          localStorage.removeItem("echo_add_modal_width");
        });
      });

      document.addEventListener("mousemove", (e) => {
        if (!resizing) return;
        const dx = (e.clientX - startX) * dir * 2;
        const maxW = Math.max(480, window.innerWidth - 32);
        const nextW = Math.max(480, Math.min(maxW, Math.round(startW + dx)));
        card.style.width = `${nextW}px`;
      });

      document.addEventListener("mouseup", () => {
        if (!resizing) return;
        resizing = false;
        if (activeHandle) activeHandle.classList.remove("dragging");
        activeHandle = null;
        document.body.style.cursor = "";
        const finalW = Math.round(card.getBoundingClientRect().width);
        localStorage.setItem("echo_add_modal_width", String(finalW));
      });
    })();

    const urlInput = document.getElementById("addUrlInput");
    urlInput.addEventListener("paste", () => scheduleInstantAnalyze(true));
    urlInput.addEventListener("input", () => scheduleInstantAnalyze(false));
    urlInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter") {
        clearTimeout(analyzeTimer);
        analyzeCurrentUrl();
      }
    });
    document.getElementById("addFormat").addEventListener("change", syncQualityVisibility);

    document.getElementById("btnPickAddFolder").addEventListener("click", async () => {
      const res = await api()?.pick_folder();
      if (res && res.ok) document.getElementById("addOutputFolder").value = res.path;
    });
    document.getElementById("btnAddToQueue").addEventListener("click", () => submitDownload(false));
    document.getElementById("btnStartDownload").addEventListener("click", () => submitDownload(true));
    document.getElementById("btnDownloadThumb")?.addEventListener("click", () => {
      const meta = state.analyzedMeta || {};
      if (!meta.thumbnail) {
        showToast("No thumbnail available");
        return;
      }
      submitDownload(true, "ask", {
        url: meta.thumbnail,
        title: `${meta.title || "Media"} (Thumbnail)`,
        platform: meta.platform || "",
        thumbnail: meta.thumbnail,
        creator: meta.creator || "",
        duration: "—",
        size_bytes: 0,
        format: inferThumbFormat(meta.thumbnail),
        quality: "Original",
        mode: "image",
        output_folder: document.getElementById("addOutputFolder").value,
      });
    });

    // Settings Navigation
    document.querySelectorAll(".settings-nav-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sec = btn.getAttribute("data-sec");
        document.querySelectorAll(".settings-nav-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        document.querySelectorAll(".settings-pane").forEach((p) => p.classList.toggle("active", p.id === `pane-${sec}`));
        if (sec === "storage") refreshStorageInfo();
        if (sec === "downloads") refreshFfmpegStatus();
        if (sec === "about") {
          refreshYtdlpStatus();
          refreshAppUpdateStatus();
        }
      });
    });

    // Echo Application Auto-Updater (GitHub Releases)
    let appUpdatePollTimer = null;
    async function refreshAppUpdateStatus() {
      if (!api()?.get_app_update_status) return;
      const st = await api().get_app_update_status();
      const hdrBtn = document.getElementById("btnHdrUpdate");
      const hdrTxt = document.getElementById("hdrUpdateText");
      const badge = document.getElementById("appUpdateStatusBadge");
      const btnCheck = document.getElementById("btnCheckAppUpdate");
      const btnInstall = document.getElementById("btnInstallAppUpdate");
      const notesBox = document.getElementById("appUpdateNotesBox");
      const notesTitle = document.getElementById("appUpdateReleaseTitle");
      const notesBody = document.getElementById("appUpdateNotesBody");

      clearTimeout(appUpdatePollTimer);

      if (hdrBtn && hdrTxt) {
        if (st.available || st.downloading || st.installing) {
          hdrBtn.style.display = "";
          hdrTxt.textContent = st.installing
            ? "Installing..."
            : st.downloading
              ? `Downloading ${Number(st.progress || 0).toFixed(0)}%`
              : `Update v${st.latest_version}`;
        } else {
          hdrBtn.style.display = "none";
        }
      }

      if (!badge || !btnCheck || !btnInstall) return;

      if (st.installing) {
        badge.className = "status-badge status-downloading";
        badge.textContent = st.message || "Installing...";
        btnCheck.disabled = true;
        btnInstall.style.display = "";
        btnInstall.disabled = true;
        appUpdatePollTimer = setTimeout(refreshAppUpdateStatus, 500);
      } else if (st.downloading) {
        badge.className = "status-badge status-downloading";
        badge.textContent = `Downloading ${Number(st.progress || 0).toFixed(0)}%`;
        btnCheck.disabled = true;
        btnInstall.style.display = "";
        btnInstall.disabled = true;
        appUpdatePollTimer = setTimeout(refreshAppUpdateStatus, 400);
      } else if (st.checking) {
        badge.className = "status-badge status-downloading";
        badge.textContent = "Checking...";
        btnCheck.disabled = true;
        btnInstall.style.display = "none";
        appUpdatePollTimer = setTimeout(refreshAppUpdateStatus, 500);
      } else if (st.error) {
        badge.className = "status-badge status-failed";
        badge.textContent = st.error;
        btnCheck.disabled = false;
        btnInstall.style.display = st.available ? "" : "none";
        btnInstall.disabled = false;
      } else if (st.available) {
        badge.className = "status-badge status-paused";
        badge.textContent = st.message || `v${st.latest_version} available`;
        btnCheck.disabled = false;
        btnInstall.style.display = "";
        btnInstall.disabled = false;
      } else {
        badge.className = "status-badge status-completed";
        badge.textContent = st.message || `Up to date (v${st.current_version || "1.0.0"})`;
        btnCheck.disabled = false;
        btnInstall.style.display = "none";
      }

      if (notesBox && notesTitle && notesBody) {
        if (st.available && st.notes) {
          notesBox.style.display = "";
          notesTitle.textContent = st.release_name || `Release v${st.latest_version}`;
          notesBody.textContent = st.notes;
        } else {
          notesBox.style.display = "none";
        }
      }
    }

    document.getElementById("btnCheckAppUpdate")?.addEventListener("click", async () => {
      if (!api()?.check_for_app_update) return;
      await api().check_for_app_update(false);
      refreshAppUpdateStatus();
    });

    document.getElementById("btnInstallAppUpdate")?.addEventListener("click", async () => {
      if (!api()?.download_and_install_app_update) return;
      await api().download_and_install_app_update();
      refreshAppUpdateStatus();
    });

    document.getElementById("btnHdrUpdate")?.addEventListener("click", () => {
      switchView("settings");
      document.querySelectorAll(".settings-nav-btn").forEach((b) => {
        b.classList.toggle("active", b.getAttribute("data-sec") === "about");
      });
      document.querySelectorAll(".settings-pane").forEach((p) => {
        p.classList.toggle("active", p.id === "pane-about");
      });
      refreshYtdlpStatus();
      refreshAppUpdateStatus();
    });

    // One-Click yt-dlp Engine Updater
    let ytdlpPollTimer = null;
    async function refreshYtdlpStatus() {
      if (!api()?.get_ytdlp_update_status) return;
      const st = await api().get_ytdlp_update_status();
      const badge = document.getElementById("ytdlpStatusBadge");
      const btn = document.getElementById("btnUpdateYtdlp");
      if (!badge || !btn) return;
      clearTimeout(ytdlpPollTimer);
      if (st.updating) {
        badge.className = "status-badge status-downloading";
        badge.textContent = st.message || "Updating...";
        btn.disabled = true;
        ytdlpPollTimer = setTimeout(refreshYtdlpStatus, 700);
      } else if (st.error) {
        badge.className = "status-badge status-failed";
        badge.textContent = "Update failed";
        btn.disabled = false;
      } else {
        badge.className = "status-badge status-completed";
        badge.textContent = st.message || `v${st.version}`;
        btn.disabled = false;
      }
    }
    document.getElementById("btnUpdateYtdlp").addEventListener("click", async () => {
      if (!api()?.update_ytdlp_engine) return;
      await api().update_ytdlp_engine();
      refreshYtdlpStatus();
    });

    // FFmpeg One-Click Setup
    let ffmpegPollTimer = null;
    async function refreshFfmpegStatus() {
      if (!api()) return;
      const st = await api().get_ffmpeg_status();
      const badge = document.getElementById("ffmpegStatusBadge");
      const btn = document.getElementById("btnInstallFfmpeg");
      if (!badge || !btn) return;
      clearTimeout(ffmpegPollTimer);
      if (st.installed) {
        badge.className = "status-badge status-completed";
        badge.textContent = "Installed";
        btn.style.display = "none";
      } else if (st.installing) {
        badge.className = "status-badge status-downloading";
        badge.textContent = `Installing ${Number(st.progress || 0).toFixed(0)}%`;
        btn.disabled = true;
        ffmpegPollTimer = setTimeout(refreshFfmpegStatus, 500);
      } else {
        badge.className = "status-badge status-paused";
        badge.textContent = st.error ? "Error" : "Not Installed";
        btn.style.display = "";
        btn.disabled = false;
      }
    }
    document.getElementById("btnInstallFfmpeg").addEventListener("click", async () => {
      if (!api()) return;
      await api().install_ffmpeg();
      refreshFfmpegStatus();
    });

    document.getElementById("btnPickDefaultFolder").addEventListener("click", async () => {
      const res = await api()?.pick_folder();
      if (res && res.ok) {
        document.getElementById("set-outputFolder").value = res.path;
        await persistAllSettings(false);
      }
    });

    const collectSettingsPayload = () => ({
      general: {
        launchOnStartup: document.getElementById("set-launchOnStartup").checked,
        minimizeToTray: document.getElementById("set-minimizeToTray").checked,
        clipboardMonitor: document.getElementById("set-clipboardMonitor").checked,
        confirmClearAll: document.getElementById("set-confirmClearAll").checked,
        language: document.getElementById("set-language").value,
      },
      downloads: {
        outputFolder: document.getElementById("set-outputFolder").value,
        maxConcurrent: parseInt(document.getElementById("set-maxConcurrent").value, 10) || 4,
        speedLimitKbps: parseInt(document.getElementById("set-speedLimitKbps").value, 10) || 0,
        autoRetryCount: parseInt(document.getElementById("set-autoRetryCount").value, 10) || 0,
        proxyUrl: document.getElementById("set-proxyUrl").value,
        excludedDomains: document.getElementById("set-excludedDomains")?.value || "",
      },
      formats: {
        defaultFormat: document.getElementById("set-defaultFormat").value,
        defaultQuality: document.getElementById("set-defaultQuality").value,
        embedMetadata: document.getElementById("set-embedMetadata").checked,
        embedThumbnail: document.getElementById("set-embedThumbnail").checked,
      },
      queue: {
        autoStartQueue: document.getElementById("set-autoStartQueue").checked,
        autoResumeOnStartup: document.getElementById("set-autoResumeOnStartup").checked,
        maxQueueSize: parseInt(document.getElementById("set-maxQueueSize").value, 10) || 100,
        onCompleteAction: document.getElementById("set-onCompleteAction").value,
      },
      notifications: {
        notifyOnComplete: document.getElementById("set-notifyOnComplete").checked,
        notifyOnError: document.getElementById("set-notifyOnError").checked,
        playSound: document.getElementById("set-playSound").checked,
      },
      appearance: {
        theme: document.getElementById("set-theme").value,
        showThumbnails: document.getElementById("set-showThumbnails").checked,
      },
      storage: {
        autoCleanTemp: document.getElementById("set-autoCleanTemp").checked,
      },
    });

    async function persistAllSettings(showSaveToast = false) {
      if (!api()) return;
      const payload = collectSettingsPayload();
      const res = await api().update_settings(payload);
      if (state.snapshot && res?.settings) {
        state.snapshot.settings = res.settings;
      }
      applyTheme(payload.appearance.theme);
      applyLanguage(payload.general.language);
      lastHomeSig = null;
      lastQueueSig = null;
      if (showSaveToast) {
        await refreshSnapshot();
        showToast(t("toast_saved"));
      }
    }

    document.getElementById("btnSaveSettings").addEventListener("click", () => persistAllSettings(true));

    // Auto-save every setting immediately on change so nothing is lost on close/shutdown
    let settingsDebounce = null;
    document.getElementById("view-settings")?.addEventListener("change", (e) => {
      if (e.target.closest('[id^="set-"]')) {
        persistAllSettings(false);
      }
    });
    document.getElementById("view-settings")?.addEventListener("input", (e) => {
      const el = e.target.closest('[id^="set-"]');
      if (!el || el.type === "checkbox" || el.tagName === "SELECT") return;
      clearTimeout(settingsDebounce);
      settingsDebounce = setTimeout(() => persistAllSettings(false), 250);
    });

    document.getElementById("set-language").addEventListener("change", (e) => {
      applyLanguage(e.target.value);
    });

    // Real-time Appearance preview & persistence
    document.getElementById("set-theme").addEventListener("change", async (e) => {
      const theme = e.target.value;
      applyTheme(theme);
      if (state.snapshot?.settings?.appearance) {
        state.snapshot.settings.appearance.theme = theme;
      }
      await api()?.update_settings({ appearance: { theme } });
    });

    document.getElementById("set-showThumbnails").addEventListener("change", async (e) => {
      const showThumbnails = e.target.checked;
      if (state.snapshot?.settings?.appearance) {
        state.snapshot.settings.appearance.showThumbnails = showThumbnails;
      }
      lastHomeSig = null;
      lastQueueSig = null;
      await api()?.update_settings({ appearance: { showThumbnails } });
    });
  }

  let uiBound = false;
  let apiBooted = false;

  function initUi() {
    if (!uiBound) {
      uiBound = true;
      bindEvents();
      if (window.lucide) lucide.createIcons();
    }
  }

  async function bootApi() {
    initUi();
    if (apiBooted || !api()) return;
    apiBooted = true;
    clearTimeout(pollTimer);
    await pollLoop();
    refreshAppUpdateStatus();
    setTimeout(refreshAppUpdateStatus, 2500);
    setTimeout(refreshAppUpdateStatus, 6000);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initUi);
  } else {
    initUi();
  }

  window.addEventListener("pywebviewready", bootApi);
  if (api()) {
    bootApi();
  } else {
    const waitApi = setInterval(() => {
      if (api()) {
        clearInterval(waitApi);
        bootApi();
      }
    }, 80);
  }
})();
