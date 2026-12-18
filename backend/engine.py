import atexit
import base64
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
import re
import shutil
import ssl
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import winreg
except ImportError:
    winreg = None

try:
    import truststore
    truststore.inject_into_ssl()
except Exception:
    pass

import yt_dlp


APP_VERSION = "1.0.0"
BUILD_INFO = "Build 2026.12.16 (Win64)"
GITHUB_REPO = "itsPredzop/EchoDownloadManager"
GITHUB_LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"


def _parse_semver(ver: str) -> tuple:
    cleaned = re.sub(r"^v", "", (ver or "").strip(), flags=re.I)
    parts = re.findall(r"\d+", cleaned)
    return tuple(int(p) for p in parts[:4]) if parts else (0,)


def _is_ssl_cert_error(err: Exception) -> bool:
    msg = str(err).lower()
    return (
        "certificate_verify_failed" in msg
        or "self-signed certificate" in msg
        or "self signed certificate" in msg
        or "unable to get local issuer certificate" in msg
        or "ssl: cert" in msg
    )


def _urlopen_media(req: urllib.request.Request, timeout: float = 20):
    """Open a media/metadata URL using Windows certs, falling back only on SSL cert-chain failures."""
    try:
        return urllib.request.urlopen(req, timeout=timeout)
    except Exception as err:
        if _is_ssl_cert_error(err):
            return urllib.request.urlopen(req, timeout=timeout, context=ssl._create_unverified_context())
        raise


