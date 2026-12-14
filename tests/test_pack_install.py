"""Install pack from a local zip with entries.jsonl."""

from __future__ import annotations

import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from database.db import Database
from utils.pack_install import install_pack_from_zip


class TestPackInstall(unittest.TestCase):
    def test_jsonl_zip(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            db = Database(str(Path(td) / "t.db"))
            db.initialize()
            with db._connect() as conn:
                conn.execute("DELETE FROM vocabulary")
            zpath = Path(td) / "p.zip"
            with zipfile.ZipFile(zpath, "w") as zf:
                line = json.dumps(
                    {
                        "kanji": "東京",
                        "reading": "とうきょう",
                        "meaning_zh": "东京",
                        "category": "daily",
                        "lookup_json": {"ok": True, "meaning_zh": "东京", "modules": {"meaning": True}},
                    },
                    ensure_ascii=False,
                )
                zf.writestr("entries.jsonl", line + "\n")
            msg = install_pack_from_zip(db, "jp_places_common", zpath)
            self.assertIn("新增 1", msg)
            items = db.search_vocabulary()
            self.assertTrue(any(v.kanji == "東京" for v in items))
