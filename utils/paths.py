"""Application paths for data, config, and database."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "JapanesePracticeAssistant"


def get_app_data_dir() -> Path:
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support" / APP_DIR_NAME
    elif sys.platform.startswith("win"):
        appdata = os.environ.get("APPDATA")
        base = Path(appdata) / APP_DIR_NAME if appdata else Path.home() / APP_DIR_NAME
    else:
        base = Path.home() / ".local" / "share" / APP_DIR_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def get_db_path() -> Path:
    return get_app_data_dir() / "app.db"


def get_config_path() -> Path:
    return get_app_data_dir() / "config.json"


def get_chat_export_dir() -> Path:
    d = get_app_data_dir() / "chat_exports"
    d.mkdir(parents=True, exist_ok=True)
    return d