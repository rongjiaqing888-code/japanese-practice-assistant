"""Tenkai dictionary API."""

from __future__ import annotations

from typing import Any, Optional

import requests

TENKAI_WORD = "https://tenkai.uk/api/bot/word"
TIMEOUT = 15


def lookup_tenkai(query: str) -> Optional[dict[str, Any]]:
    q = query.strip()[:100]
    if not q:
        return None
    try:
        r = requests.get(TENKAI_WORD, params={"q": q}, timeout=TIMEOUT)
        if r.status_code == 404:
            return None
        if r.status_code == 429:
            return None
        r.raise_for_status()
        return r.json()
    except requests.RequestException:
        return None