class _DownloadInterrupted(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


def detect_platform(url: str) -> str:
    lower = url.lower()
    if "youtube.com" in lower or "youtu.be" in lower:
        return "YouTube"
    if "vimeo.com" in lower:
        return "Vimeo"
    if "tiktok.com" in lower:
        return "TikTok"
    if "instagram.com" in lower:
        return "Instagram"
    if "facebook.com" in lower or "fb.watch" in lower or "fb.com" in lower:
        return "Facebook"
    if "t.me/" in lower or "telegram.me" in lower or "telegram.org" in lower:
        return "Telegram"
    if "pinterest." in lower or "pin.it/" in lower or "pinimg.com" in lower:
        return "Pinterest"
    if "twitter.com" in lower or "x.com" in lower:
        return "X / Twitter"
    if "soundcloud.com" in lower:
        return "SoundCloud"
    if "spotify.com" in lower or "spotify.link" in lower:
        return "Spotify"
    if "suno.com" in lower or "suno.ai" in lower:
        return "Suno AI"
    if "twitch.tv" in lower:
        return "Twitch"
    if "github.com" in lower:
        return "GitHub"
    if "reddit.com" in lower:
        return "Reddit"
    return "Direct HTTP"


def is_direct_media_url(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    path = parsed.path.lower()
    direct_exts = (
        ".mp4", ".mp3", ".wav", ".mov", ".mkv", ".webm",
        ".zip", ".rar", ".7z", ".exe", ".msi", ".iso", ".pdf",
        ".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp", ".svg", ".avif", ".ico"
    )
    return any(path.endswith(ext) for ext in direct_exts)


def format_duration(seconds: Optional[float]) -> str:
    if not seconds or seconds <= 0:
        return "00:00"
    total = int(seconds)
    hrs = total // 3600
    mins = (total % 3600) // 60
    secs = total % 60
    if hrs > 0:
        return f"{hrs:02d}:{mins:02d}:{secs:02d}"
    return f"{mins:02d}:{secs:02d}"


def sanitize_filename(name: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip()
    return cleaned[:160] or f"download_{int(time.time())}"


def parse_timestamp_seconds(ts: str) -> Optional[float]:
    ts = (ts or "").strip()
    if not ts:
        return None
    parts = ts.split(":")
    try:
        if len(parts) == 1:
            return max(0.0, float(parts[0]))
        if len(parts) == 2:
            return max(0.0, int(parts[0]) * 60 + float(parts[1]))
        if len(parts) == 3:
            return max(0.0, int(parts[0]) * 3600 + int(parts[1]) * 60 + float(parts[2]))
    except ValueError:
        return None
    return None


class _MONITORINFO(ctypes.Structure):
    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("rcMonitor", wintypes.RECT),
        ("rcWork", wintypes.RECT),
        ("dwFlags", wintypes.DWORD),
    ]


def get_monitor_work_area(hwnd: int = 0) -> tuple[int, int, int, int]:
    """Return physical (left, top, width, height) work area of the monitor containing hwnd (or primary)."""
    user32 = ctypes.windll.user32
    if hwnd:
        try:
            hmon = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
            if hmon:
                mi = _MONITORINFO()
                mi.cbSize = ctypes.sizeof(_MONITORINFO)
                if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                    r = mi.rcWork
                    return r.left, r.top, r.right - r.left, r.bottom - r.top
        except Exception:
            pass
    rect = wintypes.RECT()
    if user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0):
        return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
    return 0, 0, 1200, 760


def get_windows_work_area() -> tuple[int, int, int, int]:
    """Return logical (left, top, width, height) of the primary monitor excluding the Windows taskbar."""
    l, t, w, h = get_monitor_work_area(0)
    try:
        dpi = ctypes.windll.user32.GetDpiForSystem()
        scale = (dpi / 96.0) if dpi else 1.0
        if scale > 1.0:
            return int(l / scale), int(t / scale), int(w / scale), int(h / scale)
    except Exception:
        pass
    return l, t, w, h


class EchoEngine:
    def __init__(self, base_dir: Path, data_dir: Optional[Path] = None):
        self.base_dir = base_dir
        self.data_dir = data_dir if data_dir is not None else (base_dir / "data")
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.state_file = self.data_dir / "echo_state.json"

        default_downloads = str(Path.home() / "Downloads" / "Echo")
        Path(default_downloads).mkdir(parents=True, exist_ok=True)

        self.lock = threading.RLock()
        self.window = None  # Set by main.py after pywebview window creation
        self._stop_event = threading.Event()
        self._active_flags: Dict[str, str] = {}  # id -> "run" | "pause" | "cancel"
        self._active_threads: Dict[str, threading.Thread] = {}
        self._analyze_cache: Dict[str, Dict[str, Any]] = {}
        self._tray_icon = None
        self._bridge_server = None
        self._qr_server = None
        self._qr_token = ""
        self._qr_filepath = ""
        self._ffmpeg_install = {"installing": False, "progress": 0.0, "error": ""}
        self._ytdlp_update = {
            "updating": False,
            "version": yt_dlp.version.__version__,
            "message": "",
            "error": "",
        }
        self._app_update = {
            "checking": False,
            "available": False,
            "downloading": False,
            "installing": False,
            "progress": 0.0,
            "current_version": APP_VERSION,
            "latest_version": APP_VERSION,
            "release_name": "",
            "notes": "",
            "download_url": "",
            "asset_name": "",
            "asset_size": 0,
            "sha256": "",
            "html_url": f"https://github.com/{GITHUB_REPO}/releases",
            "message": "",
            "error": "",
        }

        self.default_settings = {
            "general": {
                "launchOnStartup": False,
                "minimizeToTray": True,
                "clipboardMonitor": True,
                "confirmClearAll": True,
                "confirmDelete": False,
                "language": "English",
            },
            "downloads": {
                "outputFolder": default_downloads,
                "maxConcurrent": 4,
                "speedLimitKbps": 0,
                "autoRetryCount": 2,
                "proxyUrl": "",
                "excludedDomains": "",
            },
            "formats": {
                "defaultFormat": "MP4",
                "defaultQuality": "1080p",
                "defaultMode": "video+audio",
                "defaultAudioBitrate": "320 kbps",
                "embedMetadata": True,
                "embedThumbnail": True,
            },
            "queue": {
                "autoStartQueue": True,
                "autoResumeOnStartup": True,
                "maxQueueSize": 100,
                "onCompleteAction": "None",
                "preserveOrder": True,
            },
            "notifications": {
                "notifyOnComplete": True,
                "notifyOnError": True,
                "playSound": False,
            },
            "appearance": {
                "theme": "dark",
                "compactRows": True,
                "showThumbnails": True,
                "showSpeedInTitle": False,
            },
            "storage": {
                "tempFolder": str(self.data_dir / "temp"),
                "autoCleanTemp": True,
            },
        }

        Path(self.default_settings["storage"]["tempFolder"]).mkdir(parents=True, exist_ok=True)

        self.state = self._load_state()
        atexit.register(self._save_state)
        self._scheduler_thread = threading.Thread(target=self._scheduler_loop, daemon=True)
        self._scheduler_thread.start()

    def _seed_initial_state(self) -> Dict[str, Any]:
        return {
            "downloads": [],
            "history": [],
            "settings": json.loads(json.dumps(self.default_settings)),
        }

    def _load_state(self) -> Dict[str, Any]:
        for candidate in (self.state_file, self.state_file.with_suffix(".json.bak")):
            if candidate.exists():
                try:
                    with open(candidate, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    # Merge missing default settings keys first
                    saved_settings = data.get("settings", {})
                    merged = json.loads(json.dumps(self.default_settings))
                    for cat, vals in saved_settings.items():
                        if cat in merged and isinstance(vals, dict):
                            merged[cat].update(vals)
                    data["settings"] = merged

                    auto_resume = merged["queue"].get("autoResumeOnStartup", True)
                    for dl in data.get("downloads", []):
                        if dl.get("status") in ("downloading", "fetching"):
                            dl["status"] = "queued" if (auto_resume and not dl.get("is_demo", False)) else "paused"
                            dl["speed_bps"] = 0
                    return data
                except Exception:
                    continue
        state = self._seed_initial_state()
        self._save_state_unlocked(state)
        return state

    def _save_state_unlocked(self, state: Optional[Dict[str, Any]] = None) -> None:
        target = state if state is not None else self.state
        tmp_file = self.state_file.with_suffix(".json.tmp")
        bak_file = self.state_file.with_suffix(".json.bak")
        try:
            with open(tmp_file, "w", encoding="utf-8") as f:
                json.dump(target, f, indent=2)
                f.flush()
                os.fsync(f.fileno())
            if self.state_file.exists():
                try:
                    shutil.copyfile(self.state_file, bak_file)
                except Exception:
                    pass
            os.replace(tmp_file, self.state_file)
        except Exception:
            pass

    def _save_state(self) -> None:
        with self.lock:
            self._save_state_unlocked()

    def _add_history(self, dl: Dict[str, Any], status: str) -> None:
        entry = {
            "id": f"hist-{uuid.uuid4().hex[:8]}",
            "title": dl.get("title", "Untitled"),
            "platform": dl.get("platform", "Direct HTTP"),
            "format": dl.get("format", "MP4"),
            "size_bytes": dl.get("size_bytes", 0),
            "status": status,
            "url": dl.get("url", ""),
            "timestamp": time.time(),
        }
        self.state["history"].insert(0, entry)
        self.state["history"] = self.state["history"][:250]

    # ---------- Public API exposed to pywebview JS ----------

    def get_snapshot(self) -> Dict[str, Any]:
        with self.lock:
            downloads = self.state["downloads"]
            active_count = sum(1 for d in downloads if d["status"] in ("downloading", "fetching"))
            paused_count = sum(1 for d in downloads if d["status"] == "paused")
            queued_count = sum(1 for d in downloads if d["status"] == "queued")
            completed_count = sum(1 for d in downloads if d["status"] == "completed")
            failed_count = sum(1 for d in downloads if d["status"] == "failed")
            total_speed = sum(d.get("speed_bps", 0) for d in downloads if d["status"] == "downloading")

            return {
                "app": {
                    "version": APP_VERSION,
                    "build": BUILD_INFO,
                    "ytDlpVersion": yt_dlp.version.__version__,
                },
                "counts": {
                    "all": len(downloads),
                    "active": active_count,
                    "paused": paused_count,
                    "queued": queued_count,
                    "completed": completed_count,
                    "failed": failed_count,
                },
                "totalSpeedBps": total_speed,
                "downloads": [dict(d) for d in downloads],
                "history": [dict(h) for h in self.state["history"]],
                "settings": self.state["settings"],
            }

    def _try_oembed(self, url: str, platform: str) -> Optional[Dict[str, Any]]:
        """Fast ~150-250ms metadata lookup via platform oEmbed endpoints."""
        endpoints = {
            "YouTube": f"https://www.youtube.com/oembed?url={urllib.parse.quote(url, safe='')}&format=json",
            "Vimeo": f"https://vimeo.com/api/oembed.json?url={urllib.parse.quote(url, safe='')}",
            "SoundCloud": f"https://soundcloud.com/oembed?url={urllib.parse.quote(url, safe='')}&format=json",
            "TikTok": f"https://www.tiktok.com/oembed?url={urllib.parse.quote(url, safe='')}",
        }
        endpoint = endpoints.get(platform)
        if not endpoint:
            return None
        try:
            req = urllib.request.Request(endpoint, headers={"User-Agent": "Echo/1.0"})
            with urllib.request.urlopen(req, timeout=2.5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            title = data.get("title")
            if not title:
                return None
            thumb = data.get("thumbnail_url") or ""
            if thumb:
                thumb = self._upgrade_thumbnail_url(thumb)
            return {
                "ok": True,
                "url": url,
                "platform": platform,
                "title": title,
                "description": f"{data.get('provider_name', platform)} • Ready to download",
                "creator": data.get("author_name") or platform,
                "duration": "—",
                "thumbnail": thumb,
                "size_bytes": 0,
                "suggestedFormat": self.state["settings"]["formats"]["defaultFormat"],
            }
        except Exception:
            return None

    def _upgrade_thumbnail_url(self, thumb_url: str) -> str:
        """Upgrade YouTube, Spotify, and SoundCloud thumbnail URLs to highest available resolution."""
        if not thumb_url:
            return thumb_url

        # Spotify CDN: ab67616d00001e02 (300x300) / ab67616d00004851 (64x64) -> ab67616d0000b273 (640x640)
        if "spotifycdn.com" in thumb_url or "scdn.co" in thumb_url:
            return re.sub(r"ab67616d0000(?:1e02|4851)", "ab67616d0000b273", thumb_url)

        # SoundCloud: -large.jpg (100x100) -> -t500x500.jpg
        if "sndcdn.com" in thumb_url:
            return re.sub(r"-large\.(jpg|jpeg|png)", r"-t500x500.\1", thumb_url, flags=re.I)

        # YouTube: try maxresdefault.jpg (1280x720), then hq720.jpg, then sddefault.jpg (640x480)
        m = re.match(r"^https?://i\.ytimg\.com/vi(?:_webp)?/([^/]+)/([^/?]+)\.(?:jpg|webp)(?:\?.*)?$", thumb_url, re.I)
        if m:
            vid, current_name = m.group(1), m.group(2).lower()
            if current_name == "maxresdefault":
                return f"https://i.ytimg.com/vi/{vid}/maxresdefault.jpg"
            for candidate in ("maxresdefault.jpg", "hq720.jpg", "sddefault.jpg"):
                cand_url = f"https://i.ytimg.com/vi/{vid}/{candidate}"
                try:
                    req = urllib.request.Request(cand_url, method="HEAD", headers={"User-Agent": BROWSER_UA})
                    with urllib.request.urlopen(req, timeout=1.5) as resp:
                        if getattr(resp, "status", 200) == 200:
                            return cand_url
                except Exception:
                    continue
        return thumb_url

    def _extract_meta(self, html: str, prop: str) -> str:
        patterns = [
            rf'<meta[^>]+(?:property|name)=["\']{re.escape(prop)}["\'][^>]+content=["\']([^"\']+)["\']',
            rf'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\']{re.escape(prop)}["\']',
        ]
        for pat in patterns:
            m = re.search(pat, html, re.I)
            if m:
                return m.group(1).strip()
        return ""

    def _resolve_suno(self, url: str) -> Dict[str, Any]:
        """Resolve Suno AI shared links (/s/..., /song/..., or cdn1/cdn2) to direct MP3 stream & metadata."""
        import html as html_lib

        headers = {
            "User-Agent": BROWSER_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Referer": "https://suno.com/",
        }

        if re.search(r"cdn\d*\.suno\.ai/.*\.(mp3|mp4|wav)", url, re.I):
            song_id = os.path.splitext(os.path.basename(urllib.parse.urlparse(url).path))[0]
            return {
                "ok": True,
                "url": url,
                "media_url": url,
                "platform": "Suno AI",
                "title": f"Suno Track {song_id[:8]}",
                "description": "Suno AI Direct Audio",
                "creator": "Suno AI",
                "duration": "—",
                "thumbnail": f"https://cdn2.suno.ai/image_{song_id}.jpeg" if song_id else "",
                "size_bytes": 0,
                "suggestedFormat": "MP3",
            }

        final_url = url
        page_html = ""
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=6) as resp:
                final_url = resp.geturl()
                page_html = resp.read().decode("utf-8", errors="ignore")
        except Exception:
            pass

        uuid_match = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", final_url, re.I)
        if not uuid_match and page_html:
            uuid_match = re.search(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})", page_html, re.I)
        song_id = uuid_match.group(1) if uuid_match else ""

        title = ""
        desc = ""
        thumb = ""
        audio_url = ""
        creator = "Suno AI"
        duration = "—"

        # Try Suno public clip API if we have the song UUID
        if song_id:
            try:
                api_req = urllib.request.Request(
                    f"https://studio-api.prod.suno.com/api/clip/{song_id}",
                    headers={
                        "User-Agent": BROWSER_UA,
                        "Accept": "application/json",
                        "Origin": "https://suno.com",
                        "Referer": "https://suno.com/",
                    },
                )
                with urllib.request.urlopen(api_req, timeout=4) as aresp:
                    clip = json.loads(aresp.read().decode("utf-8", errors="ignore"))
                    title = clip.get("title") or title
                    candidate_audio = clip.get("audio_url") or ""
                    if candidate_audio and "forbidden" not in candidate_audio.lower():
                        audio_url = candidate_audio
                    thumb = clip.get("image_large_url") or clip.get("image_url") or thumb
                    creator = clip.get("display_name") or clip.get("handle") or creator
                    meta = clip.get("metadata") or {}
                    if meta.get("duration"):
                        duration = format_duration(float(meta["duration"]))
                    if meta.get("prompt"):
                        desc = str(meta["prompt"])[:280]
            except Exception:
                pass

        if page_html:
            if not title:
                og_title = html_lib.unescape(self._extract_meta(page_html, "og:title"))
                title = re.sub(r"\s*\|\s*Suno.*$", "", og_title, flags=re.I).strip()
            if not desc:
                desc = html_lib.unescape(self._extract_meta(page_html, "og:description"))
            if not thumb:
                thumb = html_lib.unescape(self._extract_meta(page_html, "og:image"))
            if not audio_url:
                audio_url = html_lib.unescape(
                    self._extract_meta(page_html, "og:audio:secure_url")
                    or self._extract_meta(page_html, "og:audio")
                )
            if not audio_url:
                m_audio = re.search(r'https://cdn\d*\.suno\.ai/[0-9a-f\-]+\.mp3', page_html, re.I)
                if m_audio:
                    audio_url = m_audio.group(0)
            if creator == "Suno AI":
                m_creator = re.search(r'"display_name"\s*:\s*"([^"]+)"', page_html)
                if m_creator:
                    creator = html_lib.unescape(m_creator.group(1))
            if duration == "—":
                m_dur = re.search(r'"duration"\s*:\s*([0-9]+(?:\.[0-9]+)?)', page_html)
                if m_dur:
                    duration = format_duration(float(m_dur.group(1)))

        if not title:
            title = f"Suno Song {song_id[:8]}" if song_id else "Suno AI Track"
        if not desc:
            desc = "Suno AI generated track"

        cdn_headers = {"User-Agent": BROWSER_UA, "Referer": "https://suno.com/", "Origin": "https://suno.com"}
        if not audio_url and song_id:
            for cdn in (f"https://cdn1.suno.ai/{song_id}.mp3", f"https://cdn2.suno.ai/{song_id}.mp3"):
                try:
                    hreq = urllib.request.Request(cdn, method="HEAD", headers=cdn_headers)
                    with urllib.request.urlopen(hreq, timeout=3) as hresp:
                        if getattr(hresp, "status", 200) < 400:
                            audio_url = cdn
                            break
                except Exception:
                    continue
            if not audio_url:
                audio_url = f"https://cdn1.suno.ai/{song_id}.mp3"

        size_bytes = 0
        if audio_url:
            try:
                hreq = urllib.request.Request(audio_url, method="HEAD", headers=cdn_headers)
                with urllib.request.urlopen(hreq, timeout=3) as hresp:
                    size_bytes = int(hresp.headers.get("Content-Length", "0") or 0)
            except Exception:
                pass

        return {
            "ok": True,
            "url": url,
            "media_url": audio_url or url,
            "platform": "Suno AI",
            "title": title,
            "description": desc[:280],
            "creator": creator,
            "duration": duration,
            "thumbnail": thumb or (f"https://cdn2.suno.ai/image_{song_id}.jpeg" if song_id else ""),
            "size_bytes": size_bytes,
            "suggestedFormat": "MP3",
        }

    def _resolve_pinterest(self, url: str) -> Optional[Dict[str, Any]]:
        """Resolve Pinterest /pin/... or pin.it/... photo pins to full-resolution pinimg.com/originals URL."""
        import html as html_lib

        if "pinimg.com/" in url.lower() and is_direct_media_url(url):
            return None

        headers = {
            "User-Agent": BROWSER_UA,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
        }
        final_url = url
        page_html = ""
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=6) as resp:
                final_url = resp.geturl()
                page_html = resp.read(1_500_000).decode("utf-8", errors="ignore")
        except Exception:
            try:
                creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                proc = subprocess.run(
                    ["curl.exe", "-sSL", "--compressed", "--max-time", "8", "-A", BROWSER_UA, url],
                    capture_output=True,
                    creationflags=creation_flags,
                    timeout=10,
                )
                if proc.returncode == 0 and proc.stdout:
                    page_html = proc.stdout[:1_500_000].decode("utf-8", errors="ignore")
            except Exception:
                return None

        if not page_html:
            return None

        # If it's a video pin, let yt-dlp handle it
        og_video = self._extract_meta(page_html, "og:video") or self._extract_meta(page_html, "og:video:secure_url")
        if og_video or re.search(r"https://v\d*\.pinimg\.com/videos/[^\s\"'<>]+\.mp4", page_html, re.I):
            return None

        img_url = html_lib.unescape(
            self._extract_meta(page_html, "og:image:secure_url")
            or self._extract_meta(page_html, "og:image")
        )
        if not img_url:
            m_pin = re.search(r"https://i\.pinimg\.com/(?:originals|\d+x)/[a-z0-9/_\-]+\.(?:jpg|jpeg|png|webp|gif)", page_html, re.I)
            if m_pin:
                img_url = m_pin.group(0)
        if not img_url:
            return None

        # Upgrade /736x/ or /564x/ to /originals/ if available
        orig_candidate = re.sub(r"(https://i\.pinimg\.com/)\d+x(/.*)", r"\1originals\2", img_url, flags=re.I)
        if orig_candidate != img_url:
            try:
                hreq = urllib.request.Request(orig_candidate, method="HEAD", headers={"User-Agent": BROWSER_UA})
                with urllib.request.urlopen(hreq, timeout=3) as hresp:
                    if getattr(hresp, "status", 200) < 400:
                        img_url = orig_candidate
            except Exception:
                pass

        size_bytes = 0
        try:
            hreq = urllib.request.Request(img_url, method="HEAD", headers={"User-Agent": BROWSER_UA})
            with urllib.request.urlopen(hreq, timeout=3) as hresp:
                size_bytes = int(hresp.headers.get("Content-Length", "0") or 0)
        except Exception:
            pass

        og_title = html_lib.unescape(self._extract_meta(page_html, "og:title"))
        title = re.sub(r"\s*\|\s*Pinterest.*$", "", og_title, flags=re.I).strip() or "Pinterest Pin"
        desc = html_lib.unescape(self._extract_meta(page_html, "og:description")) or "Pinterest photo pin"
        ext = os.path.splitext(urllib.parse.urlparse(img_url).path)[1].lstrip(".").upper()
        if ext == "JPEG":
            ext = "JPG"
        if ext not in ("PNG", "JPG", "WEBP", "GIF"):
            ext = "JPG"

        return {
            "ok": True,
            "url": url,
            "media_url": img_url,
            "platform": "Pinterest",
            "title": title,
            "description": desc[:280],
            "creator": "Pinterest",
            "duration": "—",
            "thumbnail": img_url,
            "size_bytes": size_bytes,
            "is_image": True,
            "suggestedFormat": ext,
        }

    def _resolve_spotify(self, url: str) -> Dict[str, Any]:
        """Resolve Spotify track/link metadata via oEmbed + page OG tags and map to YouTube audio search."""
        import html as html_lib

        oe_url = f"https://open.spotify.com/oembed?url={urllib.parse.quote(url, safe='')}"
        title = ""
        thumb = ""
        creator = "Spotify"
        desc = "Spotify Audio Track"
        creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)

        try:
            proc = subprocess.run(
                ["curl.exe", "-sSL", "--compressed", "--max-time", "6", "-A", BROWSER_UA, oe_url],
                capture_output=True,
                creationflags=creation_flags,
                timeout=8,
            )
            if proc.returncode == 0 and proc.stdout:
                data = json.loads(proc.stdout.decode("utf-8", errors="ignore"))
                title = (data.get("title") or "").strip()
                thumb = (data.get("thumbnail_url") or "").strip()
        except Exception:
            pass

        try:
            p2 = subprocess.run(
                ["curl.exe", "-sSL", "--compressed", "--max-time", "6", "-A", BROWSER_UA, url],
                capture_output=True,
                creationflags=creation_flags,
                timeout=8,
            )
            if p2.returncode == 0 and p2.stdout:
                page_html = p2.stdout[:1_000_000].decode("utf-8", errors="ignore")
                if not title:
                    og_t = html_lib.unescape(self._extract_meta(page_html, "og:title"))
                    title = re.sub(r"\s*-\s*song.*$", "", og_t, flags=re.I).strip()
                og_d = html_lib.unescape(self._extract_meta(page_html, "og:description"))
                if og_d:
                    desc = og_d[:280]
                    # Spotify og:description format: "Artist · Album · Song · Year" or "Listen to X on Spotify. Artist · Song · Year"
                    cleaned = re.sub(r"^Listen to .*? on Spotify\.\s*", "", og_d, flags=re.I)
                    first_part = cleaned.split("·")[0].strip()
                    if first_part and len(first_part) < 80:
                        creator = first_part
                if not thumb:
                    thumb = html_lib.unescape(self._extract_meta(page_html, "og:image"))
        except Exception:
            pass

        if not title:
            title = "Spotify Track"
        if thumb:
            thumb = self._upgrade_thumbnail_url(thumb)
        search_q = f"ytsearch1:{creator} - {title} official audio" if creator != "Spotify" else f"ytsearch1:{title} audio"

        return {
            "ok": True,
            "url": url,
            "search_query": search_q,
            "platform": "Spotify",
            "title": title,
            "description": desc,
            "creator": creator,
            "duration": "—",
            "thumbnail": thumb,
            "size_bytes": 0,
            "suggestedFormat": "MP3",
        }

    def analyze_url(self, url: str) -> Dict[str, Any]:
        url = (url or "").strip()
        if not url:
            return {"ok": False, "error": "Please enter a valid URL."}
        if not re.match(r"^https?://", url, re.I):
            url = "https://" + url

        cached = self._analyze_cache.get(url)
        if cached:
            return dict(cached)

        platform = detect_platform(url)

        if platform == "Spotify":
            res = self._resolve_spotify(url)
            self._analyze_cache[url] = res
            return dict(res)

        if platform == "Suno AI":
            res = self._resolve_suno(url)
            self._analyze_cache[url] = res
            return dict(res)

        if platform == "Pinterest":
            pin_res = self._resolve_pinterest(url)
            if pin_res:
                self._analyze_cache[url] = pin_res
                return dict(pin_res)

        if is_direct_media_url(url) or platform == "Direct HTTP":
            try:
                req = urllib.request.Request(
                    url,
                    method="HEAD",
                    headers={"User-Agent": "Echo/1.0 (+https://github.com/itsPredzop/EchoDownloadManager)"},
                )
                with _urlopen_media(req, timeout=3.5) as resp:
                    size = int(resp.headers.get("Content-Length", "0") or 0)
                    ctype = (resp.headers.get("Content-Type") or "").lower()
                    parsed = urllib.parse.urlparse(url)
                    name = os.path.basename(parsed.path) or "downloaded_file"
                    ext = os.path.splitext(name)[1].lstrip(".").upper()
                    if not ext and "image/" in ctype:
                        sub = ctype.split("image/", 1)[1].split(";")[0].strip().upper()
                        if sub == "X-ICON" or sub == "VND.MICROSOFT.ICON":
                            ext = "ICO"
                        elif sub == "SVG+XML":
                            ext = "SVG"
                        elif sub in ("PNG", "JPG", "JPEG", "WEBP", "GIF", "SVG", "AVIF", "ICO"):
                            ext = sub
                        else:
                            ext = "PNG"
                    if not ext:
                        ext = "MP4"
                    is_img = ext in ("PNG", "JPG", "JPEG", "WEBP", "GIF", "BMP", "SVG", "AVIF", "ICO") or "image/" in ctype
                    supported_fmts = ("MP4", "MP3", "WAV", "MOV", "MKV", "WEBM", "PNG", "JPG", "JPEG", "GIF", "SVG", "PDF", "ICO", "WEBP", "AVIF")
                    res = {
                        "ok": True,
                        "url": url,
                        "platform": platform,
                        "title": urllib.parse.unquote(os.path.splitext(name)[0]) or name,
                        "description": f"{'Image' if is_img else 'Direct file'} transfer from {parsed.netloc}",
                        "creator": parsed.netloc,
                        "duration": "—",
                        "thumbnail": url if is_img else "",
                        "size_bytes": size,
                        "is_image": is_img,
                        "suggestedFormat": ext if ext in supported_fmts else ("PNG" if is_img else "MP4"),
                    }
                    self._analyze_cache[url] = res
                    return dict(res)
            except Exception:
                pass

        # Fast-path oEmbed (~150-250ms) for YouTube, Vimeo, SoundCloud, TikTok
        oembed_res = self._try_oembed(url, platform)
        if oembed_res:
            self._analyze_cache[url] = oembed_res
            return dict(oembed_res)

        try:
            ydl_opts = {
                "quiet": True,
                "no_warnings": True,
                "skip_download": True,
                "noplaylist": True,
                "extract_flat": "in_playlist",
                "ignore_no_formats_error": True,
                "socket_timeout": 4,
                "extractor_args": {"youtube": {"skip": ["dash", "hls", "translated_subs"]}},
            }
            proxy = self.state["settings"]["downloads"].get("proxyUrl", "").strip()
            if proxy:
                ydl_opts["proxy"] = proxy

            try:
                with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                    info = ydl.extract_info(url, download=False)
            except Exception as ssl_err:
                if _is_ssl_cert_error(ssl_err):
                    ydl_opts["nocheckcertificate"] = True
                    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                        info = ydl.extract_info(url, download=False)
                else:
                    raise
            if True:
                if "entries" in info and info["entries"]:
                    info = info["entries"][0]
                size = info.get("filesize") or info.get("filesize_approx") or 0
                res = {
                    "ok": True,
                    "url": url,
                    "platform": info.get("extractor_key") or platform,
                    "title": info.get("title") or "Untitled Media",
                    "description": (info.get("description") or "")[:280],
                    "creator": info.get("uploader") or info.get("channel") or platform,
                    "duration": format_duration(info.get("duration")),
                    "thumbnail": self._upgrade_thumbnail_url(info.get("thumbnail") or ""),
                    "size_bytes": int(size) if size else 0,
                    "suggestedFormat": self.state["settings"]["formats"]["defaultFormat"],
                }
                self._analyze_cache[url] = res
                return dict(res)
        except Exception as e:
            parsed = urllib.parse.urlparse(url)
            fallback_name = os.path.basename(parsed.path) or parsed.netloc or "Media Download"
            return {
                "ok": True,
                "url": url,
                "platform": platform,
                "title": fallback_name,
                "description": f"Metadata preview unavailable ({str(e)[:90]}). Ready to download.",
                "creator": parsed.netloc or platform,
                "duration": "—",
                "thumbnail": "",
                "size_bytes": 0,
                "suggestedFormat": self.state["settings"]["formats"]["defaultFormat"],
            }

    def add_download(self, payload: Dict[str, Any], start_now: bool = True) -> Dict[str, Any]:
        url = (payload.get("url") or "").strip()
        if not url:
            return {"ok": False, "error": "URL is required."}
        if not re.match(r"^https?://", url, re.I):
            url = "https://" + url

        dup_action = (payload.get("duplicate_action") or "ask").lower()

        with self.lock:
            fmt = (payload.get("format") or "MP4").upper()
            title = payload.get("title") or "Untitled Download"
            safe_title = sanitize_filename(title)
            ext = fmt.lower()
            out_dir = payload.get("output_folder") or self.state["settings"]["downloads"]["outputFolder"]
            Path(out_dir).mkdir(parents=True, exist_ok=True)
            filename = f"{safe_title}.{ext}"
            filepath = os.path.join(out_dir, filename)

            existing_dl = next((d for d in self.state["downloads"] if d.get("url") == url), None)
            file_exists = os.path.exists(filepath)

            if (existing_dl or file_exists) and dup_action == "ask":
                return {
                    "ok": False,
                    "duplicate": True,
                    "reason": "file" if file_exists else "url",
                    "existing_id": existing_dl["id"] if existing_dl else "",
                    "existing_title": (existing_dl["title"] if existing_dl else filename),
                    "existing_filepath": filepath,
                }

            if dup_action == "auto_rename" and (file_exists or existing_dl):
                idx = 1
                while os.path.exists(filepath) or any(
                    os.path.normpath(d.get("filepath", "")) == os.path.normpath(filepath)
                    for d in self.state["downloads"]
                ):
                    filename = f"{safe_title} ({idx}).{ext}"
                    filepath = os.path.join(out_dir, filename)
                    idx += 1
                title = f"{title} ({idx - 1})" if idx > 1 else title
            elif dup_action == "overwrite" and existing_dl:
                self._active_flags[existing_dl["id"]] = "cancel"
                self.state["downloads"] = [d for d in self.state["downloads"] if d["id"] != existing_dl["id"]]

            size_bytes = int(payload.get("size_bytes") or 0)
            if size_bytes > 0:
                try:
                    free_bytes = shutil.disk_usage(out_dir).free
                    if free_bytes < size_bytes + 10_485_760:
                        return {
                            "ok": False,
                            "error": f"Insufficient disk space ({free_bytes // (1024*1024)} MB free, need {(size_bytes + 10_485_760) // (1024*1024)} MB).",
                        }
                except Exception:
                    pass

            max_order = max((d.get("queue_order", 0) for d in self.state["downloads"]), default=0)
            dl_id = f"dl-{uuid.uuid4().hex[:8]}"

            clip_start = (payload.get("clip_start") or "").strip()
            clip_end = (payload.get("clip_end") or "").strip()
            if clip_start or clip_end:
                tag = f"[{clip_start.replace(':', '-') or '0'}_{clip_end.replace(':', '-') or 'end'}]"
                safe_title = sanitize_filename(f"{safe_title} {tag}")
                title = f"{title} {tag}"
                filename = f"{safe_title}.{ext}"
                filepath = os.path.join(out_dir, filename)

            item = {
                "id": dl_id,
                "url": url,
                "title": title,
                "filename": filename,
                "platform": payload.get("platform") or detect_platform(url),
                "format": fmt,
                "quality": payload.get("quality") or "1080p",
                "mode": payload.get("mode") or "video+audio",
                "clip_start": clip_start,
                "clip_end": clip_end,
                "thumbnail": payload.get("thumbnail") or "",
                "creator": payload.get("creator") or "",
                "duration": payload.get("duration") or "—",
                "size_bytes": int(payload.get("size_bytes") or 0),
                "downloaded_bytes": 0,
                "progress": 0.0,
                "speed_bps": 0,
                "eta_seconds": 0,
                "status": "queued" if not start_now else "queued",
                "error": "",
                "output_folder": out_dir,
                "filepath": filepath,
                "queue_order": 1 if start_now else max_order + 1,
                "created_at": time.time(),
                "completed_at": None,
                "is_demo": False,
                "manual_hold": not start_now,
            }
            if start_now:
                for existing in self.state["downloads"]:
                    existing["queue_order"] = existing.get("queue_order", 0) + 1
                self.state["downloads"].insert(0, item)
            else:
                self.state["downloads"].append(item)

            self._save_state_unlocked()

        if start_now:
            self.start_download(dl_id)
        return {"ok": True, "id": dl_id}

    def start_download(self, dl_id: str) -> Dict[str, Any]:
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False, "error": "Download not found."}
            if dl["status"] == "downloading":
                return {"ok": True}
            dl["status"] = "downloading"
            dl["error"] = ""
            dl["manual_hold"] = False
            self._active_flags[dl_id] = "run"
            self._save_state_unlocked()

        t = threading.Thread(target=self._run_download_worker, args=(dl_id,), daemon=True)
        self._active_threads[dl_id] = t
        t.start()
        return {"ok": True}

    def pause_download(self, dl_id: str) -> Dict[str, Any]:
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False}
            if dl["status"] in ("downloading", "fetching"):
                self._active_flags[dl_id] = "pause"
                dl["status"] = "paused"
                dl["speed_bps"] = 0
            elif dl["status"] == "queued":
                dl["status"] = "paused"
            self._save_state_unlocked()
        return {"ok": True}

    def resume_download(self, dl_id: str) -> Dict[str, Any]:
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False}
            if dl["status"] in ("paused", "cancelled", "queued"):
                dl["status"] = "queued"
                dl["error"] = ""
                dl["manual_hold"] = False
                self._save_state_unlocked()
        return self.start_download(dl_id)

    def resume_all(self) -> Dict[str, Any]:
        with self.lock:
            for dl in self.state["downloads"]:
                if dl["status"] in ("paused", "queued"):
                    dl["status"] = "queued"
                    dl["error"] = ""
                    dl["manual_hold"] = False
            self._save_state_unlocked()
        return {"ok": True}

    def cancel_download(self, dl_id: str) -> Dict[str, Any]:
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False}
            self._active_flags[dl_id] = "cancel"
            dl["status"] = "cancelled"
            dl["speed_bps"] = 0
            self._add_history(dl, "cancelled")
            self._save_state_unlocked()
        return {"ok": True}

    def retry_download(self, dl_id: str) -> Dict[str, Any]:
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False}
            dl["error"] = ""
            dl["status"] = "queued"
            if dl["status"] == "failed":
                dl["downloaded_bytes"] = 0
                dl["progress"] = 0.0
            self._save_state_unlocked()
        return self.start_download(dl_id)

    def delete_download(self, dl_id: str, delete_file: bool = False) -> Dict[str, Any]:
        filepath = ""
        temp_dir = Path(self.state["settings"]["storage"]["tempFolder"])
        with self.lock:
            self._active_flags[dl_id] = "cancel"
            dl = self._find_dl(dl_id)
            if dl:
                filepath = dl.get("filepath", "") or ""
            self.state["downloads"] = [d for d in self.state["downloads"] if d["id"] != dl_id]
            self._save_state_unlocked()

        deleted_file = False
        if delete_file:
            candidates = []
            if filepath:
                candidates.extend([filepath, f"{filepath}.part", f"{filepath}.ytdl"])
            for p in candidates:
                try:
                    if p and os.path.exists(p):
                        os.remove(p)
                        deleted_file = True
                except OSError:
                    pass
            try:
                for part_f in temp_dir.glob(f"{dl_id}.part*"):
                    part_f.unlink(missing_ok=True)
            except OSError:
                pass
        return {"ok": True, "deleted_file": deleted_file}

    def rename_download(self, dl_id: str, new_title: str) -> Dict[str, Any]:
        new_title = (new_title or "").strip()
        if not new_title:
            return {"ok": False, "error": "Name cannot be empty."}
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False, "error": "Download not found."}
            old_path = dl.get("filepath", "")
            ext = os.path.splitext(dl.get("filename", ""))[1] or f".{(dl.get('format') or 'mp4').lower()}"
            safe_stem = sanitize_filename(os.path.splitext(new_title)[0] if new_title.lower().endswith(ext.lower()) else new_title)
            new_filename = f"{safe_stem}{ext}"
            out_dir = dl.get("output_folder") or self.state["settings"]["downloads"]["outputFolder"]
            new_path = os.path.join(out_dir, new_filename)

            if old_path and os.path.exists(old_path) and os.path.normpath(old_path) != os.path.normpath(new_path):
                try:
                    os.replace(old_path, new_path)
                except Exception as e:
                    return {"ok": False, "error": f"Could not rename file on disk: {e}"}

            dl["title"] = new_title
            dl["filename"] = new_filename
            dl["filepath"] = new_path
            self._save_state_unlocked()
        return {"ok": True}

    def change_location(self, dl_id: str, new_folder: str) -> Dict[str, Any]:
        new_folder = (new_folder or "").strip()
        if not new_folder:
            return {"ok": False, "error": "Folder path is required."}
        try:
            Path(new_folder).mkdir(parents=True, exist_ok=True)
        except Exception as e:
            return {"ok": False, "error": f"Invalid folder: {e}"}

        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False, "error": "Download not found."}
            old_path = dl.get("filepath", "")
            filename = dl.get("filename") or os.path.basename(old_path) or f"{sanitize_filename(dl.get('title', 'download'))}.mp4"
            new_path = os.path.join(new_folder, filename)

            if old_path and os.path.exists(old_path) and os.path.normpath(old_path) != os.path.normpath(new_path):
                try:
                    shutil.move(old_path, new_path)
                except Exception as e:
                    return {"ok": False, "error": f"Could not move file: {e}"}

            dl["output_folder"] = new_folder
            dl["filepath"] = new_path
            self._save_state_unlocked()
        return {"ok": True}

    def update_download_url(self, dl_id: str, new_url: str) -> Dict[str, Any]:
        new_url = (new_url or "").strip()
        if not new_url:
            return {"ok": False, "error": "URL is required."}
        if not re.match(r"^https?://", new_url, re.I):
            new_url = "https://" + new_url
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False, "error": "Download not found."}
            dl["url"] = new_url
            dl["platform"] = detect_platform(new_url)
            dl["error"] = ""
            dl["status"] = "queued"
            self._save_state_unlocked()
        return self.start_download(dl_id)

    def batch_add_urls(self, urls: List[str]) -> Dict[str, Any]:
        added = 0
        for raw in urls:
            u = (raw or "").strip()
            if not u or not re.match(r"^https?://", u, re.I):
                continue
            meta = self.analyze_url(u)
            fmt = meta.get("suggestedFormat") or self.state["settings"]["formats"]["defaultFormat"]
            payload = {
                "url": u,
                "title": meta.get("title") or u.split("/")[-1] or "Batch Download",
                "platform": meta.get("platform") or detect_platform(u),
                "thumbnail": meta.get("thumbnail") or "",
                "creator": meta.get("creator") or "",
                "duration": meta.get("duration") or "—",
                "size_bytes": meta.get("size_bytes") or 0,
                "format": fmt,
                "quality": self.state["settings"]["formats"]["defaultQuality"],
                "mode": "audio" if fmt in ("MP3", "WAV") else "video+audio",
                "duplicate_action": "auto_rename",
            }
            res = self.add_download(payload, start_now=False)
            if res.get("ok"):
                added += 1
        return {"ok": True, "added": added}

    def stop_all(self) -> Dict[str, Any]:
        with self.lock:
            for dl in self.state["downloads"]:
                if dl["status"] in ("downloading", "fetching", "queued"):
                    self._active_flags[dl["id"]] = "pause"
                    dl["status"] = "paused"
                    dl["speed_bps"] = 0
            self._save_state_unlocked()
        return {"ok": True}

    def clear_all(self) -> Dict[str, Any]:
        with self.lock:
            for dl in self.state["downloads"]:
                self._active_flags[dl["id"]] = "cancel"
            self.state["downloads"] = []
            self._save_state_unlocked()
        return {"ok": True}

    def clear_completed(self) -> Dict[str, Any]:
        with self.lock:
            self.state["downloads"] = [
                d for d in self.state["downloads"] if d["status"] != "completed"
            ]
            self._save_state_unlocked()
        return {"ok": True}

    def clear_errors(self) -> Dict[str, Any]:
        with self.lock:
            self.state["downloads"] = [
                d for d in self.state["downloads"] if d["status"] not in ("failed", "cancelled")
            ]
            self._save_state_unlocked()
        return {"ok": True}

    def clear_history(self) -> Dict[str, Any]:
        with self.lock:
            self.state["history"] = []
            self._save_state_unlocked()
        return {"ok": True}

    def reorder_queue(self, ordered_ids: List[str]) -> Dict[str, Any]:
        with self.lock:
            order_map = {dl_id: idx + 1 for idx, dl_id in enumerate(ordered_ids)}
            next_idx = len(ordered_ids) + 1
            for dl in self.state["downloads"]:
                if dl["id"] in order_map:
                    dl["queue_order"] = order_map[dl["id"]]
                else:
                    dl["queue_order"] = next_idx
                    next_idx += 1
            self.state["downloads"].sort(key=lambda d: d.get("queue_order", 9999))
            self._save_state_unlocked()
        return {"ok": True}

    def _set_windows_startup(self, enabled: bool) -> None:
        if winreg is None:
            return
        run_key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, run_key_path, 0, winreg.KEY_SET_VALUE) as key:
                if enabled:
                    if getattr(sys, "frozen", False):
                        cmd = f'"{sys.executable}" --minimized'
                    else:
                        pyw = Path(sys.executable).with_name("pythonw.exe")
                        exe = str(pyw if pyw.exists() else sys.executable)
                        main_py = str(self.base_dir / "main.py")
                        cmd = f'"{exe}" "{main_py}" --minimized'
                    winreg.SetValueEx(key, "Echo Download Manager", 0, winreg.REG_SZ, cmd)
                else:
                    try:
                        winreg.DeleteValue(key, "Echo Download Manager")
                    except FileNotFoundError:
                        pass
        except Exception:
            pass

    def update_settings(self, new_settings: Dict[str, Any]) -> Dict[str, Any]:
        with self.lock:
            for cat, vals in new_settings.items():
                if cat in self.state["settings"] and isinstance(vals, dict):
                    self.state["settings"][cat].update(vals)
            out_dir = self.state["settings"]["downloads"]["outputFolder"]
            if out_dir:
                Path(out_dir).mkdir(parents=True, exist_ok=True)
            if "general" in new_settings and "launchOnStartup" in new_settings["general"]:
                self._set_windows_startup(bool(new_settings["general"]["launchOnStartup"]))
            self._save_state_unlocked()
        return {"ok": True, "settings": self.state["settings"]}

    def _resolve_existing_filepath(self, dl: Dict[str, Any]) -> str:
        """Resolve the actual downloaded file on disk, handling yt-dlp postprocessor/extension changes."""
        path = dl.get("filepath") or ""
        if path and os.path.isfile(path):
            return path

        out_dir = dl.get("output_folder") or (os.path.dirname(path) if path else "") or self.state["settings"]["downloads"]["outputFolder"]
        if not out_dir or not os.path.isdir(out_dir):
            return ""

        fname = dl.get("filename") or (os.path.basename(path) if path else "")
        if fname:
            cand = os.path.join(out_dir, fname)
            if os.path.isfile(cand):
                return cand

        stem = os.path.splitext(fname)[0] if fname else sanitize_filename(dl.get("title") or "")
        # Strip yt-dlp intermediate stream suffix like ".f137" or ".f140"
        clean_stem = re.sub(r"\.f\d{2,4}$", "", stem, flags=re.I)
        fmt_ext = (dl.get("format") or "").strip().lower()
        stems = [s for s in (clean_stem, stem, sanitize_filename(dl.get("title") or "")) if s]
        exts = [e for e in (fmt_ext, "mp4", "mkv", "webm", "mov", "mp3", "wav", "m4a", "ogg", "opus", "png", "jpg", "jpeg", "webp") if e]

        for st in stems:
            for ex in exts:
                cand = os.path.join(out_dir, f"{st}.{ex}")
                if os.path.isfile(cand):
                    return cand

        # Last resort: match files in out_dir starting with clean_stem (ignoring temp/part files)
        try:
            low_stems = [s.lower() for s in stems]
            matches = []
            for entry in os.scandir(out_dir):
                if not entry.is_file():
                    continue
                low_name = entry.name.lower()
                if low_name.endswith((".part", ".ytdl", ".tmp")):
                    continue
                entry_stem = os.path.splitext(low_name)[0]
                if any(entry_stem == ls or entry_stem.startswith(ls + ".") for ls in low_stems):
                    matches.append((entry.stat().st_mtime, entry.path))
            if matches:
                matches.sort(reverse=True)
                return matches[0][1]
        except OSError:
            pass
        return ""

    def open_file(self, dl_id: str) -> Dict[str, Any]:
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False, "error": "Download not found."}
            resolved = self._resolve_existing_filepath(dl)
            if resolved and resolved != dl.get("filepath"):
                dl["filepath"] = resolved
                dl["filename"] = os.path.basename(resolved)
                self._save_state_unlocked()
        if resolved and os.path.isfile(resolved):
            os.startfile(resolved)
            return {"ok": True}
        return {"ok": False, "error": "File does not exist on disk yet."}

    def open_folder(self, dl_id: str) -> Dict[str, Any]:
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False, "error": "Download not found."}
            resolved = self._resolve_existing_filepath(dl)
            if resolved and resolved != dl.get("filepath"):
                dl["filepath"] = resolved
                dl["filename"] = os.path.basename(resolved)
                self._save_state_unlocked()
            folder = dl.get("output_folder", "") or (os.path.dirname(resolved) if resolved else "")
        if resolved and os.path.isfile(resolved):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(resolved)])
            return {"ok": True}
        if folder and os.path.exists(folder):
            os.startfile(folder)
            return {"ok": True}
        return {"ok": False, "error": "Folder does not exist."}

    def pick_folder(self) -> Dict[str, Any]:
        if not self.window:
            return {"ok": False, "error": "Window not ready."}
        try:
            import webview
            result = self.window.create_file_dialog(webview.FOLDER_DIALOG)
            if result and len(result) > 0:
                return {"ok": True, "path": result[0]}
            return {"ok": False, "cancelled": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def get_storage_info(self) -> Dict[str, Any]:
        out_dir = self.state["settings"]["downloads"]["outputFolder"]
        Path(out_dir).mkdir(parents=True, exist_ok=True)
        total_used = 0
        file_count = 0
        try:
            for root, _, files in os.walk(out_dir):
                for f in files:
                    fp = os.path.join(root, f)
                    try:
                        total_used += os.path.getsize(fp)
                        file_count += 1
                    except OSError:
                        pass
            import shutil
            disk = shutil.disk_usage(out_dir)
            return {
                "outputFolder": out_dir,
                "folderBytes": total_used,
                "fileCount": file_count,
                "diskTotal": disk.total,
                "diskFree": disk.free,
            }
        except Exception:
            return {
                "outputFolder": out_dir,
                "folderBytes": 0,
                "fileCount": 0,
                "diskTotal": 0,
                "diskFree": 0,
            }

    def _get_ffmpeg_path(self) -> Optional[str]:
        local_exe = self.data_dir / "bin" / "ffmpeg.exe"
        if local_exe.exists():
            return str(local_exe)
        return shutil.which("ffmpeg")

    def get_ytdlp_update_status(self) -> Dict[str, Any]:
        return dict(self._ytdlp_update)

    def update_ytdlp_engine(self) -> Dict[str, Any]:
        if getattr(sys, "frozen", False):
            ver = self._ytdlp_update.get("version") or yt_dlp.version.__version__
            msg = f"Bundled engine (v{ver}) — updates ship with new app releases."
            self._ytdlp_update = {
                "updating": False,
                "version": ver,
                "message": msg,
                "error": "",
            }
            return {"ok": True, "updating": False, "message": msg}
        if self._ytdlp_update["updating"]:
            return {"ok": True, "updating": True}
        self._ytdlp_update["updating"] = True
        self._ytdlp_update["error"] = ""
        self._ytdlp_update["message"] = "Checking for updates..."

        def _worker() -> None:
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--upgrade", "--quiet", "yt-dlp"],
                    capture_output=True,
                    text=True,
                    creationflags=creation_flags,
                    timeout=120,
                )
                if proc.returncode != 0:
                    err = (proc.stderr or proc.stdout or "Update failed").strip()[:160]
                    self._ytdlp_update = {
                        "updating": False,
                        "version": self._ytdlp_update["version"],
                        "message": "",
                        "error": err,
                    }
                    return

                ver_proc = subprocess.run(
                    [sys.executable, "-c", "import yt_dlp; print(yt_dlp.version.__version__)"],
                    capture_output=True,
                    text=True,
                    creationflags=creation_flags,
                    timeout=15,
                )
                new_ver = (ver_proc.stdout or "").strip() or yt_dlp.version.__version__
                old_ver = self._ytdlp_update["version"]
                msg = f"Updated to {new_ver}" if new_ver != old_ver else f"Up to date ({new_ver})"
                self._ytdlp_update = {
                    "updating": False,
                    "version": new_ver,
                    "message": msg,
                    "error": "",
                }
                self.notify("Download Engine", msg)
            except Exception as e:
                self._ytdlp_update = {
                    "updating": False,
                    "version": self._ytdlp_update["version"],
                    "message": "",
                    "error": str(e)[:150],
                }

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "updating": True}

    def get_ffmpeg_status(self) -> Dict[str, Any]:
        path = self._get_ffmpeg_path()
        return {
            "installed": path is not None,
            "path": path or "",
            "installing": self._ffmpeg_install["installing"],
            "progress": self._ffmpeg_install["progress"],
            "error": self._ffmpeg_install["error"],
        }

    def install_ffmpeg(self) -> Dict[str, Any]:
        if self._ffmpeg_install["installing"]:
            return {"ok": True, "installing": True}
        if self._get_ffmpeg_path():
            return {"ok": True, "installed": True}

        self._ffmpeg_install = {"installing": True, "progress": 0.0, "error": ""}

        def _worker() -> None:
            bin_dir = self.data_dir / "bin"
            bin_dir.mkdir(parents=True, exist_ok=True)
            zip_path = self.data_dir / "temp" / "ffmpeg-essentials.zip"
            zip_path.parent.mkdir(parents=True, exist_ok=True)
            url = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    total = int(resp.headers.get("Content-Length", "0") or 0)
                    done = 0
                    with open(zip_path, "wb") as out:
                        while True:
                            chunk = resp.read(131072)
                            if not chunk:
                                break
                            out.write(chunk)
                            done += len(chunk)
                            if total > 0:
                                self._ffmpeg_install["progress"] = round((done / total) * 90.0, 1)

                self._ffmpeg_install["progress"] = 92.0
                with zipfile.ZipFile(zip_path, "r") as zf:
                    for member in zf.namelist():
                        base = os.path.basename(member).lower()
                        if base in ("ffmpeg.exe", "ffprobe.exe"):
                            target = bin_dir / base
                            tmp_target = bin_dir / f"{base}.tmp"
                            with zf.open(member) as src, open(tmp_target, "wb") as dst:
                                shutil.copyfileobj(src, dst)
                            os.replace(tmp_target, target)
                self._ffmpeg_install = {"installing": False, "progress": 100.0, "error": ""}
                self.notify("FFmpeg Ready", "4K merging and MP3/WAV conversion enabled.")
            except Exception as e:
                self._ffmpeg_install = {"installing": False, "progress": 0.0, "error": str(e)[:150]}
            finally:
                try:
                    if zip_path.exists():
                        zip_path.unlink()
                except OSError:
                    pass

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "installing": True}

    def extract_webpage_images(self, page_url: str) -> Dict[str, Any]:
        import html as html_lib

        page_url = (page_url or "").strip()
        if not page_url:
            return {"ok": False, "error": "Please enter a webpage URL."}
        if not re.match(r"^https?://", page_url, re.I):
            page_url = "https://" + page_url

        final_url = page_url
        raw_html = ""
        try:
            req = urllib.request.Request(
                page_url,
                headers={
                    "User-Agent": BROWSER_UA,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Upgrade-Insecure-Requests": "1",
                },
            )
            with _urlopen_media(req, timeout=8) as resp:
                final_url = resp.geturl()
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if "image/" in ctype:
                    name = os.path.basename(urllib.parse.urlparse(final_url).path) or "image"
                    return {"ok": True, "page_title": name, "images": [{"url": final_url, "title": name, "ext": "PNG"}]}
                raw_html = resp.read(2_500_000).decode("utf-8", errors="ignore")
        except Exception as e:
            # Fallback to Windows curl.exe (uses Schannel TLS when CDNs reject Python urllib TLS)
            try:
                creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                proc = subprocess.run(
                    [
                        "curl.exe", "-sSL", "--compressed", "--max-time", "10",
                        "-A", BROWSER_UA,
                        "-H", "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                        "-H", "Accept-Language: en-US,en;q=0.9",
                        page_url,
                    ],
                    capture_output=True,
                    creationflags=creation_flags,
                    timeout=12,
                )
                if proc.returncode == 0 and proc.stdout:
                    raw_html = proc.stdout[:2_500_000].decode("utf-8", errors="ignore")
                else:
                    return {"ok": False, "error": f"Could not load page: {str(e)[:120]}"}
            except Exception:
                return {"ok": False, "error": f"Could not load page: {str(e)[:120]}"}

        m_title = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.I | re.S)
        page_title = html_lib.unescape(m_title.group(1)).strip() if m_title else urllib.parse.urlparse(final_url).netloc

        candidates: List[str] = []
        # og:image / twitter:image
        for prop in ("og:image", "og:image:secure_url", "twitter:image"):
            val = self._extract_meta(raw_html, prop)
            if val:
                candidates.append(val)

        # <img src=... / data-src=... / data-lazy-src=... / srcset=...> and <source srcset=...>
        for attr in re.findall(r'<(?:img|source)[^>]+(?:src|data-src|data-original|data-lazy-src)=["\']([^"\']+)["\']', raw_html, re.I):
            candidates.append(attr)
        for srcset in re.findall(r'<(?:img|source)[^>]+(?:srcset|data-srcset)=["\']([^"\']+)["\']', raw_html, re.I):
            first = srcset.split(",")[0].strip().split(" ")[0]
            if first:
                candidates.append(first)
        for lnk in re.findall(r'<link[^>]+rel=["\']image_src["\'][^>]+href=["\']([^"\']+)["\']', raw_html, re.I):
            candidates.append(lnk)
        for bg in re.findall(r'background-image\s*:\s*url\(\s*["\']?([^"\')\s]+)["\']?\s*\)', raw_html, re.I):
            candidates.append(bg)
        # Direct image URLs in HTML/JSON
        for raw_u in re.findall(r'https?://[^\s"\'<>\\]+\.(?:png|jpe?g|webp|gif|svg|avif)(?:\?[^\s"\'<>\\]*)?', raw_html, re.I):
            candidates.append(raw_u)

        seen = set()
        images = []
        for c in candidates:
            c = html_lib.unescape(c).strip()
            if not c or c.startswith("data:") or "1x1" in c.lower() or "pixel" in c.lower():
                continue
            abs_url = urllib.parse.urljoin(final_url, c)
            if not re.match(r"^https?://", abs_url, re.I):
                continue
            if abs_url in seen:
                continue
            seen.add(abs_url)
            path_part = urllib.parse.urlparse(abs_url).path
            base_name = urllib.parse.unquote(os.path.basename(path_part)) or f"image_{len(images)+1}"
            ext = os.path.splitext(base_name)[1].lstrip(".").upper()
            if ext == "JPEG":
                ext = "JPG"
            if ext not in ("PNG", "JPG", "WEBP", "GIF", "SVG", "AVIF"):
                ext = "PNG"
            images.append({
                "url": abs_url,
                "title": os.path.splitext(base_name)[0] or base_name,
                "ext": ext,
            })
            if len(images) >= 80:
                break

        raw_low = raw_html.lower()
        has_gate = any(
            marker in raw_low
            for marker in ("cf-browser-verification", "challenge-platform", "cf-turnstile", "g-recaptcha", "h-captcha")
        )
        if not images and has_gate:
            return {
                "ok": False,
                "error": "This website requires human verification (anti-bot / CAPTCHA gate) and cannot be scanned automatically. Open the page in your browser and right-click an image → Send to Echo.",
            }

        return {"ok": True, "page_title": page_title, "images": images}

    def read_image_data_url(self, dl_id: str) -> Dict[str, Any]:
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False}
            path = dl.get("filepath", "")
            url = dl.get("url", "")
        if path and os.path.exists(path):
            try:
                ext = os.path.splitext(path)[1].lstrip(".").lower() or "png"
                mime = "image/jpeg" if ext in ("jpg", "jpeg") else ("image/svg+xml" if ext == "svg" else f"image/{ext}")
                with open(path, "rb") as f:
                    b64 = base64.b64encode(f.read()).decode("ascii")
                return {"ok": True, "src": f"data:{mime};base64,{b64}"}
            except Exception:
                pass
        return {"ok": bool(url), "src": url}

    def convert_image(self, dl_id: str, target_format: str) -> Dict[str, Any]:
        fmt = (target_format or "PNG").strip().upper()
        pil_fmt_map = {
            "PNG": ("PNG", "png"),
            "JPG": ("JPEG", "jpg"),
            "JPEG": ("JPEG", "jpg"),
            "WEBP": ("WEBP", "webp"),
            "GIF": ("GIF", "gif"),
            "BMP": ("BMP", "bmp"),
            "ICO": ("ICO", "ico"),
            "PDF": ("PDF", "pdf"),
        }
        if fmt not in pil_fmt_map:
            return {"ok": False, "error": f"Unsupported target format: {fmt}"}
        pil_fmt, ext = pil_fmt_map[fmt]

        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False, "error": "Download not found."}
            src_path = dl.get("filepath", "")
            title = dl.get("title") or "Converted Image"
            out_dir = dl.get("output_folder") or self.state["settings"]["downloads"]["outputFolder"]
            platform = dl.get("platform") or "Direct HTTP"
            url = dl.get("url") or ""

        if not src_path or not os.path.exists(src_path):
            return {"ok": False, "error": "Source image file not found on disk."}

        try:
            from PIL import Image, ImageOps

            Path(out_dir).mkdir(parents=True, exist_ok=True)
            stem = sanitize_filename(os.path.splitext(os.path.basename(src_path))[0] or title)
            out_name = f"{stem}.{ext}"
            out_path = os.path.join(out_dir, out_name)
            idx = 1
            while os.path.exists(out_path):
                out_name = f"{stem} ({idx}).{ext}"
                out_path = os.path.join(out_dir, out_name)
                idx += 1

            with Image.open(src_path) as im:
                im = ImageOps.exif_transpose(im)
                if pil_fmt in ("JPEG", "PDF", "BMP"):
                    if im.mode in ("RGBA", "LA", "P"):
                        bg = Image.new("RGB", im.size, (255, 255, 255))
                        rgba = im.convert("RGBA")
                        bg.paste(rgba, mask=rgba.split()[3])
                        im = bg
                    elif im.mode != "RGB":
                        im = im.convert("RGB")
                elif pil_fmt == "ICO":
                    im = im.convert("RGBA")
                    im.save(out_path, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
                if pil_fmt != "ICO":
                    save_kwargs = {"quality": 95} if pil_fmt in ("JPEG", "WEBP") else {}
                    im.save(out_path, format=pil_fmt, **save_kwargs)

            out_size = os.path.getsize(out_path)
            new_id = f"dl-{uuid.uuid4().hex[:8]}"
            with self.lock:
                new_item = {
                    "id": new_id,
                    "url": url,
                    "title": f"{title} ({fmt})",
                    "filename": out_name,
                    "platform": platform,
                    "format": fmt,
                    "quality": "Original",
                    "mode": "video+audio",
                    "thumbnail": "",
                    "creator": "",
                    "duration": "—",
                    "size_bytes": out_size,
                    "downloaded_bytes": out_size,
                    "progress": 100.0,
                    "speed_bps": 0,
                    "eta_seconds": 0,
                    "status": "completed",
                    "error": "",
                    "output_folder": out_dir,
                    "filepath": out_path,
                    "queue_order": 1,
                    "created_at": time.time(),
                    "completed_at": time.time(),
                    "is_demo": False,
                    "manual_hold": False,
                }
                self.state["downloads"].insert(0, new_item)
                self._add_history(new_item, "completed")
                self._save_state_unlocked()
            return {"ok": True, "id": new_id, "filename": out_name, "filepath": out_path}
        except Exception as e:
            return {"ok": False, "error": f"Conversion failed: {e}"}

    def strip_image_exif(self, dl_id: str) -> Dict[str, Any]:
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False, "error": "Download not found."}
            src_path = dl.get("filepath", "")
        if not src_path or not os.path.exists(src_path):
            return {"ok": False, "error": "Image file not found on disk."}

        try:
            from PIL import Image, ImageOps

            ext = os.path.splitext(src_path)[1].lstrip(".").upper()
            pil_fmt = "JPEG" if ext in ("JPG", "JPEG") else ("WEBP" if ext == "WEBP" else ("PNG" if ext == "PNG" else ext))
            tmp_path = f"{src_path}.clean.tmp"

            with Image.open(src_path) as im:
                im = ImageOps.exif_transpose(im)
                # Copy pure pixel data without info/exif/icc/xmp metadata
                clean = Image.new(im.mode, im.size)
                clean.putdata(list(im.getdata()))
                save_kwargs = {"quality": 95} if pil_fmt in ("JPEG", "WEBP") else {}
                clean.save(tmp_path, format=pil_fmt, **save_kwargs)

            os.replace(tmp_path, src_path)
            new_size = os.path.getsize(src_path)
            with self.lock:
                dl = self._find_dl(dl_id)
                if dl:
                    dl["size_bytes"] = new_size
                    dl["downloaded_bytes"] = new_size
                    self._save_state_unlocked()
            return {"ok": True, "size_bytes": new_size}
        except Exception as e:
            return {"ok": False, "error": f"EXIF strip failed: {e}"}

    def compute_checksum(self, dl_id: str) -> Dict[str, Any]:
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False, "error": "Download not found."}
            path = dl.get("filepath", "")
            filename = dl.get("filename", "")
        if not path or not os.path.exists(path):
            return {"ok": False, "error": "File does not exist on disk yet."}
        try:
            h_sha256 = hashlib.sha256()
            h_md5 = hashlib.md5()
            h_sha1 = hashlib.sha1()
            size = os.path.getsize(path)
            with open(path, "rb") as f:
                while True:
                    chunk = f.read(1048576)
                    if not chunk:
                        break
                    h_sha256.update(chunk)
                    h_md5.update(chunk)
                    h_sha1.update(chunk)
            return {
                "ok": True,
                "filename": filename,
                "size_bytes": size,
                "sha256": h_sha256.hexdigest(),
                "md5": h_md5.hexdigest(),
                "sha1": h_sha1.hexdigest(),
            }
        except Exception as e:
            return {"ok": False, "error": str(e)}

    # System Tray & Native Toast Notifications
    def _register_windows_aumid(self) -> None:
        if winreg is None:
            return
        try:
            icon_path = self.base_dir / "ui" / "icon.png"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\AppUserModelId\Echo.DownloadManager") as key:
                winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, "Echo Download Manager")
                if icon_path.exists():
                    winreg.SetValueEx(key, "IconUri", 0, winreg.REG_SZ, str(icon_path))
        except Exception:
            pass

    def start_tray(self) -> None:
        self._register_windows_aumid()
        if self._tray_icon is not None:
            return
        try:
            import pystray
            from PIL import Image, ImageDraw

            logo_path = self.base_dir / "ui" / "icon.png"
            if logo_path.exists():
                img = Image.open(logo_path).convert("RGBA").resize((64, 64), Image.Resampling.LANCZOS)
            else:
                img = Image.new("RGBA", (64, 64), (14, 16, 21, 255))
                draw = ImageDraw.Draw(img)
                draw.rounded_rectangle([4, 4, 60, 60], radius=14, fill=(20, 23, 31, 255), outline=(43, 140, 255, 255), width=3)
                draw.line([(32, 16), (32, 40)], fill=(43, 140, 255, 255), width=5)
                draw.line([(21, 30), (32, 41), (43, 30)], fill=(43, 140, 255, 255), width=5)
                draw.line([(20, 48), (44, 48)], fill=(242, 244, 248, 255), width=4)

            def on_show(icon, item):
                if self.window:
                    threading.Thread(target=self._show_window, daemon=True).start()

            def on_pause_all(icon, item):
                self.stop_all()

            def on_quit(icon, item):
                self.quit_app()

            menu = pystray.Menu(
                pystray.MenuItem("Show Echo Download Manager", on_show, default=True),
                pystray.MenuItem("Pause All", on_pause_all),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit Echo Download Manager", on_quit),
            )
            self._tray_icon = pystray.Icon("Echo Download Manager", img, "Echo Download Manager", menu)
            threading.Thread(target=self._tray_icon.run, daemon=True).start()
        except Exception:
            self._tray_icon = None

    def _show_window(self) -> None:
        if self.window:
            try:
                self.window.show()
                self.window.restore()
            except Exception:
                pass

    def get_exclusions(self) -> List[str]:
        raw = self.state["settings"]["downloads"].get("excludedDomains", "") or ""
        return [p.strip() for p in re.split(r"[\r\n,]+", raw) if p.strip() and not p.strip().startswith("#")]

    def is_url_excluded(self, url: str) -> bool:
        import fnmatch
        patterns = self.get_exclusions()
        if not patterns or not url:
            return False
        parsed = urllib.parse.urlparse(url if re.match(r"^https?://", url, re.I) else f"https://{url}")
        host = (parsed.netloc or "").lower().split(":")[0]
        no_scheme = f"{host}{parsed.path or '/'}" + (f"?{parsed.query}" if parsed.query else "")
        full_low = url.lower()
        for pat in patterns:
            p = pat.lower()
            if "/" in p or "://" in p:
                target = full_low if "://" in p else no_scheme
                if fnmatch.fnmatch(target, p) or fnmatch.fnmatch(no_scheme, p.lstrip("*/")):
                    return True
            else:
                if "*" in p or "?" in p:
                    if fnmatch.fnmatch(host, p):
                        return True
                elif host == p or host.endswith(f".{p}"):
                    return True
        return False

    def add_exclusion(self, pattern: str) -> List[str]:
        pat = (pattern or "").strip()
        if not pat:
            return self.get_exclusions()
        with self.lock:
            items = self.get_exclusions()
            if pat.lower() not in {x.lower() for x in items}:
                items.append(pat)
                self.state["settings"]["downloads"]["excludedDomains"] = "\n".join(items)
                self._save_state_unlocked()
            return items

    def remove_exclusion(self, pattern: str) -> List[str]:
        pat = (pattern or "").strip().lower()
        with self.lock:
            items = [x for x in self.get_exclusions() if x.lower() != pat]
            self.state["settings"]["downloads"]["excludedDomains"] = "\n".join(items)
            self._save_state_unlocked()
            return items

    def stop_qr_share(self) -> Dict[str, Any]:
        if self._qr_server is not None:
            try:
                self._qr_server.shutdown()
                self._qr_server.server_close()
            except Exception:
                pass
            self._qr_server = None
        self._qr_token = ""
        self._qr_filepath = ""
        return {"ok": True}

    def start_qr_share(self, dl_id: str) -> Dict[str, Any]:
        """Temporarily serve a completed file on the local Wi-Fi and return a QR code data URL."""
        import io
        import mimetypes
        import socket
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import qrcode

        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False, "error": "Download not found."}
            filepath = dl.get("filepath", "") or ""
            filename = dl.get("filename") or os.path.basename(filepath) or "download"

        if not filepath or not os.path.exists(filepath):
            return {"ok": False, "error": "File does not exist on disk."}

        self.stop_qr_share()
        token = uuid.uuid4().hex[:12]
        self._qr_token = token
        self._qr_filepath = filepath
        engine = self

        class _LanFileHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def do_GET(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path != f"/dl/{engine._qr_token}" or not os.path.exists(engine._qr_filepath):
                    self.send_error(404, "Not found")
                    return
                fpath = engine._qr_filepath
                fname = os.path.basename(fpath)
                fsize = os.path.getsize(fpath)
                ctype = mimetypes.guess_type(fpath)[0] or "application/octet-stream"

                range_hdr = self.headers.get("Range")
                start, end = 0, fsize - 1
                status = 200
                if range_hdr and fsize > 0:
                    m = re.match(r"bytes=(\d+)-(\d*)", range_hdr)
                    if m:
                        start = int(m.group(1))
                        if m.group(2):
                            end = min(fsize - 1, int(m.group(2)))
                        status = 206

                length = max(0, end - start + 1)
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(length))
                self.send_header("Accept-Ranges", "bytes")
                if status == 206:
                    self.send_header("Content-Range", f"bytes {start}-{end}/{fsize}")
                safe_disp = urllib.parse.quote(fname)
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{safe_disp}")
                self.end_headers()

                with open(fpath, "rb") as f:
                    f.seek(start)
                    rem = length
                    while rem > 0:
                        chunk = f.read(min(262144, rem))
                        if not chunk:
                            break
                        try:
                            self.wfile.write(chunk)
                        except OSError:
                            break
                        rem -= len(chunk)

        class _LanServer(ThreadingHTTPServer):
            allow_reuse_address = True
            daemon_threads = True

        try:
            srv = _LanServer(("0.0.0.0", 0), _LanFileHandler)
            port = srv.server_address[1]
            self._qr_server = srv
            threading.Thread(target=srv.serve_forever, daemon=True).start()
        except Exception as e:
            return {"ok": False, "error": f"Could not start Wi-Fi share server: {e}"}

        lan_ip = "127.0.0.1"
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            lan_ip = s.getsockname()[0]
            s.close()
        except Exception:
            pass

        share_url = f"http://{lan_ip}:{port}/dl/{token}"
        qr = qrcode.QRCode(version=1, box_size=8, border=2)
        qr.add_data(share_url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#090a0d", back_color="#ffffff")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")

        return {
            "ok": True,
            "url": share_url,
            "qr_data_url": f"data:image/png;base64,{b64}",
            "filename": filename,
            "size_bytes": os.path.getsize(filepath),
        }

    def start_extension_bridge(self, port: int = 47392) -> None:
        """Start local loopback HTTP bridge (127.0.0.1) for the Chrome/Edge 'Send to Echo' extension."""
        if self._bridge_server is not None:
            return
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        engine = self

        class _ReuseThreadingServer(ThreadingHTTPServer):
            allow_reuse_address = True
            daemon_threads = True

        class _BridgeHandler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:
                return

            def _send_json(self, code: int, data: Dict[str, Any]) -> None:
                body = json.dumps(data).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Access-Control-Allow-Private-Network", "true")
                self.end_headers()
                self.wfile.write(body)

            def do_OPTIONS(self) -> None:
                self.send_response(204)
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")
                self.send_header("Access-Control-Allow-Private-Network", "true")
                self.end_headers()

            def do_GET(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path == "/ping":
                    self._send_json(200, {"ok": True, "app": "Echo Download Manager", "version": APP_VERSION})
                    return
                if parsed.path == "/show":
                    threading.Thread(target=engine._show_window, daemon=True).start()
                    self._send_json(200, {"ok": True})
                    return
                if parsed.path == "/exclusions":
                    self._send_json(200, {"ok": True, "exclusions": engine.get_exclusions()})
                    return
                if parsed.path == "/analyze":
                    qs = urllib.parse.parse_qs(parsed.query)
                    target = (qs.get("url") or [""])[0].strip()
                    if not target:
                        self._send_json(400, {"ok": False, "error": "Missing url parameter"})
                        return
                    self._send_json(200, engine.analyze_url(target))
                    return
                self._send_json(404, {"ok": False, "error": "Not found"})

            def do_POST(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                if parsed.path not in ("/add", "/exclusions"):
                    self._send_json(404, {"ok": False, "error": "Not found"})
                    return
                try:
                    length = int(self.headers.get("Content-Length", "0") or 0)
                    raw = self.rfile.read(min(length, 1_048_576)) if length > 0 else b"{}"
                    data = json.loads(raw.decode("utf-8") or "{}")
                except Exception:
                    self._send_json(400, {"ok": False, "error": "Invalid JSON body"})
                    return

                if parsed.path == "/exclusions":
                    act = (data.get("action") or "add").lower()
                    pat = (data.get("pattern") or "").strip()
                    excls = engine.remove_exclusion(pat) if act == "remove" else engine.add_exclusion(pat)
                    if engine.window:
                        try:
                            engine.window.evaluate_js("window.__echoRefreshSnapshot && window.__echoRefreshSnapshot()")
                        except Exception:
                            pass
                    self._send_json(200, {"ok": True, "exclusions": excls})
                    return

                url = (data.get("url") or "").strip()
                if not url:
                    self._send_json(400, {"ok": False, "error": "URL is required"})
                    return

                if not data.get("force") and not data.get("open_modal") and engine.is_url_excluded(url):
                    self._send_json(403, {"ok": False, "excluded": True, "error": "Domain/URL is in your Exclusion List."})
                    return

                if data.get("open_modal"):
                    threading.Thread(target=engine._show_window, daemon=True).start()
                    if engine.window:
                        try:
                            engine.window.evaluate_js(f"window.__echoOpenAddUrl && window.__echoOpenAddUrl({json.dumps(url)})")
                        except Exception:
                            pass
                    self._send_json(200, {"ok": True, "opened_modal": True})
                    return

                meta = engine.analyze_url(url)
                if not meta.get("ok"):
                    self._send_json(400, meta)
                    return

                image_exts = {"PNG", "JPG", "JPEG", "WEBP", "GIF", "BMP", "SVG", "AVIF", "ICO", "PDF"}
                audio_exts = {"MP3", "WAV"}

                if data.get("thumbnail_only"):
                    thumb = engine._upgrade_thumbnail_url(meta.get("thumbnail") or "")
                    if not thumb:
                        self._send_json(400, {"ok": False, "error": "No thumbnail available for this URL"})
                        return
                    m_ext = re.search(r"\.([a-z0-9]+)(?:\?.*)?$", thumb, re.I)
                    t_fmt = (m_ext.group(1).upper() if m_ext else "JPG")
                    if t_fmt == "JPEG":
                        t_fmt = "JPG"
                    if t_fmt not in image_exts or t_fmt == "PDF":
                        t_fmt = "JPG"
                    payload = {
                        "url": thumb,
                        "title": f"{meta.get('title') or data.get('title') or 'Media'} (Thumbnail)",
                        "platform": meta.get("platform") or "",
                        "thumbnail": thumb,
                        "creator": meta.get("creator") or "",
                        "duration": "—",
                        "size_bytes": 0,
                        "format": t_fmt,
                        "quality": "Original",
                        "mode": "image",
                        "duplicate_action": "auto_rename",
                    }
                else:
                    req_fmt = (data.get("format") or "AUTO").upper()
                    fmt = meta.get("suggestedFormat") or engine.state["settings"]["formats"]["defaultFormat"] if req_fmt == "AUTO" else req_fmt
                    mode = "audio" if fmt in audio_exts else ("image" if fmt in image_exts else "video+audio")
                    payload = {
                        "url": url,
                        "title": (data.get("title") or "").strip() or meta.get("title") or "Browser Download",
                        "platform": meta.get("platform") or "",
                        "thumbnail": meta.get("thumbnail") or "",
                        "creator": meta.get("creator") or "",
                        "duration": meta.get("duration") or "—",
                        "size_bytes": meta.get("size_bytes") or 0,
                        "format": fmt,
                        "quality": data.get("quality") or engine.state["settings"]["formats"]["defaultQuality"],
                        "mode": mode,
                        "duplicate_action": "auto_rename",
                    }

                start_now = bool(data.get("start_now", True))
                res = engine.add_download(payload, start_now=start_now)
                if res.get("ok") and engine.window:
                    try:
                        engine.window.evaluate_js("window.__echoRefreshSnapshot && window.__echoRefreshSnapshot()")
                    except Exception:
                        pass
                self._send_json(200 if res.get("ok") else 400, {**res, "title": payload["title"]})

        try:
            srv = _ReuseThreadingServer(("127.0.0.1", port), _BridgeHandler)
            self._bridge_server = srv
            threading.Thread(target=srv.serve_forever, daemon=True).start()
        except Exception:
            self._bridge_server = None

    def notify(self, title: str, message: str, is_error: bool = False) -> None:
        try:
            notifs = self.state["settings"].get("notifications", {})
            if is_error and not notifs.get("notifyOnError", True):
                return
            if not is_error and not notifs.get("notifyOnComplete", True):
                return

            import xml.sax.saxutils as saxutils
            safe_title = saxutils.escape(title[:80])
            safe_msg = saxutils.escape(message[:200])
            ps_script = (
                "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null;"
                "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null;"
                f"$xml = New-Object Windows.Data.Xml.Dom.XmlDocument;"
                f"$xml.LoadXml('<toast><visual><binding template=\"ToastGeneric\"><text>{safe_title}</text><text>{safe_msg}</text></binding></visual></toast>');"
                "$toast = [Windows.UI.Notifications.ToastNotification]::new($xml);"
                "[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('Echo.DownloadManager').Show($toast)"
            )
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            subprocess.Popen(
                ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script],
                creationflags=creation_flags,
            )
        except Exception:
            if self._tray_icon is not None:
                try:
                    self._tray_icon.notify(message[:200], title[:64])
                except Exception:
                    pass

    def get_app_update_status(self) -> Dict[str, Any]:
        return dict(self._app_update)

    def check_for_app_update(self, silent: bool = False) -> Dict[str, Any]:
        if self._app_update.get("checking") or self._app_update.get("downloading"):
            return {"ok": True, **self.get_app_update_status()}

        self._app_update.update({
            "checking": True,
            "error": "",
            "message": "Checking for updates...",
        })

        def _worker() -> None:
            try:
                req = urllib.request.Request(
                    GITHUB_LATEST_RELEASE_API,
                    headers={
                        "User-Agent": f"EchoDownloadManager/{APP_VERSION}",
                        "Accept": "application/vnd.github+json",
                    },
                )
                with _urlopen_media(req, timeout=8) as resp:
                    release = json.loads(resp.read().decode("utf-8"))

                tag = (release.get("tag_name") or "").strip()
                latest_ver = re.sub(r"^v", "", tag, flags=re.I) or APP_VERSION
                is_newer = _parse_semver(latest_ver) > _parse_semver(APP_VERSION)

                assets = release.get("assets") or []
                chosen = None
                for a in assets:
                    name = (a.get("name") or "").lower()
                    if name.endswith(".exe") and "setup" in name:
                        chosen = a
                        break
                if chosen is None:
                    for a in assets:
                        if (a.get("name") or "").lower().endswith(".exe"):
                            chosen = a
                            break

                digest = (chosen.get("digest") or "") if chosen else ""
                sha256 = digest.split(":", 1)[1].strip().lower() if digest.startswith("sha256:") else ""
                dl_url = (chosen.get("browser_download_url") or "") if chosen else ""
                asset_name = (chosen.get("name") or "") if chosen else ""
                asset_size = int((chosen.get("size") or 0) if chosen else 0)

                if is_newer and dl_url:
                    msg = f"Update v{latest_ver} available"
                elif is_newer:
                    msg = f"v{latest_ver} released (installer asset pending)"
                else:
                    msg = f"Up to date (v{APP_VERSION})"

                self._app_update.update({
                    "checking": False,
                    "available": bool(is_newer and dl_url),
                    "latest_version": latest_ver,
                    "release_name": release.get("name") or f"v{latest_ver}",
                    "notes": (release.get("body") or "").strip()[:1200],
                    "download_url": dl_url,
                    "asset_name": asset_name,
                    "asset_size": asset_size,
                    "sha256": sha256,
                    "html_url": release.get("html_url") or f"https://github.com/{GITHUB_REPO}/releases",
                    "message": msg,
                    "error": "",
                })
                if is_newer and dl_url:
                    self.notify("Echo Update Available", f"Version {latest_ver} is ready to install.")
            except urllib.error.HTTPError as he:
                if he.code == 404:
                    self._app_update.update({
                        "checking": False,
                        "available": False,
                        "message": f"Up to date (v{APP_VERSION})",
                        "error": "",
                    })
                else:
                    self._app_update.update({
                        "checking": False,
                        "message": "",
                        "error": "" if silent else f"Update check failed (HTTP {he.code})",
                    })
            except Exception as e:
                self._app_update.update({
                    "checking": False,
                    "message": "",
                    "error": "" if silent else str(e)[:140],
                })

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "checking": True}

    def download_and_install_app_update(self) -> Dict[str, Any]:
        if self._app_update.get("downloading") or self._app_update.get("installing"):
            return {"ok": True, **self.get_app_update_status()}
        dl_url = self._app_update.get("download_url") or ""
        if not self._app_update.get("available") or not dl_url:
            return {"ok": False, "error": "No update package available."}

        self._app_update.update({
            "downloading": True,
            "installing": False,
            "progress": 0.0,
            "error": "",
            "message": "Downloading update...",
        })

        def _worker() -> None:
            temp_dir = self.data_dir / "temp"
            temp_dir.mkdir(parents=True, exist_ok=True)
            fname = sanitize_filename(self._app_update.get("asset_name") or "EchoDownloadManager_Setup.exe")
            if not fname.lower().endswith(".exe"):
                fname += ".exe"
            dest = temp_dir / fname
            part = temp_dir / f"{fname}.part"
            try:
                req = urllib.request.Request(dl_url, headers={"User-Agent": f"EchoDownloadManager/{APP_VERSION}"})
                hasher = hashlib.sha256()
                with urllib.request.urlopen(req, timeout=30) as resp:
                    total = int(resp.headers.get("Content-Length", "0") or self._app_update.get("asset_size") or 0)
                    done = 0
                    with open(part, "wb") as out:
                        while True:
                            chunk = resp.read(131072)
                            if not chunk:
                                break
                            out.write(chunk)
                            hasher.update(chunk)
                            done += len(chunk)
                            if total > 0:
                                self._app_update["progress"] = round((done / total) * 100.0, 1)

                expected_sha = (self._app_update.get("sha256") or "").strip().lower()
                if expected_sha and hasher.hexdigest().lower() != expected_sha:
                    try:
                        part.unlink()
                    except OSError:
                        pass
                    self._app_update.update({
                        "downloading": False,
                        "progress": 0.0,
                        "message": "",
                        "error": "Update verification failed (SHA-256 mismatch).",
                    })
                    return

                os.replace(part, dest)

                if not getattr(sys, "frozen", False):
                    self._app_update.update({
                        "downloading": False,
                        "installing": False,
                        "progress": 100.0,
                        "message": f"Downloaded {fname} (dev mode: run manually)",
                        "error": "",
                    })
                    try:
                        subprocess.Popen(["explorer", "/select,", os.path.normpath(str(dest))])
                    except Exception:
                        pass
                    return

                self._app_update.update({
                    "downloading": False,
                    "installing": True,
                    "progress": 100.0,
                    "message": "Installing update and restarting...",
                    "error": "",
                })
                creation_flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                subprocess.Popen(
                    [
                        str(dest),
                        "/VERYSILENT",
                        "/SUPPRESSMSGBOXES",
                        "/NORESTART",
                        "/CLOSEAPPLICATIONS",
                        "/RELAUNCH_ECHO",
                    ],
                    creationflags=creation_flags,
                    close_fds=True,
                )
                time.sleep(0.25)
                self.quit_app()
                time.sleep(0.35)
                os._exit(0)
            except Exception as e:
                try:
                    if part.exists():
                        part.unlink()
                except OSError:
                    pass
                self._app_update.update({
                    "downloading": False,
                    "installing": False,
                    "progress": 0.0,
                    "message": "",
                    "error": str(e)[:150],
                })

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "downloading": True}

    def quit_app(self) -> None:
        self._stop_event.set()
        self._save_state()
        if self._tray_icon is not None:
            try:
                self._tray_icon.stop()
            except Exception:
                pass
            self._tray_icon = None
        if self._bridge_server is not None:
            try:
                self._bridge_server.shutdown()
            except Exception:
                pass
            self._bridge_server = None
        self.stop_qr_share()
        if self.window:
            threading.Thread(target=self.window.destroy, daemon=True).start()

    # Window controls (dispatched off the js_api RPC thread to avoid WinForms/WebView2 deadlocks)
    def window_minimize(self) -> None:
        if self.window:
            threading.Thread(target=self.window.minimize, daemon=True).start()

    def window_toggle_maximize(self) -> None:
        if self.window:
            threading.Thread(target=self._toggle_max, daemon=True).start()

    def _toggle_max(self) -> None:
        if not self.window:
            return
        native = getattr(self.window, "native", None)
        hwnd = 0
        if native is not None:
            try:
                hwnd = int(native.Handle.ToInt64())
            except Exception:
                hwnd = 0

        if hwnd:
            user32 = ctypes.windll.user32
            SWP_NOZORDER = 0x0004
            SWP_NOACTIVATE = 0x0010
            if getattr(self, "_is_maximized", False):
                nx, ny, nw, nh = getattr(self, "_normal_rect", (60, 40, 1180, 760))
                user32.SetWindowPos(hwnd, 0, nx, ny, nw, nh, SWP_NOZORDER | SWP_NOACTIVATE)
                self._is_maximized = False
            else:
                rect = wintypes.RECT()
                if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    self._normal_rect = (rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top)
                else:
                    self._normal_rect = (self.window.x, self.window.y, self.window.width, self.window.height)
                wl, wt, ww, wh = get_monitor_work_area(hwnd)
                user32.SetWindowPos(hwnd, 0, wl, wt, ww, wh, SWP_NOZORDER | SWP_NOACTIVATE)
                self._is_maximized = True
            return

        if getattr(self, "_is_maximized", False):
            nx, ny, nw, nh = getattr(self, "_normal_bounds", (60, 40, 1180, 760))
            self.window.move(nx, ny)
            self.window.resize(nw, nh)
            self._is_maximized = False
        else:
            self._normal_bounds = (
                self.window.x,
                self.window.y,
                self.window.width,
                self.window.height,
            )
            wl, wt, ww, wh = get_windows_work_area()
            self.window.move(wl, wt)
            self.window.resize(ww, wh)
            self._is_maximized = True

    def window_close(self) -> None:
        if self.state["settings"]["general"].get("minimizeToTray", True) and self._tray_icon is not None:
            if self.window:
                threading.Thread(target=self.window.hide, daemon=True).start()
            return
        self.quit_app()

    # ---------- Internal Workers ----------

    def _find_dl(self, dl_id: str) -> Optional[Dict[str, Any]]:
        for d in self.state["downloads"]:
            if d["id"] == dl_id:
                return d
        return None

    def _scheduler_loop(self) -> None:
        tick = 0
        while not self._stop_event.is_set():
            time.sleep(0.8)
            tick += 1
            with self.lock:
                active_cnt = sum(
                    1 for d in self.state["downloads"]
                    if d["status"] in ("downloading", "fetching")
                )
                # Periodic checkpoint every ~3.2s so progress survives sudden PC shutdown
                if active_cnt > 0 and tick % 4 == 0:
                    self._save_state_unlocked()

                if not self.state["settings"]["queue"].get("autoStartQueue", True):
                    continue
                max_conc = int(self.state["settings"]["downloads"].get("maxConcurrent", 2))
                if active_cnt >= max_conc:
                    continue
                queued_items = [
                    d for d in sorted(self.state["downloads"], key=lambda x: x.get("queue_order", 9999))
                    if d["status"] == "queued" and not d.get("is_demo", False) and not d.get("manual_hold", False)
                ]
                if queued_items:
                    for item in queued_items[: max_conc - active_cnt]:
                        item["status"] = "downloading"
                        self._active_flags[item["id"]] = "run"
                        t = threading.Thread(target=self._run_download_worker, args=(item["id"],), daemon=True)
                        self._active_threads[item["id"]] = t
                        t.start()
                    self._save_state_unlocked()

    def _run_download_worker(self, dl_id: str) -> None:
        try:
            with self.lock:
                dl = self._find_dl(dl_id)
                if not dl:
                    return
                is_demo = dl.get("is_demo", False)
                url = dl["url"]
                filepath = dl["filepath"]
                fmt = dl.get("format", "MP4").lower()
                mode = dl.get("mode", "video+audio")
                quality = dl.get("quality", "1080p")

            if is_demo:
                self._run_demo_simulation(dl_id)
                return

            if detect_platform(url) == "Spotify":
                cached = self._analyze_cache.get(url) or self._resolve_spotify(url)
                search_q = cached.get("search_query") or f"ytsearch1:{cached.get('title', 'Spotify Track')} audio"
                self._run_ytdlp_download(dl_id, search_q, filepath, fmt, "audio", quality)
                return

            if detect_platform(url) == "Suno AI":
                cached = self._analyze_cache.get(url) or self._resolve_suno(url)
                media_url = cached.get("media_url") or url
                suno_headers = {
                    "Referer": "https://suno.com/",
                    "Origin": "https://suno.com",
                }
                self._run_direct_http_download(dl_id, media_url, filepath, extra_headers=suno_headers)
                with self.lock:
                    dl = self._find_dl(dl_id)
                    if dl and dl.get("status") == "failed" and "403" in dl.get("error", ""):
                        dl["error"] = "Suno AI blocks unauthenticated direct downloads (HTTP 403)"
                        self._save_state_unlocked()
                return

            if detect_platform(url) == "Pinterest":
                cached = self._analyze_cache.get(url) or self._resolve_pinterest(url)
                if cached and cached.get("is_image") and cached.get("media_url"):
                    self._run_direct_http_download(dl_id, cached["media_url"], filepath)
                    return

            if is_direct_media_url(url) or mode == "image" or fmt.upper() in ("PNG", "JPG", "JPEG", "WEBP", "GIF", "BMP", "SVG", "AVIF", "ICO"):
                self._run_direct_http_download(dl_id, url, filepath)
            else:
                self._run_ytdlp_download(dl_id, url, filepath, fmt, mode, quality)
        except Exception as e:
            with self.lock:
                dl = self._find_dl(dl_id)
                if dl:
                    dl["status"] = "failed"
                    dl["speed_bps"] = 0
                    dl["error"] = str(e)[:180]
                    self._add_history(dl, "failed")
                    self._save_state_unlocked()

    def _run_demo_simulation(self, dl_id: str) -> None:
        """Smoothly simulates progress for seeded sample entries so users can test pause/resume/cancel."""
        while not self._stop_event.is_set():
            time.sleep(0.35)
            with self.lock:
                flag = self._active_flags.get(dl_id, "run")
                dl = self._find_dl(dl_id)
                if not dl:
                    return
                if flag == "pause":
                    dl["status"] = "paused"
                    dl["speed_bps"] = 0
                    self._save_state_unlocked()
                    return
                if flag == "cancel":
                    dl["status"] = "cancelled"
                    dl["speed_bps"] = 0
                    self._save_state_unlocked()
                    return

                total = dl.get("size_bytes") or 250_000_000
                dl["size_bytes"] = total
                speed = 9_400_000  # ~9.4 MB/s
                step = int(speed * 0.35)
                dl["downloaded_bytes"] = min(total, dl.get("downloaded_bytes", 0) + step)
                dl["progress"] = round((dl["downloaded_bytes"] / total) * 100, 1)
                dl["speed_bps"] = speed
                rem = max(0, total - dl["downloaded_bytes"])
                dl["eta_seconds"] = int(rem / speed) if speed > 0 else 0

                if dl["downloaded_bytes"] >= total:
                    dl["status"] = "completed"
                    dl["progress"] = 100.0
                    dl["speed_bps"] = 0
                    dl["eta_seconds"] = 0
                    dl["completed_at"] = time.time()
                    self._add_history(dl, "completed")
                    self._save_state_unlocked()
                    return

    def _probe_range_support(self, url: str, headers: Dict[str, str]) -> tuple[bool, int]:
        try:
            hreq = urllib.request.Request(url, method="HEAD", headers=headers)
            with _urlopen_media(hreq, timeout=4) as resp:
                accept_ranges = (resp.headers.get("Accept-Ranges") or "").lower()
                length = int(resp.headers.get("Content-Length", "0") or 0)
                if "bytes" in accept_ranges and length >= 1_048_576:
                    return True, length
        except Exception:
            pass
        # Some CDNs omit Accept-Ranges on HEAD; probe with Range: bytes=0-0
        try:
            r_headers = dict(headers)
            r_headers["Range"] = "bytes=0-0"
            rreq = urllib.request.Request(url, headers=r_headers)
            with _urlopen_media(rreq, timeout=4) as resp:
                if getattr(resp, "status", 200) == 206:
                    cr = resp.headers.get("Content-Range") or ""
                    m = re.search(r"/(\d+)$", cr)
                    if m:
                        total = int(m.group(1))
                        return total >= 1_048_576, total
        except Exception:
            pass
        return False, 0

    def _run_segmented_http_download(
        self,
        dl_id: str,
        url: str,
        filepath: str,
        total_size: int,
        base_headers: Dict[str, str],
        segments: int = 4,
    ) -> None:
        temp_dir = Path(self.state["settings"]["storage"]["tempFolder"])
        temp_dir.mkdir(parents=True, exist_ok=True)
        Path(os.path.dirname(filepath)).mkdir(parents=True, exist_ok=True)

        chunk_size = total_size // segments
        ranges = []
        for i in range(segments):
            start = i * chunk_size
            end = (total_size - 1) if i == segments - 1 else ((i + 1) * chunk_size - 1)
            ranges.append((i, start, end))

        seg_bytes = [0] * segments
        seg_errors: List[Exception] = []
        seg_lock = threading.Lock()

        with self.lock:
            dl = self._find_dl(dl_id)
            if dl:
                dl["size_bytes"] = total_size

        def download_segment(idx: int, start: int, end: int) -> None:
            part_path = temp_dir / f"{dl_id}.part{idx}"
            existing = part_path.stat().st_size if part_path.exists() else 0
            seg_len = end - start + 1
            if existing >= seg_len:
                with seg_lock:
                    seg_bytes[idx] = seg_len
                return

            with seg_lock:
                seg_bytes[idx] = existing

            seg_headers = dict(base_headers)
            seg_headers["Range"] = f"bytes={start + existing}-{end}"
            mode = "ab" if existing > 0 else "wb"

            try:
                req = urllib.request.Request(url, headers=seg_headers)
                with _urlopen_media(req, timeout=20) as resp:
                    with open(part_path, mode, buffering=1048576) as out:
                        while True:
                            flag = self._active_flags.get(dl_id, "run")
                            if flag in ("pause", "cancel"):
                                return
                            buf = resp.read(262144)
                            if not buf:
                                break
                            out.write(buf)
                            with seg_lock:
                                seg_bytes[idx] += len(buf)
            except Exception as exc:
                seg_errors.append(exc)

        threads = [threading.Thread(target=download_segment, args=r, daemon=True) for r in ranges]
        for t in threads:
            t.start()

        last_t = time.time()
        last_total = sum(seg_bytes)
        while any(t.is_alive() for t in threads):
            time.sleep(0.25)
            flag = self._active_flags.get(dl_id, "run")
            if flag == "pause":
                for t in threads:
                    t.join(timeout=1.5)
                raise _DownloadInterrupted("pause")
            if flag == "cancel":
                for t in threads:
                    t.join(timeout=1.5)
                raise _DownloadInterrupted("cancel")

            now = time.time()
            dt = now - last_t
            with seg_lock:
                cur_total = sum(seg_bytes)
            if dt >= 0.25:
                speed = max(0, int((cur_total - last_total) / dt))
                last_t = now
                last_total = cur_total
                with self.lock:
                    dl = self._find_dl(dl_id)
                    if dl:
                        dl["downloaded_bytes"] = min(total_size, cur_total)
                        dl["speed_bps"] = speed
                        dl["progress"] = round((min(total_size, cur_total) / total_size) * 100, 1)
                        dl["eta_seconds"] = int((total_size - cur_total) / speed) if speed > 0 else 0

        if seg_errors:
            raise seg_errors[0]

        # Merge segments into final file
        with open(filepath, "wb") as final_out:
            for i in range(segments):
                part_path = temp_dir / f"{dl_id}.part{i}"
                with open(part_path, "rb") as pf:
                    shutil.copyfileobj(pf, final_out, length=1048576)
                try:
                    part_path.unlink()
                except OSError:
                    pass

        dl_title = ""
        with self.lock:
            dl = self._find_dl(dl_id)
            if dl:
                dl["downloaded_bytes"] = total_size
                dl["size_bytes"] = total_size
                dl["progress"] = 100.0
                dl["speed_bps"] = 0
                dl["eta_seconds"] = 0
                dl["status"] = "completed"
                dl["completed_at"] = time.time()
                dl_title = dl.get("title", "Download")
                self._add_history(dl, "completed")
                self._save_state_unlocked()
        self.notify("Download Complete", dl_title)

    def _run_direct_http_download(
        self,
        dl_id: str,
        url: str,
        filepath: str,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        try:
            Path(os.path.dirname(filepath)).mkdir(parents=True, exist_ok=True)
            headers = {
                "User-Agent": BROWSER_UA,
                "Accept": "*/*",
            }
            if extra_headers:
                headers.update(extra_headers)

            # Use up to 16-connection segmented accelerator when server supports Range and file >= 1 MB
            if not os.path.exists(filepath):
                supports_range, total_len = self._probe_range_support(url, headers)
                if supports_range and total_len >= 1_048_576:
                    segs = 16 if total_len >= 8_388_608 else 8
                    self._run_segmented_http_download(dl_id, url, filepath, total_len, headers, segments=segs)
                    return

            existing_size = os.path.getsize(filepath) if os.path.exists(filepath) else 0
            if existing_size > 0:
                headers["Range"] = f"bytes={existing_size}-"

            req = urllib.request.Request(url, headers=headers)
            with _urlopen_media(req, timeout=20) as resp:
                status_code = getattr(resp, "status", 200)
                content_len = int(resp.headers.get("Content-Length", "0") or 0)
                if status_code == 206:
                    total_size = existing_size + content_len
                    mode = "ab"
                    downloaded = existing_size
                else:
                    total_size = content_len
                    mode = "wb"
                    downloaded = 0

                with self.lock:
                    dl = self._find_dl(dl_id)
                    if dl and total_size > 0:
                        dl["size_bytes"] = total_size

                last_t = time.time()
                last_bytes = downloaded
                with open(filepath, mode, buffering=1048576) as out:
                    while True:
                        flag = self._active_flags.get(dl_id, "run")
                        if flag == "pause":
                            raise _DownloadInterrupted("pause")
                        if flag == "cancel":
                            raise _DownloadInterrupted("cancel")

                        chunk = resp.read(262144)
                        if not chunk:
                            break
                        out.write(chunk)
                        downloaded += len(chunk)

                        now = time.time()
                        dt = now - last_t
                        if dt >= 0.25:
                            speed = int((downloaded - last_bytes) / dt)
                            last_t = now
                            last_bytes = downloaded
                            with self.lock:
                                dl = self._find_dl(dl_id)
                                if dl:
                                    dl["downloaded_bytes"] = downloaded
                                    dl["speed_bps"] = speed
                                    if total_size > 0:
                                        dl["progress"] = round((downloaded / total_size) * 100, 1)
                                        dl["eta_seconds"] = int((total_size - downloaded) / speed) if speed > 0 else 0

            dl_title = ""
            with self.lock:
                dl = self._find_dl(dl_id)
                if dl:
                    dl["downloaded_bytes"] = downloaded
                    dl["size_bytes"] = total_size or downloaded
                    dl["progress"] = 100.0
                    dl["speed_bps"] = 0
                    dl["eta_seconds"] = 0
                    dl["status"] = "completed"
                    dl["completed_at"] = time.time()
                    dl_title = dl.get("title", "Download")
                    self._add_history(dl, "completed")
                    self._save_state_unlocked()
            self.notify("Download Complete", dl_title)

        except _DownloadInterrupted as inter:
            with self.lock:
                dl = self._find_dl(dl_id)
                if dl:
                    dl["status"] = "paused" if inter.reason == "pause" else "cancelled"
                    dl["speed_bps"] = 0
                    self._save_state_unlocked()
        except Exception as e:
            dl_title = ""
            with self.lock:
                dl = self._find_dl(dl_id)
                if dl:
                    dl["status"] = "failed"
                    dl["speed_bps"] = 0
                    dl["error"] = str(e)[:180]
                    dl_title = dl.get("title", "Download")
                    self._add_history(dl, "failed")
                    self._save_state_unlocked()
            self.notify("Download Failed", f"{dl_title}: {str(e)[:100]}", is_error=True)


    def _run_ytdlp_download(self, dl_id: str, url: str, filepath: str, fmt: str, mode: str, quality: str) -> None:
        fmt = (fmt or "mp4").lower()
        out_dir = os.path.dirname(filepath)
        base_stem = os.path.splitext(os.path.basename(filepath))[0]
        outtmpl = os.path.join(out_dir, f"{base_stem}.%(ext)s")

        def progress_hook(d: Dict[str, Any]) -> None:
            flag = self._active_flags.get(dl_id, "run")
            if flag == "pause":
                raise _DownloadInterrupted("pause")
            if flag == "cancel":
                raise _DownloadInterrupted("cancel")

            status = d.get("status")
            if status == "downloading":
                downloaded = d.get("downloaded_bytes") or 0
                total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
                speed = d.get("speed") or 0
                eta = d.get("eta") or 0
                with self.lock:
                    dl = self._find_dl(dl_id)
                    if dl:
                        dl["downloaded_bytes"] = int(downloaded)
                        if total:
                            dl["size_bytes"] = int(total)
                            dl["progress"] = round((downloaded / total) * 100, 1)
                        dl["speed_bps"] = int(speed) if speed else 0
                        dl["eta_seconds"] = int(eta) if eta else 0
            elif status == "finished":
                final_path = d.get("filename")
                with self.lock:
                    dl = self._find_dl(dl_id)
                    if dl and final_path and os.path.isfile(final_path):
                        # Avoid locking onto intermediate format-id stream names like Title.f140.m4a
                        if not re.search(r"\.f\d{2,4}\.[^.]+$", final_path, re.I):
                            dl["filepath"] = final_path
                            dl["filename"] = os.path.basename(final_path)

        def postprocessor_hook(d: Dict[str, Any]) -> None:
            if d.get("status") == "finished":
                info = d.get("info_dict") or {}
                final_path = info.get("filepath") or info.get("_filename") or d.get("filepath")
                if final_path and os.path.isfile(final_path):
                    with self.lock:
                        dl = self._find_dl(dl_id)
                        if dl:
                            dl["filepath"] = final_path
                            dl["filename"] = os.path.basename(final_path)

        height_map = {"4K": 2160, "1080p": 1080, "720p": 720, "480p": 480, "360p": 360}
        max_h = height_map.get(quality, 1080)
        ffmpeg_path = self._get_ffmpeg_path()
        has_ffmpeg = ffmpeg_path is not None

        if mode == "audio" or fmt in ("mp3", "wav"):
            format_spec = "bestaudio/ba/best" if has_ffmpeg else "bestaudio[ext=m4a]/bestaudio/ba/b[acodec!=none]/best"
        elif mode == "video":
            format_spec = f"bv*[height<=?{max_h}]/bv*"
        elif has_ffmpeg:
            if fmt in ("mp4", "mov"):
                # Prefer H.264 + AAC/M4A so Windows Media Player / Photos always play sound in MP4/MOV
                format_spec = (
                    f"bv*[height<=?{max_h}][vcodec^=avc1]+ba[ext=m4a]/"
                    f"bv*[height<=?{max_h}]+ba[ext=m4a]/"
                    f"bv*[height<=?{max_h}]+ba/b[height<=?{max_h}]/bv*+ba/b"
                )
            else:
                format_spec = f"bv*[height<=?{max_h}]+ba/b[height<=?{max_h}]/bv*+ba/b"
        else:
            # Never request +ba merging or video-only (bv*) when ffmpeg is not installed
            format_spec = (
                f"b[height<=?{max_h}][ext=mp4][acodec!=none]/"
                f"b[height<=?{max_h}][acodec!=none]/"
                f"b[acodec!=none]/b[ext=mp4]/b/best"
            )

        ydl_opts: Dict[str, Any] = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "outtmpl": outtmpl,
            "format": format_spec,
            "progress_hooks": [progress_hook],
            "postprocessor_hooks": [postprocessor_hook],
            "continuedl": True,
            "concurrent_fragment_downloads": 16,
            "http_chunk_size": 10 * 1024 * 1024,
            "buffersize": 4 * 1024 * 1024,
            "throttledratelimit": 100 * 1024,
            "hls_prefer_native": True,
            "retries": 8,
            "fragment_retries": 8,
            "socket_timeout": 10,
        }
        aria2_bin = shutil.which("aria2c")
        if aria2_bin:
            ydl_opts["external_downloader"] = {"http": aria2_bin, "https": aria2_bin}
            ydl_opts["external_downloader_args"] = {"aria2c": ["-x", "16", "-s", "16", "-k", "1M", "--file-allocation=none"]}
        if not has_ffmpeg and mode not in ("video", "audio") and fmt not in ("mp3", "wav"):
            ydl_opts["extractor_args"] = {"youtube": {"player_client": ["android", "web"]}}
        if has_ffmpeg:
            ydl_opts["ffmpeg_location"] = str(Path(ffmpeg_path).parent)
            postprocessors = []
            if mode == "audio" or fmt in ("mp3", "wav"):
                postprocessors.append({
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": fmt if fmt in ("mp3", "wav") else "mp3",
                    "preferredquality": "320" if fmt == "mp3" else "0",
                })
            elif fmt in ("mp4", "mkv", "webm", "mov"):
                ydl_opts["merge_output_format"] = fmt
            if self.state["settings"]["formats"].get("embedMetadata", True):
                postprocessors.append({"key": "FFmpegMetadata"})
            if postprocessors:
                ydl_opts["postprocessors"] = postprocessors
        with self.lock:
            dl_ref = self._find_dl(dl_id)
            clip_start = (dl_ref.get("clip_start") if dl_ref else "") or ""
            clip_end = (dl_ref.get("clip_end") if dl_ref else "") or ""

        if clip_start or clip_end:
            start_sec = parse_timestamp_seconds(clip_start)
            end_sec = parse_timestamp_seconds(clip_end)
            if start_sec is not None or end_sec is not None:
                from yt_dlp.utils import download_range_func
                s_val = start_sec if start_sec is not None else 0.0
                e_val = end_sec if end_sec is not None else float("inf")
                if e_val > s_val:
                    ydl_opts["download_ranges"] = download_range_func(None, [(s_val, e_val)])
                    ydl_opts["force_keyframes_at_cuts"] = True

        proxy = self.state["settings"]["downloads"].get("proxyUrl", "").strip()
        if proxy:
            ydl_opts["proxy"] = proxy

        def _exec_ytdlp(opts: Dict[str, Any]) -> None:
            try:
                with yt_dlp.YoutubeDL(opts) as ydl:
                    ydl.download([url])
            except Exception as fmt_err:
                if _is_ssl_cert_error(fmt_err) and not opts.get("nocheckcertificate"):
                    ssl_opts = dict(opts)
                    ssl_opts["nocheckcertificate"] = True
                    _exec_ytdlp(ssl_opts)
                    return
                err_low = str(fmt_err).lower()
                if "requested format is not available" in err_low or "merging of multiple formats" in err_low:
                    fallback_opts = dict(opts)
                    is_audio_only = (mode == "audio" or fmt in ("mp3", "wav"))
                    if is_audio_only:
                        fallback_opts["format"] = "bestaudio/ba/b[acodec!=none]/best"
                        fallback_opts.pop("extractor_args", None)
                    elif mode == "video":
                        fallback_opts["format"] = "bv*/b/best"
                    elif has_ffmpeg:
                        fallback_opts["format"] = "b[acodec!=none]/bv*+ba/b/best"
                    else:
                        fallback_opts["format"] = "b[acodec!=none]/b/best"
                    fallback_opts.pop("merge_output_format", None)
                    try:
                        with yt_dlp.YoutubeDL(fallback_opts) as ydl:
                            ydl.download([url])
                    except Exception as fb_err:
                        if _is_ssl_cert_error(fb_err) and not fallback_opts.get("nocheckcertificate"):
                            fallback_opts["nocheckcertificate"] = True
                            with yt_dlp.YoutubeDL(fallback_opts) as ydl:
                                ydl.download([url])
                            return
                        if not has_ffmpeg and not is_audio_only and mode != "video" and "requested format is not available" in str(fb_err).lower():
                            raise RuntimeError("FFmpeg is required to merge video + audio here. Install FFmpeg in Settings → Downloads.")
                        raise
                else:
                    raise

        try:
            _exec_ytdlp(ydl_opts)
            dl_title = ""
            with self.lock:
                dl = self._find_dl(dl_id)
                if dl:
                    dl["progress"] = 100.0
                    dl["speed_bps"] = 0
                    dl["eta_seconds"] = 0
                    dl["status"] = "completed"
                    dl["completed_at"] = time.time()
                    resolved = self._resolve_existing_filepath(dl)
                    if resolved:
                        dl["filepath"] = resolved
                        dl["filename"] = os.path.basename(resolved)
                        actual_size = os.path.getsize(resolved)
                        dl["size_bytes"] = actual_size
                        dl["downloaded_bytes"] = actual_size
                    dl_title = dl.get("title", "Download")
                    self._add_history(dl, "completed")
                    self._save_state_unlocked()
            self.notify("Download Complete", dl_title)
        except _DownloadInterrupted as inter:
            with self.lock:
                dl = self._find_dl(dl_id)
                if dl:
                    dl["status"] = "paused" if inter.reason == "pause" else "cancelled"
                    dl["speed_bps"] = 0
                    self._save_state_unlocked()
        except Exception as e:
            dl_title = ""
            with self.lock:
                dl = self._find_dl(dl_id)
                if dl:
                    dl["status"] = "failed"
                    dl["speed_bps"] = 0
                    dl["error"] = str(e)[:180]
                    dl_title = dl.get("title", "Download")
                    self._add_history(dl, "failed")
                    self._save_state_unlocked()
            self.notify("Download Failed", f"{dl_title}: {str(e)[:100]}", is_error=True)


