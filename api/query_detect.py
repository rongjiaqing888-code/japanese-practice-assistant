"""Detect whether a lookup query is Japanese, Chinese, or grammar-like."""

from __future__ import annotations

import re

_KANA = re.compile(r"[\u3040-\u30FF]")
_CJK = re.compile(r"[\u4E00-\u9FFF]")
_LATIN = re.compile(r"[A-Za-z]")


def has_kana(text: str) -> bool:
    return bool(_KANA.search(text))


def has_cjk(text: str) -> bool:
    return bool(_CJK.search(text))


def is_mostly_latin(text: str) -> bool:
    letters = [c for c in text if c.isalpha()]
    if not letters:
        return False
    latin = sum(1 for c in letters if c.isascii())
    return latin / len(letters) > 0.7


def detect_query_lang(query: str) -> str:
    q = query.strip()
    if not q:
        return "empty"
    if has_kana(q):
        return "ja"
    if is_mostly_latin(q):
        return "en"
    if has_cjk(q):
        return "cjk"
    return "ja"


def looks_like_grammar_particle(query: str) -> bool:
    q = query.strip()
    return len(q) <= 6 and (has_kana(q) or q in {"は", "が", "を", "に", "で", "と", "へ", "より", "から"})
