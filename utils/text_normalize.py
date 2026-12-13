"""Simplified/traditional normalization and lookup variants."""

from __future__ import annotations

try:
    from opencc import OpenCC

    _S2T = OpenCC("s2t")
except ImportError:
    _S2T = None

# Fallback when OpenCC is not installed
_MANUAL_S2T = str.maketrans(
    {
        "华": "華",
        "义": "義",
        "经": "經",
        "证": "證",
        "觉": "覺",
        "师": "師",
        "观": "觀",
        "览": "覽",
        "来": "來",
        "国": "國",
        "学": "學",
        "灵": "靈",
        "宝": "寶",
        "坛": "壇",
        "众": "眾",
        "说": "說",
        "门": "門",
        "东": "東",
        "诸": "諸",
        "岛": "島",
    }
)


def to_traditional(text: str) -> str:
    s = text.strip()
    if not s:
        return s
    if _S2T is not None:
        return _S2T.convert(s)
    return s.translate(_MANUAL_S2T)


def normalize_term(text: str) -> str:
    return to_traditional(text.strip())


def lookup_variants(kanji: str, reading: str = "") -> list[str]:
    out: list[str] = []
    for raw in (kanji.strip(), to_traditional(kanji), reading.strip()):
        if raw and raw not in out:
            out.append(raw)
    return out


def term_matches(a: str, b: str) -> bool:
    return normalize_term(a) == normalize_term(b)


def contains_term(haystack: str, needle: str) -> bool:
    if not needle:
        return False
    h = normalize_term(haystack)
    n = normalize_term(needle)
    return n in h or needle in haystack