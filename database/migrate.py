"""SQLite schema migrations."""

from __future__ import annotations

import sqlite3

from database.buddhist_dictionary import BUDDHIST_DICTIONARY
from database.constants import BUILTIN_TAGS


def _get_schema_version(conn: sqlite3.Connection) -> int:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS app_meta (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """
    )
    row = conn.execute(
        "SELECT value FROM app_meta WHERE key='schema_version'"
    ).fetchone()
    if not row:
        return 0
    return int(row["value"])


def _set_schema_version(conn: sqlite3.Connection, version: int) -> None:
    conn.execute(
        """
        INSERT INTO app_meta (key, value) VALUES ('schema_version', ?)
        ON CONFLICT(key) DO UPDATE SET value=excluded.value
        """,
        (str(version),),
    )


def run_migrations(conn: sqlite3.Connection) -> None:
    version = _get_schema_version(conn)
    if version < 2:
        _migrate_to_v2(conn)
        version = 2
        _set_schema_version(conn, 2)
    if version < 3:
        _migrate_to_v3(conn)
        version = 3
        _set_schema_version(conn, 3)
    if version < 4:
        _migrate_to_v4(conn)
        version = 4
        _set_schema_version(conn, 4)
    if version < 5:
        _migrate_to_v5(conn)
        version = 5
        _set_schema_version(conn, 5)
    if version < 6:
        _migrate_to_v6(conn)
        _set_schema_version(conn, 6)


def _migrate_to_v2(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS tags (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL UNIQUE,
            is_builtin INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS vocabulary_tags (
            vocab_id INTEGER NOT NULL,
            tag_id INTEGER NOT NULL,
            PRIMARY KEY (vocab_id, tag_id),
            FOREIGN KEY (vocab_id) REFERENCES vocabulary(id) ON DELETE CASCADE,
            FOREIGN KEY (tag_id) REFERENCES tags(id) ON DELETE CASCADE
        );

        CREATE TABLE IF NOT EXISTS word_packs (
            key TEXT PRIMARY KEY,
            name_zh TEXT NOT NULL,
            description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'planned',
            installed_at TEXT
        );

        CREATE TABLE IF NOT EXISTS buddhist_dictionary (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            term TEXT NOT NULL,
            reading TEXT NOT NULL,
            meaning_zh TEXT NOT NULL,
            buddhist_note TEXT NOT NULL DEFAULT '',
            UNIQUE(term, reading)
        );
        CREATE INDEX IF NOT EXISTS idx_dict_term ON buddhist_dictionary(term);
        CREATE INDEX IF NOT EXISTS idx_dict_reading ON buddhist_dictionary(reading);
        """
    )

    cols = {r[1] for r in conn.execute("PRAGMA table_info(vocabulary)").fetchall()}
    if "pack_key" not in cols:
        conn.execute("ALTER TABLE vocabulary ADD COLUMN pack_key TEXT NOT NULL DEFAULT 'core'")
    if "notes" not in cols:
        conn.execute("ALTER TABLE vocabulary ADD COLUMN notes TEXT NOT NULL DEFAULT ''")

    # Drop legacy CHECK constraint by table copy (SQLite).
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='vocabulary'"
    ).fetchone()
    if row and "CHECK" in (row[0] or ""):
        conn.executescript(
            """
            CREATE TABLE vocabulary_mig (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                kanji TEXT NOT NULL,
                reading TEXT NOT NULL,
                meaning_zh TEXT NOT NULL,
                example_ja TEXT NOT NULL DEFAULT '',
                category TEXT NOT NULL,
                pack_key TEXT NOT NULL DEFAULT 'core',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            INSERT INTO vocabulary_mig (id, kanji, reading, meaning_zh, example_ja, category,
                pack_key, notes, created_at, updated_at)
            SELECT id, kanji, reading, meaning_zh, example_ja, category,
                COALESCE(pack_key, 'core'), COALESCE(notes, ''), created_at, updated_at
            FROM vocabulary;
            DROP TABLE vocabulary;
            ALTER TABLE vocabulary_mig RENAME TO vocabulary;
            CREATE INDEX IF NOT EXISTS idx_vocab_category ON vocabulary(category);
            CREATE INDEX IF NOT EXISTS idx_vocab_kanji ON vocabulary(kanji);
            """
        )

    now = __import__("datetime").datetime.now().isoformat(timespec="seconds")
    for name in BUILTIN_TAGS:
        conn.execute(
            "INSERT OR IGNORE INTO tags (name, is_builtin, created_at) VALUES (?, 1, ?)",
            (name, now),
        )

    for entry in BUDDHIST_DICTIONARY:
        conn.execute(
            """
            INSERT OR IGNORE INTO buddhist_dictionary (term, reading, meaning_zh, buddhist_note)
            VALUES (?, ?, ?, ?)
            """,
            (entry["term"], entry["reading"], entry["meaning_zh"], entry["buddhist_note"]),
        )

    conn.execute(
        """
        INSERT OR IGNORE INTO word_packs (key, name_zh, description, status, installed_at)
        VALUES ('core', '核心词库', '内置基础词条', 'installed', ?)
        """,
        (now,),
    )
    conn.execute(
        """
        INSERT OR IGNORE INTO word_packs (key, name_zh, description, status)
        VALUES ('buddhist_dict', '佛教用语辞书', '离线查词扩充', 'installed')
        """
    )

    from database.packs.manifest import WORD_PACKS

    for pack in WORD_PACKS:
        conn.execute(
            """
            INSERT OR IGNORE INTO word_packs (key, name_zh, description, status)
            VALUES (?, ?, ?, ?)
            """,
            (pack.key, pack.name_zh, pack.description, pack.status),
        )


def _migrate_to_v3(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(vocabulary)").fetchall()}
    if "detail_zh" not in cols:
        conn.execute("ALTER TABLE vocabulary ADD COLUMN detail_zh TEXT NOT NULL DEFAULT ''")
    if "detail_ja" not in cols:
        conn.execute("ALTER TABLE vocabulary ADD COLUMN detail_ja TEXT NOT NULL DEFAULT ''")
    if "enriched_at" not in cols:
        conn.execute("ALTER TABLE vocabulary ADD COLUMN enriched_at TEXT NOT NULL DEFAULT ''")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS lookup_cache (
            query_key TEXT PRIMARY KEY,
            payload_json TEXT NOT NULL,
            fetched_at TEXT NOT NULL
        )
        """
    )


def _migrate_to_v4(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(vocabulary)").fetchall()}
    if "last_reviewed_at" not in cols:
        conn.execute(
            "ALTER TABLE vocabulary ADD COLUMN last_reviewed_at TEXT NOT NULL DEFAULT ''"
        )
    if "review_count" not in cols:
        conn.execute(
            "ALTER TABLE vocabulary ADD COLUMN review_count INTEGER NOT NULL DEFAULT 0"
        )


def _migrate_to_v5(conn: sqlite3.Connection) -> None:
    for item in BUDDHIST_DICTIONARY:
        conn.execute(
            """
            INSERT OR IGNORE INTO buddhist_dictionary (term, reading, meaning_zh, buddhist_note)
            VALUES (?, ?, ?, ?)
            """,
            (
                item["term"],
                item["reading"],
                item["meaning_zh"],
                item["buddhist_note"],
            ),
        )


def _migrate_to_v6(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(vocabulary)").fetchall()}
    if "lookup_json" not in cols:
        conn.execute("ALTER TABLE vocabulary ADD COLUMN lookup_json TEXT NOT NULL DEFAULT ''")