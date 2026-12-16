import ctypes
import os
import sys
import urllib.request
from pathlib import Path

import webview

from backend.engine import BabyloneApi, BabyloneEngine, get_windows_work_area


def _acquire_single_instance_mutex():
    """Ensure a single Echo instance and wake an existing instance if already running."""
    try:
        kernel32 = ctypes.windll.kernel32
        mutex = kernel32.CreateMutexW(None, False, "EchoDownloadManagerMutex")
        if kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
            if "--minimized" not in sys.argv:
                try:
                    urllib.request.urlopen("http://127.0.0.1:47392/show", timeout=1.5).read()
                except Exception:
                    pass
            return None
        return mutex
    except Exception:
        return True


def main() -> None:
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Echo.DownloadManager")
    except Exception:
        pass

    _instance_mutex = _acquire_single_instance_mutex()
    if _instance_mutex is None:
        return

    is_frozen = getattr(sys, "frozen", False)
    resource_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    ui_index = resource_dir / "ui" / "index.html"

    data_dir = None
    if is_frozen:
        exe_data = Path(sys.executable).resolve().parent / "data"
        if exe_data.exists():
            data_dir = exe_data
        else:
            local_app_data = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
            data_dir = Path(local_app_data) / "EchoDownloadManager" / "data"

    engine = BabyloneEngine(resource_dir, data_dir=data_dir)
    api = BabyloneApi(engine)

    work_left, work_top, work_w, work_h = get_windows_work_area()
    width = min(1200, max(940, work_w - 60))
    height = min(780, max(600, work_h - 60))
    pos_x = work_left + max(0, (work_w - width) // 2)
    pos_y = work_top + max(0, (work_h - height) // 2)

    window = webview.create_window(
        title="Echo Download Manager",
        url=str(ui_index),
        js_api=api,
        x=pos_x,
        y=pos_y,
        width=width,
        height=height,
        min_size=(940, 580),
        frameless=True,
        easy_drag=False,
        hidden=("--minimized" in sys.argv),
        background_color="#0E1015",
    )
    engine.window = window

    def _enable_taskbar_minimize() -> None:
        try:
            native = getattr(window, "native", None)
            if not native:
                return
            hwnd = int(native.Handle.ToInt64())
            user32 = ctypes.windll.user32
            GWL_STYLE = -16
            WS_MINIMIZEBOX = 0x00020000
            WS_SYSMENU = 0x00080000
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOZORDER = 0x0004
            SWP_FRAMECHANGED = 0x0020

            style = user32.GetWindowLongW(hwnd, GWL_STYLE)
            new_style = style | WS_MINIMIZEBOX | WS_SYSMENU
            if new_style != style:
                user32.SetWindowLongW(hwnd, GWL_STYLE, new_style)
                user32.SetWindowPos(
                    hwnd, 0, 0, 0, 0, 0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED,
                )

            WM_GETICON = 0x007F
            GCLP_HICON = -14
            GCLP_HICONSM = -34
            set_class_long = getattr(user32, "SetClassLongPtrW", user32.SetClassLongW)
            h_big = user32.SendMessageW(hwnd, WM_GETICON, 1, 0)
            h_sm = user32.SendMessageW(hwnd, WM_GETICON, 0, 0)
            if h_big:
                set_class_long(hwnd, GCLP_HICON, ctypes.c_void_p(h_big))
            if h_sm:
                set_class_long(hwnd, GCLP_HICONSM, ctypes.c_void_p(h_sm))
        except Exception:
            pass

    window.events.shown += _enable_taskbar_minimize
    window.events.closing += lambda: engine._save_state()
    engine.start_tray()
    engine.start_extension_bridge()
    if not engine.get_ffmpeg_status().get("installed"):
        engine.install_ffmpeg()
    engine.check_for_app_update(silent=True)

    logo_png = resource_dir / "ui" / "icon.png"
    logo_ico = resource_dir / "ui" / "icon.ico"
    if not is_frozen and logo_png.exists() and not logo_ico.exists():
        try:
            from PIL import Image
            img = Image.open(logo_png).convert("RGBA")
            img.save(logo_ico, format="ICO", sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (256, 256)])
        except Exception:
            pass

    webview.start(
        debug=("--debug" in sys.argv),
        icon=str(logo_ico) if logo_ico.exists() else None,
    )


if __name__ == "__main__":
    main()
