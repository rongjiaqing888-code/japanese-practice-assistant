"""Free machine translation (MyMemory) for zh / ja enrichment."""

from __future__ import annotations

import re
import time
from typing import Optional
from urllib.parse import quote

import requests

TIMEOUT = 20
HEADERS = {"User-Agent": "JapanesePracticeAssistant/1.0 (educational)"}
MYMEMORY_URL = "https://api.mymemory.translated.net/get"
_last_at = 0.0
GAP = 0.5
_MAX_CHUNK = 450


def _throttle() -> None:
    global _last_at
    now = time.time()
    wait = GAP - (now - _last_at)
    if wait > 0:
        time.sleep(wait)
    _last_at = time.time()


def _lang_pair(source: str, target: str) -> str:
    src = source.lower().replace("_", "-")
    tgt = target.lower().replace("_", "-")
    if src in ("zh", "zh-cn", "zh-tw"):
        src = "zh-CN"
    if tgt in ("zh", "zh-cn"):
        tgt = "zh-CN"
    return f"{src}|{tgt}"


def translate_text(text: str, source: str, target: str) -> Optional[str]:
    raw = text.strip()
    if not raw:
        return None
    pair = _lang_pair(source, target)
    parts: list[str] = []
    for chunk in _chunk_text(raw):
        _throttle()
        try:
            r = requests.get(
                MYMEMORY_URL,
                params={"q": chunk, "langpair": pair},
                headers=HEADERS,
                timeout=TIMEOUT,
            )
            r.raise_for_status()
            data = r.json()
            if data.get("responseStatus") != 200:
                continue
            seg = (data.get("responseData") or {}).get("translatedText") or ""
            seg = seg.strip()
            if seg:
                parts.append(seg)
        except (requests.RequestException, ValueError, TypeError):
            continue
    if not parts:
        return None
    return _merge_chunks(parts)


def _chunk_text(text: str) -> list[str]:
    if len(text) <= _MAX_CHUNK:
        return [text]
    chunks: list[str] = []
    buf = ""
    for piece in re.split(r"([。．！？\n.!?])", text):
        if not piece:
            continue
        if len(buf) + len(piece) > _MAX_CHUNK and buf:
            chunks.append(buf)
            buf = piece
        else:
            buf += piece
    if buf:
        chunks.append(buf)
    return chunks or [text[:_MAX_CHUNK]]


def _merge_chunks(parts: list[str]) -> str:
    return "".join(parts).strip()


def is_mostly_latin(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if len(letters) < 8:
        return False
    latin = sum(1 for c in letters if ord(c) < 0x0250)
    return latin / len(letters) > 0.65


def ensure_chinese(text: str, *, source_hint: str = "ja") -> str:
    """Return Chinese text; translate if content looks non-Chinese."""
    s = text.strip()
    if not s:
        return ""
    if is_mostly_latin(s):
        tr = translate_text(s, "en", "zh-CN")
        return tr or s
    if source_hint == "ja" and not _has_cjk(s):
        tr = translate_text(s, "ja", "zh-CN")
        return tr or s
    if _cjk_ratio(s) < 0.15 and source_hint == "ja":
        tr = translate_text(s, "ja", "zh-CN")
        return tr or s
    return s


def ensure_japanese(text: str, *, source_hint: str = "zh") -> str:
    s = text.strip()
    if not s:
        return ""
    if _has_japanese_script(s):
        return s
    if source_hint == "zh":
        tr = translate_text(s, "zh-CN", "ja")
        return tr or s
    if is_mostly_latin(s):
        tr = translate_text(s, "en", "ja")
        return tr or s
    tr = translate_text(s, "zh-CN", "ja")
    return tr or s


def _has_cjk(s: str) -> bool:
    return any("\u4e00" <= c <= "\u9fff" for c in s)


def _has_japanese_script(s: str) -> bool:
    for c in s:
        o = ord(c)
        if 0x3040 <= o <= 0x30FF or 0x3400 <= o <= 0x9FFF:
            return True
    return False


def _cjk_ratio(s: str) -> float:
    if not s:
        return 0.0
    cjk = sum(1 for c in s if "\u4e00" <= c <= "\u9fff")
    return cjk / len(s)