"""Debug enrich + DB on the user's app.db."""
from __future__ import annotations

import sqlite3

from api.enrich_merge import enrich_vocabulary
from database.db import Database
from utils.paths import get_db_path


def main() -> None:
    path = get_db_path()
    print("DB:", path, "exists:", path.exists())
    db = Database()
    db.initialize()

    conn = sqlite3.connect(str(path))
    cols = [r[1] for r in conn.execute("PRAGMA table_info(vocabulary)").fetchall()]
    print("detail columns:", "detail_zh" in cols, "detail_ja" in cols)
    row = conn.execute(
        "SELECT value FROM app_meta WHERE key='schema_version'"
    ).fetchone()
    print("schema_version:", row[0] if row else "?")
    for r in conn.execute(
        "SELECT id, kanji, length(meaning_zh), length(detail_zh), length(detail_ja) "
        "FROM vocabulary ORDER BY id DESC LIMIT 10"
    ):
        print("row", r)
    conn.close()

    for word in ("法华玄义", "食べる", "天台宗"):
        print("\n--- enrich", word, "---")
        r1 = enrich_vocabulary(db, word, "", use_cache=True)
        print(
            "cached",
            "zh",
            len(r1.detail_zh),
            "ja",
            len(r1.detail_ja),
            "meaning",
            (r1.meaning_zh or "")[:40],
        )
        r2 = enrich_vocabulary(db, word, "", use_cache=False)
        print(
            "fresh",
            "zh",
            len(r2.detail_zh),
            "ja",
            len(r2.detail_ja),
        )
        vid = db.add_vocabulary(word, "tmp", r2.meaning_zh or "t", "", "buddhist")
        db.update_vocabulary_enrichment(vid, detail_zh=r2.detail_zh, detail_ja=r2.detail_ja)
        v = db.get_vocabulary(vid)
        assert v
        print("readback zh", len(v.detail_zh), "ja", len(v.detail_ja))
        db.delete_vocabulary(vid)


if __name__ == "__main__":
    main()