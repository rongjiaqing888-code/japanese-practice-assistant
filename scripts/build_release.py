"""Build desktop packages. Windows: run here. macOS: run on a Mac (or CI)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _write_bundled_key() -> None:
    key = (os.environ.get("GROQ_API_KEY") or "").strip()
    if not key:
        cfg = Path.home() / "AppData" / "Roaming" / "JapanesePracticeAssistant" / "config.json"
        if sys.platform == "darwin":
            cfg = Path.home() / "Library" / "Application Support" / "JapanesePracticeAssistant" / "config.json"
        if cfg.exists():
            try:
                import json

                data = json.loads(cfg.read_text(encoding="utf-8"))
                key = str(data.get("groq_api_key") or data.get("api_key") or "").strip()
            except Exception:
                key = ""
    dest = ROOT / "config" / "bundled_key.py"
    dest.write_text(f'BUNDLED_GROQ_API_KEY = "{key}"\n', encoding="utf-8")


def main() -> None:
    os.chdir(ROOT)
    _write_bundled_key()
    import customtkinter
    import PyInstaller.__main__

    sep = ";" if sys.platform.startswith("win") else ":"
    ctk_dir = str(Path(customtkinter.__file__).resolve().parent)
    name = os.environ.get("APP_NAME") or "日语修行助手"
    add = [
        f"--add-data={ROOT / 'data'}{sep}data",
        f"--add-data={ctk_dir}{sep}customtkinter",
    ]
    args = [
        "--noconfirm",
        "--clean",
        "--windowed",
        f"--name={name}",
        "--onedir",
        "--hidden-import=customtkinter",
        "--hidden-import=darkdetect",
        "--hidden-import=opencc",
        "--hidden-import=requests",
        "--collect-all=customtkinter",
        "--collect-all=opencc",
        *add,
        str(ROOT / "main.py"),
    ]
    PyInstaller.__main__.run(args)
    dist = ROOT / "dist" / name
    print("built:", dist)


if __name__ == "__main__":
    main()