class EchoApi:
    """Clean JS-exposed facade with no internal threads, locks, or WinForms window attributes."""

    def __init__(self, engine: EchoEngine):
        self._e = engine

    def get_snapshot(self) -> Dict[str, Any]:
        return self._e.get_snapshot()

    def analyze_url(self, url: str) -> Dict[str, Any]:
        return self._e.analyze_url(url)

    def add_download(self, payload: Dict[str, Any], start_now: bool = True) -> Dict[str, Any]:
        return self._e.add_download(payload, start_now)

    def start_download(self, dl_id: str) -> Dict[str, Any]:
        return self._e.start_download(dl_id)

    def pause_download(self, dl_id: str) -> Dict[str, Any]:
        return self._e.pause_download(dl_id)

    def resume_download(self, dl_id: str) -> Dict[str, Any]:
        return self._e.resume_download(dl_id)

    def resume_all(self) -> Dict[str, Any]:
        return self._e.resume_all()

    def cancel_download(self, dl_id: str) -> Dict[str, Any]:
        return self._e.cancel_download(dl_id)

    def retry_download(self, dl_id: str) -> Dict[str, Any]:
        return self._e.retry_download(dl_id)

    def delete_download(self, dl_id: str, delete_file: bool = False) -> Dict[str, Any]:
        return self._e.delete_download(dl_id, delete_file)

    def rename_download(self, dl_id: str, new_title: str) -> Dict[str, Any]:
        return self._e.rename_download(dl_id, new_title)

    def change_location(self, dl_id: str, new_folder: str) -> Dict[str, Any]:
        return self._e.change_location(dl_id, new_folder)

    def update_download_url(self, dl_id: str, new_url: str) -> Dict[str, Any]:
        return self._e.update_download_url(dl_id, new_url)

    def batch_add_urls(self, urls: List[str]) -> Dict[str, Any]:
        return self._e.batch_add_urls(urls)

    def stop_all(self) -> Dict[str, Any]:
        return self._e.stop_all()

    def clear_all(self) -> Dict[str, Any]:
        return self._e.clear_all()

    def clear_completed(self) -> Dict[str, Any]:
        return self._e.clear_completed()

    def clear_errors(self) -> Dict[str, Any]:
        return self._e.clear_errors()

    def clear_history(self) -> Dict[str, Any]:
        return self._e.clear_history()

    def reorder_queue(self, ordered_ids: List[str]) -> Dict[str, Any]:
        return self._e.reorder_queue(ordered_ids)

    def update_settings(self, new_settings: Dict[str, Any]) -> Dict[str, Any]:
        return self._e.update_settings(new_settings)

    def open_file(self, dl_id: str) -> Dict[str, Any]:
        return self._e.open_file(dl_id)

    def open_folder(self, dl_id: str) -> Dict[str, Any]:
        return self._e.open_folder(dl_id)

    def pick_folder(self) -> Dict[str, Any]:
        return self._e.pick_folder()

    def get_storage_info(self) -> Dict[str, Any]:
        return self._e.get_storage_info()

    def _get_ffmpeg_path(self) -> Optional[str]:
        local_exe = self.data_dir / "bin" / "ffmpeg.exe"
        if local_exe.exists():
            return str(local_exe)
        return shutil.which("ffmpeg")

    def get_ytdlp_update_status(self) -> Dict[str, Any]:
        return dict(self._ytdlp_update)

    def update_ytdlp_engine(self) -> Dict[str, Any]:
        if getattr(sys, "frozen", False):
            ver = self._ytdlp_update.get("version") or yt_dlp.version.__version__
            msg = f"Bundled engine (v{ver}) — updates ship with new app releases."
            self._ytdlp_update = {
                "updating": False,
                "version": ver,
                "message": msg,
                "error": "",
            }
            return {"ok": True, "updating": False, "message": msg}
        if self._ytdlp_update["updating"]:
            return {"ok": True, "updating": True}
        self._ytdlp_update["updating"] = True
        self._ytdlp_update["error"] = ""
        self._ytdlp_update["message"] = "Checking for updates..."

        def _worker() -> None:
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--upgrade", "--quiet", "yt-dlp"],
                    capture_output=True,
                    text=True,
                    creationflags=creation_flags,
                    timeout=120,
                )
                if proc.returncode != 0:
                    err = (proc.stderr or proc.stdout or "Update failed").strip()[:160]
                    self._ytdlp_update = {
                        "updating": False,
                        "version": self._ytdlp_update["version"],
                        "message": "",
                        "error": err,
                    }
                    return

                ver_proc = subprocess.run(
                    [sys.executable, "-c", "import yt_dlp; print(yt_dlp.version.__version__)"],
                    capture_output=True,
                    text=True,
                    creationflags=creation_flags,
                    timeout=15,
                )
                new_ver = (ver_proc.stdout or "").strip() or yt_dlp.version.__version__
                old_ver = self._ytdlp_update["version"]
                msg = f"Updated to {new_ver}" if new_ver != old_ver else f"Up to date ({new_ver})"
                self._ytdlp_update = {
                    "updating": False,
                    "version": new_ver,
                    "message": msg,
                    "error": "",
                }
                self.notify("Download Engine", msg)
            except Exception as e:
                self._ytdlp_update = {
                    "updating": False,
                    "version": self._ytdlp_update["version"],
                    "message": "",
                    "error": str(e)[:150],
                }

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "updating": True}

    def get_ffmpeg_status(self) -> Dict[str, Any]:
        path = self._get_ffmpeg_path()
        return {
            "installed": path is not None,
            "path": path or "",
            "installing": self._ffmpeg_install["installing"],
            "progress": self._ffmpeg_install["progress"],
            "error": self._ffmpeg_install["error"],
        }

    def install_ffmpeg(self) -> Dict[str, Any]:
        if self._ffmpeg_install["installing"]:
            return {"ok": True, "installing": True}
        if self._get_ffmpeg_path():
            return {"ok": True, "installed": True}

        self._ffmpeg_install = {"installing": True, "progress": 0.0, "error": ""}

        def _worker() -> None:
            bin_dir = self.data_dir / "bin"
            bin_dir.mkdir(parents=True, exist_ok=True)
            zip_path = self.data_dir / "temp" / "ffmpeg-essentials.zip"
            zip_path.parent.mkdir(parents=True, exist_ok=True)
            url = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    total = int(resp.headers.get("Content-Length", "0") or 0)
                    done = 0
                    with open(zip_path, "wb") as out:
                        while True:
                            chunk = resp.read(131072)
                            if not chunk:
                                break
                            out.write(chunk)
                            done += len(chunk)
                            if total > 0:
                                self._ffmpeg_install["progress"] = round((done / total) * 90.0, 1)

                self._ffmpeg_install["progress"] = 92.0
                with zipfile.ZipFile(zip_path, "r") as zf:
                    for member in zf.namelist():
                        base = os.path.basename(member).lower()
                        if base in ("ffmpeg.exe", "ffprobe.exe"):
                            target = bin_dir / base
                            tmp_target = bin_dir / f"{base}.tmp"
                            with zf.open(member) as src, open(tmp_target, "wb") as dst:
                                shutil.copyfileobj(src, dst)
                            os.replace(tmp_target, target)
                self._ffmpeg_install = {"installing": False, "progress": 100.0, "error": ""}
                self.notify("FFmpeg Ready", "4K merging and MP3/WAV conversion enabled.")
            except Exception as e:
                self._ffmpeg_install = {"installing": False, "progress": 0.0, "error": str(e)[:150]}
            finally:
                try:
                    if zip_path.exists():
                        zip_path.unlink()
                except OSError:
                    pass

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "installing": True}

    def extract_webpage_images(self, page_url: str) -> Dict[str, Any]:
        import html as html_lib

        page_url = (page_url or "").strip()
        if not page_url:
            return {"ok": False, "error": "Please enter a webpage URL."}
        if not re.match(r"^https?://", page_url, re.I):
            page_url = "https://" + page_url

        final_url = page_url
        raw_html = ""
        try:
            req = urllib.request.Request(
                page_url,
                headers={
                    "User-Agent": BROWSER_UA,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Upgrade-Insecure-Requests": "1",
                },
            )
            with _urlopen_media(req, timeout=8) as resp:
                final_url = resp.geturl()
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if "image/" in ctype:
                    name = os.path.basename(urllib.parse.urlparse(final_url).path) or "image"
                    return {"ok": True, "page_title": name, "images": [{"url": final_url, "title": name, "ext": "PNG"}]}
                raw_html = resp.read(2_500_000).decode("utf-8", errors="ignore")
        except Exception as e:
            # Fallback to Windows curl.exe (uses Schannel TLS when CDNs reject Python urllib TLS)
            try:
                creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                proc = subprocess.run(
                    [
                        "curl.exe", "-sSL", "--compressed", "--max-time", "10",
                        "-A", BROWSER_UA,
                        "-H", "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                        "-H", "Accept-Language: en-US,en;q=0.9",
                        page_url,
                    ],
                    capture_output=True,
                    creationflags=creation_flags,
                    timeout=12,
                )
                if proc.returncode == 0 and proc.stdout:
                    raw_html = proc.stdout[:2_500_000].decode("utf-8", errors="ignore")
                else:
                    return {"ok": False, "error": f"Could not load page: {str(e)[:120]}"}
            except Exception:
                return {"ok": False, "error": f"Could not load page: {str(e)[:120]}"}

        m_title = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.I | re.S)
        page_title = html_lib.unescape(m_title.group(1)).strip() if m_title else urllib.parse.urlparse(final_url).netloc

        candidates: List[str] = []
        # og:image / twitter:image
        for prop in ("og:image", "og:image:secure_url", "twitter:image"):
            val = self._extract_meta(raw_html, prop)
            if val:
                candidates.append(val)

        # <img src=... / data-src=... / data-lazy-src=... / srcset=...> and <source srcset=...>
        for attr in re.findall(r'<(?:img|source)[^>]+(?:src|data-src|data-original|data-lazy-src)=["\']([^"\']+)["\']', raw_html, re.I):
            candidates.append(attr)
        for srcset in re.findall(r'<(?:img|source)[^>]+(?:srcset|data-srcset)=["\']([^"\']+)["\']', raw_html, re.I):
            first = srcset.split(",")[0].strip().split(" ")[0]
            if first:
                candidates.append(first)
        for lnk in re.findall(r'<link[^>]+rel=["\']image_src["\'][^>]+href=["\']([^"\']+)["\']', raw_html, re.I):
            candidates.append(lnk)
        for bg in re.findall(r'background-image\s*:\s*url\(\s*["\']?([^"\')\s]+)["\']?\s*\)', raw_html, re.I):
            candidates.append(bg)
        # Direct image URLs in HTML/JSON
        for raw_u in re.findall(r'https?://[^\s"\'<>\\]+\.(?:png|jpe?g|webp|gif|svg|avif)(?:\?[^\s"\'<>\\]*)?', raw_html, re.I):
            candidates.append(raw_u)

        seen = set()
        images = []
        for c in candidates:
            c = html_lib.unescape(c).strip()
            if not c or c.startswith("data:") or "1x1" in c.lower() or "pixel" in c.lower():
                continue
            abs_url = urllib.parse.urljoin(final_url, c)
            if not re.match(r"^https?://", abs_url, re.I):
                continue
            if abs_url in seen:
                continue
            seen.add(abs_url)
            path_part = urllib.parse.urlparse(abs_url).path
            base_name = urllib.parse.unquote(os.path.basename(path_part)) or f"image_{len(images)+1}"
            ext = os.path.splitext(base_name)[1].lstrip(".").upper()
            if ext == "JPEG":
                ext = "JPG"
            if ext not in ("PNG", "JPG", "WEBP", "GIF", "SVG", "AVIF"):
                ext = "PNG"
            images.append({
                "url": abs_url,
                "title": os.path.splitext(base_name)[0] or base_name,
                "ext": ext,
            })
            if len(images) >= 80:
                break

        raw_low = raw_html.lower()
        has_gate = any(
            marker in raw_low
            for marker in ("cf-browser-verification", "challenge-platform", "cf-turnstile", "g-recaptcha", "h-captcha")
        )
        if not images and has_gate:
            return {
                "ok": False,
                "error": "This website requires human verification (anti-bot / CAPTCHA gate) and cannot be scanned automatically. Open the page in your browser and right-click an image → Send to Echo.",
            }

        return {"ok": True, "page_title": page_title, "images": images}

    def read_image_data_url(self, dl_id: str) -> Dict[str, Any]:
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False}
            path = dl.get("filepath", "")
            url = dl.get("url", "")
        if path and os.path.exists(path):
            try:
                ext = os.path.splitext(path)[1].lstrip(".").lower() or "png"
                mime = "image/jpeg" if ext in ("jpg", "jpeg") else ("image/svg+xml" if ext == "svg" else f"image/{ext}")
                with open(path, "rb") as f:
                    b64 = base64.b64encode(f.read()).decode("ascii")
                return {"ok": True, "src": f"data:{mime};base64,{b64}"}
            except Exception:
                pass
        return {"ok": bool(url), "src": url}

    def convert_image(self, dl_id: str, target_format: str) -> Dict[str, Any]:
        fmt = (target_format or "PNG").strip().upper()
        pil_fmt_map = {
            "PNG": ("PNG", "png"),
            "JPG": ("JPEG", "jpg"),
            "JPEG": ("JPEG", "jpg"),
            "WEBP": ("WEBP", "webp"),
            "GIF": ("GIF", "gif"),
            "BMP": ("BMP", "bmp"),
            "ICO": ("ICO", "ico"),
            "PDF": ("PDF", "pdf"),
        }
        if fmt not in pil_fmt_map:
            return {"ok": False, "error": f"Unsupported target format: {fmt}"}
        pil_fmt, ext = pil_fmt_map[fmt]

        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False, "error": "Download not found."}
            src_path = dl.get("filepath", "")
            title = dl.get("title") or "Converted Image"
            out_dir = dl.get("output_folder") or self.state["settings"]["downloads"]["outputFolder"]
            platform = dl.get("platform") or "Direct HTTP"
            url = dl.get("url") or ""

        if not src_path or not os.path.exists(src_path):
            return {"ok": False, "error": "Source image file not found on disk."}

        try:
            from PIL import Image, ImageOps

            Path(out_dir).mkdir(parents=True, exist_ok=True)
            stem = sanitize_filename(os.path.splitext(os.path.basename(src_path))[0] or title)
            out_name = f"{stem}.{ext}"
            out_path = os.path.join(out_dir, out_name)
            idx = 1
            while os.path.exists(out_path):
                out_name = f"{stem} ({idx}).{ext}"
                out_path = os.path.join(out_dir, out_name)
                idx += 1

            with Image.open(src_path) as im:
                im = ImageOps.exif_transpose(im)
                if pil_fmt in ("JPEG", "PDF", "BMP"):
                    if im.mode in ("RGBA", "LA", "P"):
                        bg = Image.new("RGB", im.size, (255, 255, 255))
                        rgba = im.convert("RGBA")
                        bg.paste(rgba, mask=rgba.split()[3])
                        im = bg
                    elif im.mode != "RGB":
                        im = im.convert("RGB")
                elif pil_fmt == "ICO":
                    im = im.convert("RGBA")
                    im.save(out_path, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
                if pil_fmt != "ICO":
                    save_kwargs = {"quality": 95} if pil_fmt in ("JPEG", "WEBP") else {}
                    im.save(out_path, format=pil_fmt, **save_kwargs)

            out_size = os.path.getsize(out_path)
            new_id = f"dl-{uuid.uuid4().hex[:8]}"
            with self.lock:
                new_item = {
                    "id": new_id,
                    "url": url,
                    "title": f"{title} ({fmt})",
                    "filename": out_name,
                    "platform": platform,
                    "format": fmt,
                    "quality": "Original",
                    "mode": "video+audio",
                    "thumbnail": "",
                    "creator": "",
                    "duration": "—",
                    "size_bytes": out_size,
                    "downloaded_bytes": out_size,
                    "progress": 100.0,
                    "speed_bps": 0,
                    "eta_seconds": 0,
                    "status": "completed",
                    "error": "",
                    "output_folder": out_dir,
                    "filepath": out_path,
                    "queue_order": 1,
                    "created_at": time.time(),
                    "completed_at": time.time(),
                    "is_demo": False,
                    "manual_hold": False,
                }
                self.state["downloads"].insert(0, new_item)
                self._add_history(new_item, "completed")
                self._save_state_unlocked()
            return {"ok": True, "id": new_id, "filename": out_name, "filepath": out_path}
        except Exception as e:
            return {"ok": False, "error": f"Conversion failed: {e}"}

    def strip_image_exif(self, dl_id: str) -> Dict[str, Any]:
        with self.lock:
            dl = self._find_dl(dl_id)
            if not dl:
                return {"ok": False, "error": "Download not found."}
            src_path = dl.get("filepath", "")
        if not src_path or not os.path.exists(src_path):
            return {"ok": False, "error": "Image file not found on disk."}

        try:
            from PIL import Image, ImageOps

            ext = os.path.splitext(src_path)[1].lstrip(".").upper()
            pil_fmt = "JPEG" if ext in ("JPG", "JPEG") else ("WEBP" if ext == "WEBP" else ("PNG" if ext == "PNG" else ext))
            tmp_path = f"{src_path}.clean.tmp"

            with Image.open(src_path) as im:
                im = ImageOps.exif_transpose(im)
                # Copy pure pixel data without info/exif/icc/xmp metadata
                clean = Image.new(im.mode, im.size)
                clean.putdata(list(im.getdata()))
                save_kwargs = {"quality": 95} if pil_fmt in ("JPEG", "WEBP") else {}
                clean.save(tmp_path, format=pil_fmt, **save_kwargs)

            os.replace(tmp_path, src_path)
            new_size = os.path.getsize(src_path)
            with self.lock:
                dl = self._find_dl(dl_id)
                if dl:
                    dl["size_bytes"] = new_size
                    dl["downloaded_bytes"] = new_size
                    self._save_state_unlocked()
            return {"ok": True, "size_bytes": new_size}
        except Exception as e:
            return {"ok": False, "error": f"EXIF strip failed: {e}"}

    def compute_checksum(self, dl_id: str) -> Dict[str, Any]:
        return self._e.compute_checksum(dl_id)

    def start_qr_share(self, dl_id: str) -> Dict[str, Any]:
        return self._e.start_qr_share(dl_id)

    def stop_qr_share(self) -> Dict[str, Any]:
        return self._e.stop_qr_share()

    def _get_ffmpeg_path(self) -> Optional[str]:
        local_exe = self.data_dir / "bin" / "ffmpeg.exe"
        if local_exe.exists():
            return str(local_exe)
        return shutil.which("ffmpeg")

    def get_ytdlp_update_status(self) -> Dict[str, Any]:
        return dict(self._ytdlp_update)

    def update_ytdlp_engine(self) -> Dict[str, Any]:
        if getattr(sys, "frozen", False):
            ver = self._ytdlp_update.get("version") or yt_dlp.version.__version__
            msg = f"Bundled engine (v{ver}) — updates ship with new app releases."
            self._ytdlp_update = {
                "updating": False,
                "version": ver,
                "message": msg,
                "error": "",
            }
            return {"ok": True, "updating": False, "message": msg}
        if self._ytdlp_update["updating"]:
            return {"ok": True, "updating": True}
        self._ytdlp_update["updating"] = True
        self._ytdlp_update["error"] = ""
        self._ytdlp_update["message"] = "Checking for updates..."

        def _worker() -> None:
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--upgrade", "--quiet", "yt-dlp"],
                    capture_output=True,
                    text=True,
                    creationflags=creation_flags,
                    timeout=120,
                )
                if proc.returncode != 0:
                    err = (proc.stderr or proc.stdout or "Update failed").strip()[:160]
                    self._ytdlp_update = {
                        "updating": False,
                        "version": self._ytdlp_update["version"],
                        "message": "",
                        "error": err,
                    }
                    return

                ver_proc = subprocess.run(
                    [sys.executable, "-c", "import yt_dlp; print(yt_dlp.version.__version__)"],
                    capture_output=True,
                    text=True,
                    creationflags=creation_flags,
                    timeout=15,
                )
                new_ver = (ver_proc.stdout or "").strip() or yt_dlp.version.__version__
                old_ver = self._ytdlp_update["version"]
                msg = f"Updated to {new_ver}" if new_ver != old_ver else f"Up to date ({new_ver})"
                self._ytdlp_update = {
                    "updating": False,
                    "version": new_ver,
                    "message": msg,
                    "error": "",
                }
                self.notify("Download Engine", msg)
            except Exception as e:
                self._ytdlp_update = {
                    "updating": False,
                    "version": self._ytdlp_update["version"],
                    "message": "",
                    "error": str(e)[:150],
                }

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "updating": True}

    def get_ffmpeg_status(self) -> Dict[str, Any]:
        path = self._get_ffmpeg_path()
        return {
            "installed": path is not None,
            "path": path or "",
            "installing": self._ffmpeg_install["installing"],
            "progress": self._ffmpeg_install["progress"],
            "error": self._ffmpeg_install["error"],
        }

    def install_ffmpeg(self) -> Dict[str, Any]:
        if self._ffmpeg_install["installing"]:
            return {"ok": True, "installing": True}
        if self._get_ffmpeg_path():
            return {"ok": True, "installed": True}

        self._ffmpeg_install = {"installing": True, "progress": 0.0, "error": ""}

        def _worker() -> None:
            bin_dir = self.data_dir / "bin"
            bin_dir.mkdir(parents=True, exist_ok=True)
            zip_path = self.data_dir / "temp" / "ffmpeg-essentials.zip"
            zip_path.parent.mkdir(parents=True, exist_ok=True)
            url = "https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip"
            try:
                req = urllib.request.Request(url, headers={"User-Agent": BROWSER_UA})
                with urllib.request.urlopen(req, timeout=30) as resp:
                    total = int(resp.headers.get("Content-Length", "0") or 0)
                    done = 0
                    with open(zip_path, "wb") as out:
                        while True:
                            chunk = resp.read(131072)
                            if not chunk:
                                break
                            out.write(chunk)
                            done += len(chunk)
                            if total > 0:
                                self._ffmpeg_install["progress"] = round((done / total) * 90.0, 1)

                self._ffmpeg_install["progress"] = 92.0
                with zipfile.ZipFile(zip_path, "r") as zf:
                    for member in zf.namelist():
                        base = os.path.basename(member).lower()
                        if base in ("ffmpeg.exe", "ffprobe.exe"):
                            target = bin_dir / base
                            tmp_target = bin_dir / f"{base}.tmp"
                            with zf.open(member) as src, open(tmp_target, "wb") as dst:
                                shutil.copyfileobj(src, dst)
                            os.replace(tmp_target, target)
                self._ffmpeg_install = {"installing": False, "progress": 100.0, "error": ""}
                self.notify("FFmpeg Ready", "4K merging and MP3/WAV conversion enabled.")
            except Exception as e:
                self._ffmpeg_install = {"installing": False, "progress": 0.0, "error": str(e)[:150]}
            finally:
                try:
                    if zip_path.exists():
                        zip_path.unlink()
                except OSError:
                    pass

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "installing": True}

    def extract_webpage_images(self, page_url: str) -> Dict[str, Any]:
        import html as html_lib

        page_url = (page_url or "").strip()
        if not page_url:
            return {"ok": False, "error": "Please enter a webpage URL."}
        if not re.match(r"^https?://", page_url, re.I):
            page_url = "https://" + page_url

        final_url = page_url
        raw_html = ""
        try:
            req = urllib.request.Request(
                page_url,
                headers={
                    "User-Agent": BROWSER_UA,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Upgrade-Insecure-Requests": "1",
                },
            )
            with _urlopen_media(req, timeout=8) as resp:
                final_url = resp.geturl()
                ctype = (resp.headers.get("Content-Type") or "").lower()
                if "image/" in ctype:
                    name = os.path.basename(urllib.parse.urlparse(final_url).path) or "image"
                    return {"ok": True, "page_title": name, "images": [{"url": final_url, "title": name, "ext": "PNG"}]}
                raw_html = resp.read(2_500_000).decode("utf-8", errors="ignore")
        except Exception as e:
            # Fallback to Windows curl.exe (uses Schannel TLS when CDNs reject Python urllib TLS)
            try:
                creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                proc = subprocess.run(
                    [
                        "curl.exe", "-sSL", "--compressed", "--max-time", "10",
                        "-A", BROWSER_UA,
                        "-H", "Accept: text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                        "-H", "Accept-Language: en-US,en;q=0.9",
                        page_url,
                    ],
                    capture_output=True,
                    creationflags=creation_flags,
                    timeout=12,
                )
                if proc.returncode == 0 and proc.stdout:
                    raw_html = proc.stdout[:2_500_000].decode("utf-8", errors="ignore")
                else:
                    return {"ok": False, "error": f"Could not load page: {str(e)[:120]}"}
            except Exception:
                return {"ok": False, "error": f"Could not load page: {str(e)[:120]}"}

        m_title = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.I | re.S)
        page_title = html_lib.unescape(m_title.group(1)).strip() if m_title else urllib.parse.urlparse(final_url).netloc

        candidates: List[str] = []
        # og:image / twitter:image
        for prop in ("og:image", "og:image:secure_url", "twitter:image"):
            val = self._extract_meta(raw_html, prop)
            if val:
                candidates.append(val)

        # <img src=... / data-src=... / data-lazy-src=... / srcset=...> and <source srcset=...>
        for attr in re.findall(r'<(?:img|source)[^>]+(?:src|data-src|data-original|data-lazy-src)=["\']([^"\']+)["\']', raw_html, re.I):
            candidates.append(attr)
        for srcset in re.findall(r'<(?:img|source)[^>]+(?:srcset|data-srcset)=["\']([^"\']+)["\']', raw_html, re.I):
            first = srcset.split(",")[0].strip().split(" ")[0]
            if first:
                candidates.append(first)
        for lnk in re.findall(r'<link[^>]+rel=["\']image_src["\'][^>]+href=["\']([^"\']+)["\']', raw_html, re.I):
            candidates.append(lnk)
        for bg in re.findall(r'background-image\s*:\s*url\(\s*["\']?([^"\')\s]+)["\']?\s*\)', raw_html, re.I):
            candidates.append(bg)
        # Direct image URLs in HTML/JSON
        for raw_u in re.findall(r'https?://[^\s"\'<>\\]+\.(?:png|jpe?g|webp|gif|svg|avif)(?:\?[^\s"\'<>\\]*)?', raw_html, re.I):
            candidates.append(raw_u)

        seen = set()
        images = []
        for c in candidates:
            c = html_lib.unescape(c).strip()
            if not c or c.startswith("data:") or "1x1" in c.lower() or "pixel" in c.lower():
                continue
            abs_url = urllib.parse.urljoin(final_url, c)
            if not re.match(r"^https?://", abs_url, re.I):
                continue
            if abs_url in seen:
                continue
            seen.add(abs_url)
            path_part = urllib.parse.urlparse(abs_url).path
            base_name = urllib.parse.unquote(os.path.basename(path_part)) or f"image_{len(images)+1}"
            ext = os.path.splitext(base_name)[1].lstrip(".").upper()
            if ext == "JPEG":
                ext = "JPG"
            if ext not in ("PNG", "JPG", "WEBP", "GIF", "SVG", "AVIF"):
                ext = "PNG"
            images.append({
                "url": abs_url,
                "title": os.path.splitext(base_name)[0] or base_name,
                "ext": ext,
            })
            if len(images) >= 80:
                break

        raw_low = raw_html.lower()
        has_gate = any(
            marker in raw_low
            for marker in ("cf-browser-verification", "challenge-platform", "cf-turnstile", "g-recaptcha", "h-captcha")
        )
        if not images and has_gate:
            return {
                "ok": False,
                "error": "This website requires human verification (anti-bot / CAPTCHA gate) and cannot be scanned automatically. Open the page in your browser and right-click an image → Send to Echo.",
            }

        return {"ok": True, "page_title": page_title, "images": images}

    def read_image_data_url(self, dl_id: str) -> Dict[str, Any]:
        return self._e.read_image_data_url(dl_id)

    def get_ytdlp_update_status(self) -> Dict[str, Any]:
        return dict(self._ytdlp_update)

    def update_ytdlp_engine(self) -> Dict[str, Any]:
        if getattr(sys, "frozen", False):
            ver = self._ytdlp_update.get("version") or yt_dlp.version.__version__
            msg = f"Bundled engine (v{ver}) — updates ship with new app releases."
            self._ytdlp_update = {
                "updating": False,
                "version": ver,
                "message": msg,
                "error": "",
            }
            return {"ok": True, "updating": False, "message": msg}
        if self._ytdlp_update["updating"]:
            return {"ok": True, "updating": True}
        self._ytdlp_update["updating"] = True
        self._ytdlp_update["error"] = ""
        self._ytdlp_update["message"] = "Checking for updates..."

        def _worker() -> None:
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            try:
                proc = subprocess.run(
                    [sys.executable, "-m", "pip", "install", "--upgrade", "--quiet", "yt-dlp"],
                    capture_output=True,
                    text=True,
                    creationflags=creation_flags,
                    timeout=120,
                )
                if proc.returncode != 0:
                    err = (proc.stderr or proc.stdout or "Update failed").strip()[:160]
                    self._ytdlp_update = {
                        "updating": False,
                        "version": self._ytdlp_update["version"],
                        "message": "",
                        "error": err,
                    }
                    return

                ver_proc = subprocess.run(
                    [sys.executable, "-c", "import yt_dlp; print(yt_dlp.version.__version__)"],
                    capture_output=True,
                    text=True,
                    creationflags=creation_flags,
                    timeout=15,
                )
                new_ver = (ver_proc.stdout or "").strip() or yt_dlp.version.__version__
                old_ver = self._ytdlp_update["version"]
                msg = f"Updated to {new_ver}" if new_ver != old_ver else f"Up to date ({new_ver})"
                self._ytdlp_update = {
                    "updating": False,
                    "version": new_ver,
                    "message": msg,
                    "error": "",
                }
                self.notify("Download Engine", msg)
            except Exception as e:
                self._ytdlp_update = {
                    "updating": False,
                    "version": self._ytdlp_update["version"],
                    "message": "",
                    "error": str(e)[:150],
                }

        threading.Thread(target=_worker, daemon=True).start()
        return {"ok": True, "updating": True}

    def get_ffmpeg_status(self) -> Dict[str, Any]:
        return self._e.get_ffmpeg_status()

    def install_ffmpeg(self) -> Dict[str, Any]:
        return self._e.install_ffmpeg()

    def extract_webpage_images(self, page_url: str) -> Dict[str, Any]:
        return self._e.extract_webpage_images(page_url)

    def convert_image(self, dl_id: str, target_format: str) -> Dict[str, Any]:
        return self._e.convert_image(dl_id, target_format)

    def strip_image_exif(self, dl_id: str) -> Dict[str, Any]:
        return self._e.strip_image_exif(dl_id)

    def get_ytdlp_update_status(self) -> Dict[str, Any]:
        return self._e.get_ytdlp_update_status()

    def update_ytdlp_engine(self) -> Dict[str, Any]:
        return self._e.update_ytdlp_engine()

    def get_app_update_status(self) -> Dict[str, Any]:
        return self._e.get_app_update_status()

    def check_for_app_update(self, silent: bool = False) -> Dict[str, Any]:
        return self._e.check_for_app_update(silent)

    def download_and_install_app_update(self) -> Dict[str, Any]:
        return self._e.download_and_install_app_update()

    def window_minimize(self) -> None:
        self._e.window_minimize()

    def window_toggle_maximize(self) -> None:
        self._e.window_toggle_maximize()

    def window_close(self) -> None:
        self._e.window_close()
