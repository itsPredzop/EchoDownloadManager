<div align="center">

<img src="ui/icon.png" alt="Echo Download Manager Logo" width="96" height="96" />

# Echo Download Manager

**A fast, modern Windows desktop download manager for media, audio, images, and direct HTTP transfers.**

[![Latest Release](https://img.shields.io/github/v/release/itsPredzop/EchoDownloadManager?style=flat-square&color=2563EB&label=Release)](https://github.com/itsPredzop/EchoDownloadManager/releases/latest)
[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011%20(x64)-0F172A?style=flat-square&logo=windows)](https://github.com/itsPredzop/EchoDownloadManager/releases/latest)
[![Python](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/github/license/itsPredzop/EchoDownloadManager?style=flat-square&color=16A34A)](LICENSE)
[![Downloads](https://img.shields.io/github/downloads/itsPredzop/EchoDownloadManager/total?style=flat-square&color=7C3AED)](https://github.com/itsPredzop/EchoDownloadManager/releases)

[Download Installer](https://github.com/itsPredzop/EchoDownloadManager/releases/latest) · [Features](#features) · [Screenshots](#-screenshots) · [Browser Extension](#-browser-extension) · [Contributing](CONTRIBUTING.md)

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

## Features

- ⚡ Fast Multi-Connection & Media Downloads (YouTube, TikTok, Vimeo, Direct HTTP & more)
- 🎞️ Video, Audio, Clip Trimming & Format Conversion (with Auto FFmpeg)
- 🖼️ Webpage Image Extractor, Converter & EXIF Stripper
- 📋 Smart Download Queue, Speed Limiter & Clipboard Monitor
- 🌐 Chrome / Edge Browser Extension & QR Wi-Fi Mobile Transfer
- 🌙 Dark & Light Themes with Modern UI (English, French, Arabic)
- 🔄 Silent In-App Auto-Updates
- ❤️ Free and Open Source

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

## 🤝 Contributing

Contributions, bug reports, and feature requests are welcome! See [CONTRIBUTING.md](CONTRIBUTING.md) to get started, or open an issue on [GitHub Issues](https://github.com/itsPredzop/EchoDownloadManager/issues).

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for details.
