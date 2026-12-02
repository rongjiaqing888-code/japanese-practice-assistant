"""Tests for offline vocabulary import parser."""

from __future__ import annotations

import tempfile
import unittest

from database.db import Database
from utils.vocab_import import parse_vocab_bulk_text
from utils.vocab_import_apply import apply_vocab_import


SAMPLE = """帮我把这些词存入对应词库：
日常词库：創立、そうりつ、创立。学科、がっか、学科。
佛教词库：籠山、ろうざん、笼山。堂入り、どういり。"""


class TestVocabImport(unittest.TestCase):
    def test_parse_sections(self) -> None:
        r = parse_vocab_bulk_text(SAMPLE)
        self.assertEqual(len(r.entries), 4)
        daily = [e for e in r.entries if e.category == "daily"]
        buddhist = [e for e in r.entries if e.category == "buddhist"]
        self.assertEqual(len(daily), 2)
        self.assertEqual(len(buddhist), 2)
        self.assertEqual(daily[0].kanji, "創立")
        self.assertEqual(daily[0].reading, "そうりつ")
        self.assertEqual(daily[0].meaning_zh, "创立")
        self.assertEqual(buddhist[-1].reading, "どういり")
        self.assertEqual(buddhist[-1].meaning_zh, "")

    def test_overwrite(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
            path = f.name
        db = Database(path)
        db.initialize()
        with db._connect() as conn:
            conn.execute("DELETE FROM vocabulary")
        report1, _, _ = apply_vocab_import(db, SAMPLE)
        self.assertEqual(report1.added, 4)
        report2, _, _ = apply_vocab_import(
            db,
            "日常词库：創立、そうりつ、创办。",
        )
        self.assertEqual(report2.updated, 1)
        self.assertEqual(report2.added, 0)
        v = db.search_vocabulary(query="創立", category="daily")[0]
        self.assertEqual(v.meaning_zh, "创办")


if __name__ == "__main__":
    unittest.main()