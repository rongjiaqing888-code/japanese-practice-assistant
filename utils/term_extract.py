"""Extract linkable terms from text and dictionary metadata."""

from __future__ import annotations

import re
from typing import Any

# 佛教/学院相关常见可点词
KNOWN_TERMS = (
    "显宗",
    "密宗",
    "净土宗",
    "净土",
    "禅宗",
    "天台宗",
    "法華経",
    "比叡山",
    "延暦寺",
    "叡山学院",
    "止観",
    "四宗兼学",
    "四宗",
    "僧籍",
    "坐禅",
    "念佛",
)

TERM_PATTERN = re.compile(
    "|".join(re.escape(t) for t in sorted(KNOWN_TERMS, key=len, reverse=True))
)


def extract_inline_terms(detail_zh: str, jisho_entries: list[dict[str, Any]]) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    seen: set[str] = set()

    for term in TERM_PATTERN.findall(detail_zh or ""):
        if term not in seen:
            seen.add(term)
            found.append({"term": term, "reading": "", "gloss_zh": ""})

    return found[:20]