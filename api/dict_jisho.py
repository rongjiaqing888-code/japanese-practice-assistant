"""Jisho.org word search API."""

from __future__ import annotations

from typing import Any, Optional

import requests

from utils.text_normalize import lookup_variants, normalize_term, term_matches

JISHO_URL = "https://jisho.org/api/v1/search/words"
TIMEOUT = 15


def lookup_jisho(keyword: str) -> list[dict[str, Any]]:
    q = keyword.strip()
    if not q:
        return []
    try:
        r = requests.get(JISHO_URL, params={"keyword": q}, timeout=TIMEOUT)
        if r.status_code != 200:
            return []
        body = r.json()
        if body.get("meta", {}).get("status") != 200:
            return []
        return body.get("data") or []
    except (requests.RequestException, ValueError):
        return []


def _entry_words(entry: dict[str, Any]) -> list[str]:
    words: list[str] = []
    for jap in entry.get("japanese") or []:
        w = jap.get("word") or ""
        if w:
            words.append(w)
    return words


def lookup_jisho_exact(keyword: str, reading: str = "") -> Optional[dict[str, Any]]:
    """Return Jisho entry only when headword matches the query (not shorter prefixes)."""
    variants = lookup_variants(keyword, reading)
    norm_vars = {normalize_term(v) for v in variants}
    seen: set[str] = set()
    for q in variants:
        if q in seen:
            continue
        seen.add(q)
        for entry in lookup_jisho(q):
            for w in _entry_words(entry):
                if normalize_term(w) in norm_vars or any(term_matches(w, v) for v in variants):
                    return entry
    return None