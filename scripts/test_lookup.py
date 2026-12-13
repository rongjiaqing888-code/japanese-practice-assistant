"""Smoke-test lookup_word without Groq."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from api.word_lookup import lookup_word
from database.db import Database


def main() -> None:
    db = Database()
    db.initialize()
    for q in ("主役", "て形", "食べる"):
        r = lookup_word(q, db=db, settings=None)
        print(
            q,
            "head",
            r.get("headword"),
            "read",
            r.get("reading"),
            "zh",
            (r.get("meaning_zh") or "")[:40],
            "ex",
            len(r.get("examples") or []),
            "gram",
            bool(r.get("grammar")),
            "freq",
            r.get("freq_percent"),
        )
        assert r.get("ok")
        assert r.get("headword")
    print("lookup smoke OK")


if __name__ == "__main__":
    main()
