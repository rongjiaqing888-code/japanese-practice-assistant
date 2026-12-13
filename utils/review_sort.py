"""Sort vocabulary for home cards by review recency."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from database.db import Vocabulary

RECENT_REVIEW_HOURS = 2
STALE_REVIEW_DAYS = 7


def parse_review_time(iso: str) -> Optional[datetime]:
    if not iso or not iso.strip():
        return None
    try:
        return datetime.fromisoformat(iso.strip())
    except ValueError:
        return None


def review_bucket(vocab: "Vocabulary", *, now: Optional[datetime] = None) -> str:
    now = now or datetime.now()
    t = parse_review_time(vocab.last_reviewed_at)
    if t and (now - t) <= timedelta(hours=RECENT_REVIEW_HOURS):
        return "recent"
    if t is None or (now - t) >= timedelta(days=STALE_REVIEW_DAYS):
        return "due"
    return "normal"


def bucket_title(bucket: str) -> str:
    return {
        "recent": "刚复习",
        "due": "建议复习（久未复习）",
        "normal": "其他词条",
    }.get(bucket, "词条")


def home_sort_key(vocab: "Vocabulary") -> tuple:
    now = datetime.now()
    t = parse_review_time(vocab.last_reviewed_at)
    bucket = review_bucket(vocab, now=now)
    if bucket == "recent":
        ts = t.timestamp() if t else 0.0
        return (0, -ts, vocab.kanji)
    if bucket == "due":
        ts = t.timestamp() if t else 0.0
        return (1, ts, vocab.kanji)
    ts = t.timestamp() if t else 0.0
    return (2, ts, vocab.kanji)