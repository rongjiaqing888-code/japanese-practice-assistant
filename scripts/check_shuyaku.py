import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import sqlite3

from utils.paths import get_db_path

c = sqlite3.connect(get_db_path())
print(
    "vocab",
    c.execute(
        "SELECT id, kanji, reading, meaning_zh, length(detail_zh), length(detail_ja) "
        "FROM vocabulary WHERE kanji LIKE '%主役%'"
    ).fetchall(),
)
print(
    "cache",
    c.execute(
        "SELECT query_key, length(payload_json) FROM lookup_cache WHERE query_key LIKE '%主役%'"
    ).fetchall(),
)
c.close()