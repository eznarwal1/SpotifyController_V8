from __future__ import annotations

import asyncio
import base64
import ctypes
from ctypes import wintypes
import os
import subprocess
import threading

from PIL import Image, ImageDraw
import comtypes
import pystray

import main as companion
from app_paths import data_dir


APP_TITLE = "Universal Media Controller"
MUTEX_NAME = r"Local\UniversalMediaControllerCompanion"
ERROR_ALREADY_EXISTS = 183
KERNEL32 = ctypes.WinDLL("kernel32", use_last_error=True)
KERNEL32.CreateMutexW.argtypes = (
    ctypes.c_void_p,
    wintypes.BOOL,
    ctypes.c_wchar_p,
)
KERNEL32.CreateMutexW.restype = ctypes.c_void_p
KERNEL32.CloseHandle.argtypes = (ctypes.c_void_p,)
KERNEL32.CloseHandle.restype = ctypes.c_bool


def acquire_single_instance() -> int | None:
    ctypes.set_last_error(0)
    handle = KERNEL32.CreateMutexW(None, False, MUTEX_NAME)
    if not handle or ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        if handle:
            KERNEL32.CloseHandle(handle)
        return None
    return int(handle)


def tray_image() -> Image.Image:
    image = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.ellipse((4, 4, 60, 60), fill=(29, 185, 84, 255))
    for y, width in ((22, 31), (31, 36), (40, 29)):
        draw.arc((14, y - 7, 14 + width, y + 8), 205, 335, fill="white", width=4)
    return image


def open_logs(_icon: pystray.Icon, _item: pystray.MenuItem) -> None:
    folder = data_dir()
    folder.mkdir(parents=True, exist_ok=True)
    os.startfile(str(folder))


def open_terminal(icon: pystray.Icon, _item: pystray.MenuItem) -> None:
    try:
        companion.DEBUG_LOG.parent.mkdir(parents=True, exist_ok=True)
        companion.DEBUG_LOG.touch(exist_ok=True)
        log_path = str(companion.DEBUG_LOG).replace("'", "''")
        script = (
            "$Host.UI.RawUI.WindowTitle = 'Universal Media Controller Logs'\n"
            f"Get-Content -LiteralPath '{log_path}' -Encoding UTF8 -Tail 80 -Wait"
        )
        encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
        subprocess.Popen(
            ["powershell.exe", "-NoProfile", "-EncodedCommand", encoded],
            creationflags=subprocess.CREATE_NEW_CONSOLE,
        )
    except OSError as exc:
        companion.log(f"Could not open log terminal: {exc}")
        icon.notify("Could not open the log terminal.", APP_TITLE)


def run() -> int:
    mutex = acquire_single_instance()
    if mutex is None:
        return 0

    companion.log("Tray application starting.")

    stop_requested = threading.Event()
    failure: list[BaseException] = []

    def companion_worker() -> None:
        comtypes.CoInitialize()
        try:
            asyncio.run(
                companion.main(
                    interactive=False,
                    external_stop=stop_requested,
                )
            )
        except BaseException as exc:
            failure.append(exc)
            companion.log(f"Fatal tray-app error: {type(exc).__name__}: {exc}")
            icon.stop()
        finally:
            comtypes.CoUninitialize()

    def exit_app(icon: pystray.Icon, _item: pystray.MenuItem) -> None:
        stop_requested.set()
        icon.stop()

    icon = pystray.Icon(
        "universal_media_controller",
        tray_image(),
        APP_TITLE,
        menu=pystray.Menu(
            pystray.MenuItem("Companion is running", None, enabled=False),
            pystray.MenuItem("Open terminal", open_terminal, default=True),
            pystray.MenuItem("Open logs", open_logs),
            pystray.MenuItem("Exit", exit_app),
        ),
    )

    worker = threading.Thread(target=companion_worker, name="Companion", daemon=True)
    worker.start()
    icon.run()
    stop_requested.set()
    worker.join(timeout=8.0)
    KERNEL32.CloseHandle(mutex)
    return 1 if failure else 0


if __name__ == "__main__":
    raise SystemExit(run())
