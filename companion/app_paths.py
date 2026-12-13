from __future__ import annotations

import os
import sys
from pathlib import Path


APP_NAME = "Universal Media Controller"


def resource_dir() -> Path:
    """Folder containing read-only files bundled with the application."""
    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        return Path(frozen_root)
    return Path(__file__).resolve().parent


def data_dir() -> Path:
    """Writable persistent data folder for logs, settings, and caches."""
    if not getattr(sys, "frozen", False):
        return Path(__file__).resolve().parent

    local_app_data = os.environ.get("LOCALAPPDATA")
    root = Path(local_app_data) if local_app_data else Path.home() / "AppData" / "Local"
    path = root / APP_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path

