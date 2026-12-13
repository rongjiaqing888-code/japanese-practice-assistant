"""Yori Dict lookup — Japanese with zh-cn definitions."""

from __future__ import annotations

from typing import Any, Optional

import requests

YORI_BASE = "https://yori-dict-production.up.railway.app"
TIMEOUT = 15


def lookup_yori(query: str, lang: str = "zh-cn") -> Optional[dict[str, Any]]:
    q = query.strip()
    if not q:
        return None
    try:
        r = requests.get(
            f"{YORI_BASE}/v1/lookup",
            params={"q": q, "dictionary": "ja", "lang": lang},
            timeout=TIMEOUT,
        )
        if r.status_code != 200:
            return None
        data = r.json()
        return data if data else None
    except requests.RequestException:
        return None