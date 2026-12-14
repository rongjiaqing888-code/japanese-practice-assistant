"""Lazy Japanese TTS (edge-tts) and local playback."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path
from typing import Optional

from utils.paths import get_audio_dir

VOICE = "ja-JP-NanamiNeural"


def audio_path_for(text: str) -> Path:
    key = hashlib.sha1(f"{VOICE}:{text}".encode("utf-8")).hexdigest()[:20]
    return get_audio_dir() / f"{key}.mp3"


def synthesize(text: str, dest: Optional[Path] = None) -> Optional[Path]:
    q = (text or "").strip()
    if not q:
        return None
    path = dest or audio_path_for(q)
    if path.exists() and path.stat().st_size > 200:
        return path
    try:
        import asyncio

        import edge_tts

        async def _run() -> None:
            communicate = edge_tts.Communicate(q, VOICE)
            await communicate.save(str(path))

        asyncio.run(_run())
    except Exception:
        return None
    return path if path.exists() and path.stat().st_size > 200 else None


def play_file(path: Path) -> bool:
    p = str(path)
    if not path.exists():
        return False
    try:
        if sys.platform == "win32":
            import ctypes

            winmm = ctypes.windll.winmm
            winmm.mciSendStringW("close jpaudio", None, 0, None)
            winmm.mciSendStringW(f'open "{p}" type mpegvideo alias jpaudio', None, 0, None)
            winmm.mciSendStringW("play jpaudio", None, 0, None)
            return True
        if sys.platform == "darwin":
            import subprocess

            subprocess.Popen(["afplay", p], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    except Exception:
        return False
    return False


def speak(text: str) -> Optional[Path]:
    path = synthesize(text)
    if path:
        play_file(path)
    return path
