"""Load and save application settings (API key, model, etc.)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any

from utils.paths import get_config_path

DEFAULT_MODEL = "grok-2-latest"
DEFAULT_BASE_URL = "https://api.x.ai/v1"


@dataclass
class AppSettings:
    api_key: str = ""
    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    theme: str = "dark"
    appearance_mode: str = "Dark"
    color_theme: str = "blue"


def load_settings() -> AppSettings:
    path = get_config_path()
    if not path.exists():
        return AppSettings()
    try:
        with path.open("r", encoding="utf-8") as f:
            data: dict[str, Any] = json.load(f)
        return AppSettings(
            api_key=str(data.get("api_key", "")),
            base_url=str(data.get("base_url", DEFAULT_BASE_URL)),
            model=str(data.get("model", DEFAULT_MODEL)),
            theme=str(data.get("theme", "dark")),
            appearance_mode=str(data.get("appearance_mode", "Dark")),
            color_theme=str(data.get("color_theme", "blue")),
        )
    except (OSError, json.JSONDecodeError, TypeError):
        return AppSettings()


def save_settings(settings: AppSettings) -> None:
    path = get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(asdict(settings), f, ensure_ascii=False, indent=2)