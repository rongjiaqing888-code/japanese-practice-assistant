"""Persist vocabulary rows with lookup details."""

from __future__ import annotations

from typing import Any, Optional

from api.enrich_merge import EnrichResult
from api.word_lookup import lookup_as_vocab_fields, lookup_word
from config.settings import load_settings
from database.db import Database


def enrich_into_data(
    db: Database,
    kanji: str,
    reading: str,
    data: dict[str, Any],
    *,
    use_cache: bool = True,
    force: bool = False,
) -> EnrichResult:
    """Fill meaning/detail fields on *data* from lookup when missing or *force*."""
    has_zh = bool(str(data.get("detail_zh", "")).strip())
    has_ja = bool(str(data.get("detail_ja", "")).strip())
    need = force or not (has_zh or has_ja)
    if not need:
        return EnrichResult(
            kanji=kanji,
            reading=reading,
            meaning_zh=str(data.get("meaning_zh", "")),
            detail_zh=str(data.get("detail_zh", "")),
            detail_ja=str(data.get("detail_ja", "")),
        )

    query = (kanji or reading or "").strip()
    result = lookup_word(query, db=db, settings=load_settings(), force=force or not use_cache)
    if not result.get("ok"):
        return EnrichResult(
            kanji=kanji,
            reading=reading,
            meaning_zh=str(data.get("meaning_zh", "")),
            detail_zh=str(data.get("detail_zh", "")),
            detail_ja=str(data.get("detail_ja", "")),
            sources=["lookup-failed"],
        )

    fields = lookup_as_vocab_fields(result)
    if fields["meaning_zh"] and (force or not str(data.get("meaning_zh", "")).strip()):
        data["meaning_zh"] = fields["meaning_zh"][:200]
    if fields["reading"] and not str(data.get("reading", reading)).strip():
        data["reading"] = fields["reading"]
    if fields["kanji"] and not str(data.get("kanji", kanji)).strip():
        data["kanji"] = fields["kanji"]
    if fields["example_ja"] and (force or not str(data.get("example_ja", "")).strip()):
        data["example_ja"] = fields["example_ja"]
    if fields["detail_zh"].strip():
        data["detail_zh"] = fields["detail_zh"]
    if fields["detail_ja"].strip():
        data["detail_ja"] = fields["detail_ja"]
    data["lookup_json"] = fields["lookup_json"]
    engine = str(result.get("engine") or "lookup")
    return EnrichResult(
        kanji=fields["kanji"] or kanji,
        reading=fields["reading"] or reading,
        meaning_zh=fields["meaning_zh"],
        example_ja=fields["example_ja"],
        detail_zh=fields["detail_zh"],
        detail_ja=fields["detail_ja"],
        sources=[engine],
    )


def save_vocab_record(
    db: Database,
    data: dict[str, Any],
    *,
    vocab_id: Optional[int] = None,
    use_cache: bool = True,
    force_enrich: bool = False,
) -> int:
    tags_raw = str(data.pop("tags_raw", ""))
    tag_names = [p.strip() for p in tags_raw.replace("，", ",").split(",") if p.strip()]

    kanji = str(data["kanji"]).strip()
    reading = str(data["reading"]).strip()
    meaning_zh = str(data.get("meaning_zh", "")).strip()
    example_ja = str(data.get("example_ja", "")).strip()
    category = str(data["category"])

    enrich_into_data(
        db,
        kanji,
        reading,
        data,
        use_cache=use_cache,
        force=force_enrich,
    )
    kanji = str(data.get("kanji", kanji)).strip()
    reading = str(data.get("reading", reading)).strip()
    meaning_zh = str(data.get("meaning_zh", meaning_zh)).strip()
    example_ja = str(data.get("example_ja", example_ja)).strip()
    detail_zh = str(data.get("detail_zh", "")).strip()
    detail_ja = str(data.get("detail_ja", "")).strip()
    lookup_json = str(data.get("lookup_json", "")).strip() or None

    if vocab_id is None:
        vid = db.add_vocabulary(kanji, reading, meaning_zh, example_ja, category)
    else:
        vid = vocab_id
        db.update_vocabulary(vid, kanji, reading, meaning_zh, example_ja, category)

    db.update_vocabulary_enrichment(
        vid,
        detail_zh=detail_zh,
        detail_ja=detail_ja,
        reading=reading or None,
        meaning_zh=meaning_zh or None,
        example_ja=example_ja or None,
        lookup_json=lookup_json,
    )
    if tag_names:
        db.set_vocab_tags(vid, tag_names)
    return vid
