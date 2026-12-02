"""Application paths for data, config, and database."""

from __future__ import annotations

import os
from pathlib import Path

APP_DIR_NAME = "JapanesePracticeAssistant"


def get_app_data_dir() -> Path:
    appdata = os.environ.get("APPDATA")
    if appdata:
        base = Path(appdata) / APP_DIR_NAME
    else:
        base = Path.home() / APP_DIR_NAME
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