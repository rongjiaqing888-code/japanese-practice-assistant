"""Offline lookup: vocabulary + Buddhist dictionary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from database.db import Database


@dataclass
class OfflineLookupHit:
    source: str  # vocabulary | dictionary
    term: str
    reading: str
    meaning_zh: str
    extra: str
    vocab_id: Optional[int] = None


def offline_lookup(db: Database, query: str, limit: int = 20) -> list[OfflineLookupHit]:
    q = query.strip()
    if not q:
        return []

    hits: list[OfflineLookupHit] = []
    for v in db.search_vocabulary(query=q)[:limit]:
        tag_names = ", ".join(db.get_vocab_tag_names(v.id))
        extra = f"分区：{v.category}；标签：{tag_names or '—'}"
        if v.notes:
            extra += f"；{v.notes}"
        hits.append(
            OfflineLookupHit(
                source="vocabulary",
                term=v.kanji,
                reading=v.reading,
                meaning_zh=v.meaning_zh,
                extra=extra,
                vocab_id=v.id,
            )
        )

    remaining = max(0, limit - len(hits))
    if remaining:
        for row in db.lookup_buddhist_dictionary(q, limit=remaining):
            hits.append(
                OfflineLookupHit(
                    source="dictionary",
                    term=row["term"],
                    reading=row["reading"],
                    meaning_zh=row["meaning_zh"],
                    extra=row.get("buddhist_note", ""),
                )
            )
    return hits


def format_lookup_results(query: str, hits: list[OfflineLookupHit]) -> str:
    if not hits:
        return f"未找到「{query}」的离线释义。可尝试汉字、假名或中文关键词。"
    lines = [f"【离线查询】「{query}」共 {len(hits)} 条：", ""]
    for i, h in enumerate(hits, 1):
        src = "词库" if h.source == "vocabulary" else "佛教辞书"
        lines.append(f"{i}. [{src}] {h.term}（{h.reading}）")
        lines.append(f"   释义：{h.meaning_zh or '—'}")
        if h.extra:
            lines.append(f"   注：{h.extra}")
    return "\n".join(lines)