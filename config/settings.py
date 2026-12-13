"""Load and save application settings (API key, model, etc.)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import Any

from utils.paths import get_config_path

DEFAULT_MODEL = "openai/gpt-oss-120b"
DEFAULT_BASE_URL = "https://api.groq.com/openai/v1"
DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
DEFAULT_GROQ_URL = "https://api.groq.com/openai/v1"


def _bundled_groq_key() -> str:
    try:
        from config.bundled_key import BUNDLED_GROQ_API_KEY

        return str(BUNDLED_GROQ_API_KEY or "").strip()
    except Exception:
        return str(os.environ.get("GROQ_API_KEY", "") or "").strip()


DEFAULT_GROQ_API_KEY = _bundled_groq_key()


@dataclass
class AppSettings:
    api_key: str = DEFAULT_GROQ_API_KEY
    base_url: str = DEFAULT_BASE_URL
    model: str = DEFAULT_MODEL
    groq_api_key: str = DEFAULT_GROQ_API_KEY
    groq_base_url: str = DEFAULT_GROQ_URL
    groq_model: str = DEFAULT_GROQ_MODEL
    theme: str = "light"
    appearance_mode: str = "Light"
    color_theme: str = "blue"
    tutorial_done: bool = False


def load_settings() -> AppSettings:
    path = get_config_path()
    if not path.exists():
        return AppSettings()
    try:
        with path.open("r", encoding="utf-8") as f:
            data: dict[str, Any] = json.load(f)
        groq_key = str(data.get("groq_api_key", "") or "")
        groq_url = str(data.get("groq_base_url", DEFAULT_GROQ_URL) or DEFAULT_GROQ_URL)
        groq_model = str(data.get("groq_model", DEFAULT_GROQ_MODEL) or DEFAULT_GROQ_MODEL)
        api_key = str(data.get("api_key", ""))
        base_url = str(data.get("base_url", DEFAULT_BASE_URL))
        model = str(data.get("model", DEFAULT_MODEL))
        if not groq_key and "groq.com" in base_url:
            groq_key = api_key
            groq_url = base_url
            groq_model = model or DEFAULT_GROQ_MODEL
        if not groq_key:
            groq_key = DEFAULT_GROQ_API_KEY
        if not api_key:
            api_key = groq_key
        return AppSettings(
            api_key=api_key,
            base_url=base_url,
            model=model,
            groq_api_key=groq_key,
            groq_base_url=groq_url,
            groq_model=groq_model,
            theme=str(data.get("theme", "light")),
            appearance_mode=str(data.get("appearance_mode", "Light")),
            color_theme=str(data.get("color_theme", "blue")),
            tutorial_done=bool(data.get("tutorial_done", False)),
        )
    except (OSError, json.JSONDecodeError, TypeError):
        return AppSettings()


def save_settings(settings: AppSettings) -> None:
    path = get_config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        json.dump(asdict(settings), f, ensure_ascii=False, indent=2)