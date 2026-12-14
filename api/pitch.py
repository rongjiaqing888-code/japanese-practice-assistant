"""Pitch-accent lookup (Kanjium) and mora high/low patterns. Not AI-invented."""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any, Optional

from utils.paths import get_app_data_dir

KANJIUM_URL = (
    "https://raw.githubusercontent.com/mifunetoshiro/kanjium/master/"
    "data/source_files/raw/accents.txt"
)
SMALL_KANA = set("ゃゅょャュョぁぃぅぇぉァィゥェォゎヮ")
_NUM = re.compile(r"(\d+)")
_lock = threading.Lock()
_index: Optional[dict[tuple[str, str], int]] = None
_by_reading: Optional[dict[str, int]] = None
_by_kanji: Optional[dict[str, int]] = None


def reset_index() -> None:
    global _index, _by_reading, _by_kanji
    with _lock:
        _index = None
        _by_reading = None
        _by_kanji = None


def mora_list(reading: str) -> list[str]:
    out: list[str] = []
    for ch in (reading or "").strip():
        if out and ch in SMALL_KANA:
            out[-1] += ch
        elif ch.strip():
            out.append(ch)
    return out


def pitch_pattern(mora_count: int, pitch_num: int) -> list[int]:
    """0=low, 1=high for each mora of the word (no particle)."""
    n = int(mora_count)
    p = int(pitch_num)
    if n <= 0:
        return []
    if p <= 0:
        return [0] + [1] * (n - 1)
    if p == 1:
        return [1] + [0] * (n - 1)
    pat: list[int] = []
    for i in range(n):
        loc = i + 1
        if i == 0:
            pat.append(0)
        elif loc <= p:
            pat.append(1)
        else:
            pat.append(0)
    return pat


def pattern_name(mora_count: int, pitch_num: int) -> str:
    p = int(pitch_num)
    if p <= 0:
        return "平板"
    if p == 1:
        return "头高"
    if p == mora_count:
        return "尾高"
    return "中高"


def _accents_path() -> Path:
    return get_app_data_dir() / "kanjium_accents.txt"


def ensure_kanjium(*, timeout: int = 45) -> bool:
    path = _accents_path()
    if path.exists() and path.stat().st_size > 1000:
        return True
    try:
        import requests

        r = requests.get(KANJIUM_URL, timeout=timeout)
        r.raise_for_status()
        path.write_bytes(r.content)
        return path.exists() and path.stat().st_size > 1000
    except Exception:
        return path.exists() and path.stat().st_size > 1000


def _parse_pitch_num(raw: str) -> Optional[int]:
    m = _NUM.search(raw.replace(" ", ","))
    if not m:
        return None
    return int(m.group(1))


def _load_index(*, download: bool = False) -> None:
    global _index, _by_reading, _by_kanji
    with _lock:
        if _index is not None:
            return
        _index = {}
        _by_reading = {}
        _by_kanji = {}
        if download:
            ensure_kanjium()
        path = _accents_path()
        if not path.exists() or path.stat().st_size < 1000:
            return
        text = path.read_text(encoding="utf-8", errors="replace")
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = re.split(r"[\t]+", line)
            if len(parts) < 3:
                parts = line.split()
            if len(parts) < 3:
                continue
            kanji, reading, acc = parts[0].strip(), parts[1].strip(), parts[2].strip()
            num = _parse_pitch_num(acc)
            if num is None:
                continue
            _index[(kanji, reading)] = num
            _by_reading.setdefault(reading, num)
            _by_kanji.setdefault(kanji, num)


def lookup_pitch_num(kanji: str, reading: str, *, download: bool = False) -> Optional[int]:
    _load_index(download=download)
    if _index is None:
        return None
    k, r = (kanji or "").strip(), (reading or "").strip()
    if k and r and (k, r) in _index:
        return _index[(k, r)]
    if r and _by_reading and r in _by_reading:
        return _by_reading[r]
    if k and _by_kanji and k in _by_kanji:
        return _by_kanji[k]
    if r and k and r != k and (r, r) in _index:
        return _index[(r, r)]
    return None


def attach_pitch(data: dict[str, Any]) -> dict[str, Any]:
    """Mutate lookup payload with pitch fields; never invent a number."""
    reading = str(data.get("reading") or "").strip()
    head = str(data.get("headword") or data.get("query") or "").strip()
    morae = mora_list(reading or head)
    existing = data.get("pitch") if isinstance(data.get("pitch"), dict) else {}
    num = existing.get("num") if existing else None
    try:
        num = int(num) if num is not None else None
    except (TypeError, ValueError):
        num = None
    if num is None and (head or reading):
        num = lookup_pitch_num(head, reading)
    payload: dict[str, Any] = {
        "morae": morae,
        "num": num,
        "pattern": pitch_pattern(len(morae), num) if num is not None and morae else [],
        "pattern_name": pattern_name(len(morae), num) if num is not None and morae else "",
        "source": "kanjium" if num is not None else "",
    }
    data["pitch"] = payload
    modules = data.get("modules") if isinstance(data.get("modules"), dict) else {}
    modules["audio"] = True
    data["modules"] = modules
    return data
