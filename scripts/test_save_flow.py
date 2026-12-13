"""Simulate UI save paths after fix."""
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
    samples = [
        {"kanji": "法华玄义", "reading": "ほっけげんぎ", "meaning_zh": "", "example_ja": "", "category": "buddhist", "tags_raw": ""},
        {"kanji": "阿闍梨", "reading": "あじゃり", "meaning_zh": "旧释义", "example_ja": "", "category": "buddhist", "tags_raw": ""},
        {"kanji": "食べる", "reading": "たべる", "meaning_zh": "", "example_ja": "", "category": "daily", "tags_raw": ""},
    ]
    ids: list[int] = []
    for data in samples:
        vid = save_vocab_record(db, dict(data), use_cache=True)
        v = db.get_vocabulary(vid)
        assert v
        print(
            v.kanji,
            "meaning",
            (v.meaning_zh or "")[:28],
            "| zh",
            len(v.detail_zh),
            "ja",
            len(v.detail_ja),
        )
        ids.append(vid)
    for vid in ids:
        db.delete_vocabulary(vid)
    print("save_flow OK")


if __name__ == "__main__":
    main()