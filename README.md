<div align="center">

<img src="ui/icon.png" alt="Echo Download Manager Logo" width="96" height="96" />

# Echo Download Manager

**A fast, modern Windows desktop download manager for media, audio, images, and direct HTTP transfers.**

[![Latest Release](https://img.shields.io/github/v/release/itsPredzop/EchoDownloadManager?style=flat-square&color=2563EB&label=Release)](https://github.com/itsPredzop/EchoDownloadManager/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011%20(x64)-0F172A?style=flat-square&logo=windows)](https://github.com/itsPredzop/EchoDownloadManager/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/github/license/itsPredzop/EchoDownloadManager?style=flat-square&color=16A34A)](LICENSE)
[![Downloads](https://img.shields.io/github/downloads/itsPredzop/EchoDownloadManager/total?style=flat-square&color=7C3AED)](https://github.com/itsPredzop/EchoDownloadManager/releases)

[Download Installer](https://github.com/itsPredzop/EchoDownloadManager/releases/latest) · [Features](#-features) · [Screenshots](#-screenshots) · [Browser Extension](#-browser-extension) · [Contributing](CONTRIBUTING.md)

<br />

<img src="docs/screenshots/github-banner.png" alt="Echo Download Manager Banner" width="100%" />

</div>

---

## Overview

**Echo Download Manager** is a lightweight, native-feeling Windows desktop application built with Python, `pywebview` (Microsoft Edge WebView2), and `yt-dlp`. It combines a clean queue-driven download manager with media extraction, format conversion, webpage image scraping, QR mobile file sharing, and browser integration — packaged with a Windows Setup wizard and silent in-app updates.

---

## 📸 Screenshots

| Dark Mode | Light Mode |
| :---: | :---: |
| ![Echo Download Manager Dark Mode](docs/screenshots/home-dark.png) | ![Echo Download Manager Light Mode](docs/screenshots/home-light.png) |

<details>
<summary><strong>Add URL & Media Preview Dialog</strong></summary>
<br />
<p align="center">
  <img src="docs/screenshots/add-url-dark.png" alt="Add Download URL Modal" width="88%" />
</p>
</details>

---

## ✨ Features

### 🚀 Downloads & Queue Management
- **Multi-Platform Media Support:** YouTube, Vimeo, TikTok, Instagram, Facebook, Telegram, Pinterest, X / Twitter, SoundCloud, Spotify, Suno AI, Twitch, Reddit, GitHub, and direct HTTP file links.
- **Concurrent Queue & Bandwidth Control:** Configurable parallel download limit, global speed limiter (KB/s), automatic retry on error, drag-and-drop queue reordering, pause/resume, and completion actions.
- **Smart Duplicate Handling:** Prompts to auto-rename, overwrite, or skip when a file or URL already exists.
- **Live Speed Monitor:** Real-time transfer speed sparkline, ETA, progress tracking, and per-category filtering.

### 🎞️ Formats, Trimming & Image Tools
- **Flexible Video & Audio Outputs:** Export in `MP4`, `MKV`, `WebM`, `MOV`, `MP3`, or `WAV` with selectable quality (`4K`, `1080p`, `720p`, `480p`, `320 kbps`, `Lossless`) and embedded metadata/thumbnails.
- **Clip Range Trimming:** Download specific start-to-end segments of videos or audio tracks without fetching the full file.
- **Webpage Image Extractor & Gallery:** Scan any webpage for images, preview thumbnails, batch-download, convert between `PNG`, `JPG`, `WebP`, `GIF`, `BMP`, `ICO`, and `PDF`, or strip EXIF metadata for privacy.

### 🧩 Desktop Experience & Integration
- **Automatic FFmpeg Setup:** Automatically downloads and configures FFmpeg/FFprobe in the background on first launch if not already installed.
- **Browser Extension Bridge:** Built-in local loopback bridge (`127.0.0.1:47392`) for the **Send to Echo** Chrome/Edge extension, complete with domain/URL exclusion rules.
- **Mobile QR Transfer:** Serve any completed download over local Wi-Fi and scan a generated QR code to grab the file on your phone.
- **System Tray & Clipboard Monitor:** Minimize to tray, optional launch on Windows startup, and instant clipboard URL detection.
- **In-App Auto-Updater:** Checks GitHub Releases automatically, verifies SHA-256 checksums, and applies updates silently without manually clicking through the setup wizard.
- **Themes & Languages:** Switchable **Dark** and **Light** themes with **English**, **French**, and **Arabic** UI translations.

---

## Download and Install the App

[![GitHub Releases](https://img.shields.io/badge/GitHub_Releases-Download-181717?style=flat-square&logo=github)](https://github.com/itsPredzop/EchoDownloadManager/releases/latest) [![Windows](https://img.shields.io/badge/Windows_10%2F11_(x64)-2563EB?style=flat-square&logo=windows)](https://github.com/itsPredzop/EchoDownloadManager/releases/latest)

**Quick install script (Windows PowerShell)**

The fastest way to download and launch the latest official installer on Windows:

```powershell
irm https://raw.githubusercontent.com/itsPredzop/EchoDownloadManager/main/scripts/install.ps1 | iex
```

**Manual Installer (Windows 10 / 11 x64)**

1. Download the latest **`EchoDownloadManager_Setup_x.y.z.exe`** from **[GitHub Releases](https://github.com/itsPredzop/EchoDownloadManager/releases/latest)**.
2. Run the setup wizard and choose your installation folder and shortcuts (no Python required).
3. Launch **Echo Download Manager** — FFmpeg is installed automatically on first run.

> [!WARNING]
> Only download **Echo Download Manager** from this official repository (`itsPredzop/EchoDownloadManager`). Any version on third-party stores or unofficial sites claiming to be related to this project should be considered **UNSAFE**.

To uninstall at any time, use **Windows Settings → Installed apps → Echo Download Manager**, or view all versions on the [Releases](https://github.com/itsPredzop/EchoDownloadManager/releases) page.

---

## 🌐 Browser Extension

The repository includes the **Send to Echo** Manifest V3 browser extension under [`Echo-Extension/`](Echo-Extension).

To load it locally in Chrome or Edge:
1. Open `chrome://extensions` (or `edge://extensions`) and enable **Developer mode**.
2. Click **Load unpacked** and select the [`Echo-Extension`](Echo-Extension) folder.
3. Keep Echo Download Manager running (open or in the system tray) and use the toolbar icon or right-click menu (**Send to Echo**) on any page, link, video, audio, or image.

---

## 📁 Project Structure

```text
EchoDownloadManager/
├── main.py                    # Application entry point, single-instance mutex, WebView window
├── backend/
│   ├── __init__.py
│   └── engine.py              # Download engine, yt-dlp/HTTP workers, bridge, QR server, auto-updater
├── ui/
│   ├── index.html             # Desktop UI layout
│   ├── styles.css             # Dark & Light themes
│   ├── app.js                 # Frontend state & pywebview API bindings
│   ├── i18n.js                # English / French / Arabic translations
│   └── vendor/                # Bundled Lucide icons
├── Echo-Extension/            # Manifest V3 Chrome/Edge extension ("Send to Echo")
├── installer/                 # Inno Setup wizard graphics & info pages
├── EchoDownloadManager.spec   # PyInstaller build specification
├── EchoDownloadManager.iss    # Inno Setup installer script
├── build_exe.bat              # PyInstaller build script
├── build_installer.bat        # Full app + installer build script
├── requirements.txt           # Python dependencies
└── version_info.txt           # Windows PE file version metadata
```

---

## 🤝 Contributing

Contributions, bug reports, and feature requests are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) to get started, or open an issue on [GitHub Issues](https://github.com/itsPredzop/EchoDownloadManager/issues).

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
