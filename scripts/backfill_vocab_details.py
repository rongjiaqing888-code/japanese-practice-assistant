"""Backfill detail_zh/detail_ja for vocabulary rows that lack them."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from database.db import Database
from utils.vocab_save import save_vocab_record


def main() -> None:
    db = Database()
    db.initialize()
    items = db.search_vocabulary()
    updated = 0
    for v in items:
        if v.detail_zh.strip() and v.detail_ja.strip():
            continue
        data = {
            "kanji": v.kanji,
            "reading": v.reading,
            "meaning_zh": v.meaning_zh,
            "example_ja": v.example_ja,
            "category": v.category,
            "detail_zh": v.detail_zh,
            "detail_ja": v.detail_ja,
            "tags_raw": ", ".join(db.get_vocab_tag_names(v.id)),
        }
        save_vocab_record(db, data, vocab_id=v.id, use_cache=True)
        nv = db.get_vocabulary(v.id)
        if nv and (nv.detail_zh.strip() or nv.detail_ja.strip()):
            updated += 1
            print(v.kanji, "-> zh", len(nv.detail_zh), "ja", len(nv.detail_ja))
    print("updated", updated, "of", len(items))


if __name__ == "__main__":
    main()