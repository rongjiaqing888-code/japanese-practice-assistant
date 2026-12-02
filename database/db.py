"""SQLite persistence for vocabulary and chat history."""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Generator, Iterable, Optional

from database.constants import VALID_CATEGORIES
from database.migrate import run_migrations
from database.seed_data import SEED_VOCABULARY
from utils.paths import get_db_path
from utils.tag_classifier import suggest_tags


@dataclass
class Vocabulary:
    id: int
    kanji: str
    reading: str
    meaning_zh: str
    example_ja: str
    category: str
    pack_key: str
    notes: str
    created_at: str
    updated_at: str


@dataclass
class ChatSession:
    id: int
    title: str
    scene: str
    created_at: str
    updated_at: str


@dataclass
class ChatMessage:
    id: int
    session_id: int
    role: str
    content: str
    created_at: str


class Database:
    def __init__(self, path: Optional[str] = None) -> None:
        self.path = path or str(get_db_path())

    @contextmanager
    def _connect(self) -> Generator[sqlite3.Connection, None, None]:
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS vocabulary (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    kanji TEXT NOT NULL,
                    reading TEXT NOT NULL,
                    meaning_zh TEXT NOT NULL,
                    example_ja TEXT NOT NULL DEFAULT '',
                    category TEXT NOT NULL CHECK(category IN ('daily', 'buddhist')),
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_vocab_category ON vocabulary(category);
                CREATE INDEX IF NOT EXISTS idx_vocab_kanji ON vocabulary(kanji);

                CREATE TABLE IF NOT EXISTS chat_sessions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    scene TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chat_messages (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    session_id INTEGER NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS idx_chat_msg_session ON chat_messages(session_id);
                """
            )
            run_migrations(conn)
            self._merge_seed_vocabulary(conn)
            self._backfill_tags_for_untagged(conn)

    def _merge_seed_vocabulary(self, conn: sqlite3.Connection) -> None:
        """Insert default seed entries when missing; does not overwrite existing rows."""
        now = self._now()
        for item in SEED_VOCABULARY:
            exists = conn.execute(
                "SELECT id FROM vocabulary WHERE kanji=? AND category=?",
                (item["kanji"], item["category"]),
            ).fetchone()
            if exists:
                continue
            cur = conn.execute(
                """
                INSERT INTO vocabulary (kanji, reading, meaning_zh, example_ja, category,
                    pack_key, notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 'core', '', ?, ?)
                """,
                (
                    item["kanji"],
                    item["reading"],
                    item["meaning_zh"],
                    item["example_ja"],
                    item["category"],
                    now,
                    now,
                ),
            )
            vid = int(cur.lastrowid)
            self._apply_auto_tags(
                conn,
                vid,
                item["kanji"],
                item["reading"],
                item["meaning_zh"],
                item["category"],
            )

    def _backfill_tags_for_untagged(self, conn: sqlite3.Connection) -> None:
        rows = conn.execute(
            """
            SELECT v.id, v.kanji, v.reading, v.meaning_zh, v.category FROM vocabulary v
            LEFT JOIN vocabulary_tags vt ON vt.vocab_id = v.id
            GROUP BY v.id HAVING COUNT(vt.tag_id) = 0
            """
        ).fetchall()
        for r in rows:
            self._apply_auto_tags(
                conn,
                int(r["id"]),
                r["kanji"],
                r["reading"],
                r["meaning_zh"],
                r["category"],
            )

    @staticmethod
    def _now() -> str:
        return datetime.now().isoformat(timespec="seconds")

    # --- Vocabulary ---

    @staticmethod
    def _validate_category(category: str) -> None:
        if category not in VALID_CATEGORIES:
            raise ValueError("category 必须是 daily、buddhist 或 grammar")

    def add_vocabulary(
        self,
        kanji: str,
        reading: str,
        meaning_zh: str,
        example_ja: str,
        category: str,
    ) -> int:
        self._validate_category(category)
        now = self._now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO vocabulary (kanji, reading, meaning_zh, example_ja, category,
                    pack_key, notes, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, 'core', '', ?, ?)
                """,
                (kanji.strip(), reading.strip(), meaning_zh.strip(), example_ja.strip(), category, now, now),
            )
            vid = int(cur.lastrowid)
            self._apply_auto_tags(
                conn, vid, kanji.strip(), reading.strip(), meaning_zh.strip(), category
            )
            return vid

    def update_vocabulary(
        self,
        vocab_id: int,
        kanji: str,
        reading: str,
        meaning_zh: str,
        example_ja: str,
        category: str,
    ) -> None:
        self._validate_category(category)
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE vocabulary
                SET kanji=?, reading=?, meaning_zh=?, example_ja=?, category=?, updated_at=?
                WHERE id=?
                """,
                (
                    kanji.strip(),
                    reading.strip(),
                    meaning_zh.strip(),
                    example_ja.strip(),
                    category,
                    self._now(),
                    vocab_id,
                ),
            )
            self._apply_auto_tags(
                conn, vocab_id, kanji.strip(), reading.strip(), meaning_zh.strip(), category
            )

    def delete_vocabulary(self, vocab_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM vocabulary WHERE id=?", (vocab_id,))

    def get_vocabulary(self, vocab_id: int) -> Optional[Vocabulary]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM vocabulary WHERE id=?", (vocab_id,)).fetchone()
        return self._row_to_vocab(row) if row else None

    def find_vocabulary_id(self, kanji: str, category: str) -> Optional[int]:
        """Find existing row by kanji + category (for import overwrite)."""
        self._validate_category(category)
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id FROM vocabulary WHERE kanji=? AND category=?",
                (kanji.strip(), category),
            ).fetchone()
        return int(row["id"]) if row else None

    def search_vocabulary(
        self,
        query: str = "",
        category: Optional[str] = None,
        tag_name: Optional[str] = None,
    ) -> list[Vocabulary]:
        sql = "SELECT DISTINCT v.* FROM vocabulary v"
        params: list[Any] = []
        if tag_name:
            sql += " JOIN vocabulary_tags vt ON vt.vocab_id = v.id JOIN tags t ON t.id = vt.tag_id"
        sql += " WHERE 1=1"
        q = query.strip()
        if q:
            sql += " AND (v.kanji LIKE ? OR v.reading LIKE ? OR v.meaning_zh LIKE ? OR v.example_ja LIKE ?)"
            like = f"%{q}%"
            params.extend([like, like, like, like])
        if category in VALID_CATEGORIES:
            sql += " AND v.category=?"
            params.append(category)
        if tag_name:
            sql += " AND t.name=?"
            params.append(tag_name.strip())
        sql += " ORDER BY v.category DESC, v.kanji ASC"
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_vocab(r) for r in rows]

    def suggest_vocabulary(
        self,
        query: str,
        *,
        category: Optional[str] = None,
        tag_name: Optional[str] = None,
        limit: int = 12,
    ) -> list[Vocabulary]:
        q = query.strip()
        if not q:
            return []
        items = self.search_vocabulary(query=q, category=category, tag_name=tag_name)
        prefix: list[Vocabulary] = []
        other: list[Vocabulary] = []
        for v in items:
            if v.kanji.startswith(q) or v.reading.startswith(q) or v.meaning_zh.startswith(q):
                prefix.append(v)
            else:
                other.append(v)
        ranked = prefix + other
        return ranked[:limit]

    def list_vocabulary_for_review(
        self,
        category: Optional[str] = None,
        limit: int = 50,
    ) -> list[Vocabulary]:
        sql = "SELECT * FROM vocabulary WHERE 1=1"
        params: list[Any] = []
        if category in VALID_CATEGORIES:
            sql += " AND category=?"
            params.append(category)
        sql += " ORDER BY RANDOM() LIMIT ?"
        params.append(limit)
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_vocab(r) for r in rows]

    def vocabulary_summary_text(self, limit: int = 200) -> str:
        """Compact list for AI context."""
        items = self.search_vocabulary()[:limit]
        lines = []
        for v in items:
            lines.append(f"id={v.id} [{v.category}] {v.kanji}（{v.reading}）— {v.meaning_zh}")
        return "\n".join(lines)

    @staticmethod
    def _row_to_vocab(row: sqlite3.Row) -> Vocabulary:
        keys = row.keys()
        return Vocabulary(
            id=row["id"],
            kanji=row["kanji"],
            reading=row["reading"],
            meaning_zh=row["meaning_zh"],
            example_ja=row["example_ja"],
            category=row["category"],
            pack_key=row["pack_key"] if "pack_key" in keys else "core",
            notes=row["notes"] if "notes" in keys else "",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    # --- Tags ---

    def list_tags(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, is_builtin FROM tags ORDER BY is_builtin DESC, name ASC"
            ).fetchall()
        return [dict(r) for r in rows]

    def ensure_tag(self, name: str, *, builtin: bool = False) -> int:
        n = name.strip()
        if not n:
            raise ValueError("标签名不能为空")
        now = self._now()
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO tags (name, is_builtin, created_at) VALUES (?, ?, ?)",
                (n, 1 if builtin else 0, now),
            )
            row = conn.execute("SELECT id FROM tags WHERE name=?", (n,)).fetchone()
        return int(row["id"])

    def get_vocab_tag_names(self, vocab_id: int) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT t.name FROM tags t
                JOIN vocabulary_tags vt ON vt.tag_id = t.id
                WHERE vt.vocab_id=? ORDER BY t.name
                """,
                (vocab_id,),
            ).fetchall()
        return [r["name"] for r in rows]

    def set_vocab_tags(self, vocab_id: int, tag_names: list[str]) -> None:
        cleaned = [t.strip() for t in tag_names if t.strip()]
        with self._connect() as conn:
            conn.execute("DELETE FROM vocabulary_tags WHERE vocab_id=?", (vocab_id,))
            for name in cleaned:
                tag_id = self.ensure_tag(name)
                conn.execute(
                    "INSERT OR IGNORE INTO vocabulary_tags (vocab_id, tag_id) VALUES (?, ?)",
                    (vocab_id, tag_id),
                )

    def _apply_auto_tags(
        self,
        conn: sqlite3.Connection,
        vocab_id: int,
        kanji: str,
        reading: str,
        meaning_zh: str,
        category: str,
    ) -> None:
        for name in suggest_tags(kanji, reading, meaning_zh, category):
            conn.execute(
                "INSERT OR IGNORE INTO tags (name, is_builtin, created_at) VALUES (?, 1, ?)",
                (name, self._now()),
            )
            row = conn.execute("SELECT id FROM tags WHERE name=?", (name,)).fetchone()
            if row:
                conn.execute(
                    "INSERT OR IGNORE INTO vocabulary_tags (vocab_id, tag_id) VALUES (?, ?)",
                    (vocab_id, int(row["id"])),
                )

    def lookup_buddhist_dictionary(self, query: str, limit: int = 10) -> list[dict[str, str]]:
        q = query.strip()
        like = f"%{q}%"
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT term, reading, meaning_zh, buddhist_note
                FROM buddhist_dictionary
                WHERE term LIKE ? OR reading LIKE ? OR meaning_zh LIKE ? OR buddhist_note LIKE ?
                ORDER BY
                    CASE
                        WHEN term=? OR reading=? THEN 0
                        WHEN term LIKE ? OR reading LIKE ? THEN 1
                        ELSE 2
                    END,
                    term ASC
                LIMIT ?
                """,
                (like, like, like, like, q, q, f"{q}%", f"{q}%", limit),
            ).fetchall()
        return [dict(r) for r in rows]

    def list_word_packs(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT key, name_zh, description, status, installed_at FROM word_packs ORDER BY key"
            ).fetchall()
        return [dict(r) for r in rows]

    # --- Chat ---

    def create_chat_session(self, title: str, scene: str) -> int:
        now = self._now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO chat_sessions (title, scene, created_at, updated_at)
                VALUES (?, ?, ?, ?)
                """,
                (title, scene, now, now),
            )
            return int(cur.lastrowid)

    def add_chat_message(self, session_id: int, role: str, content: str) -> int:
        now = self._now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                INSERT INTO chat_messages (session_id, role, content, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (session_id, role, content, now),
            )
            conn.execute(
                "UPDATE chat_sessions SET updated_at=? WHERE id=?",
                (now, session_id),
            )
            return int(cur.lastrowid)

    def get_chat_messages(self, session_id: int) -> list[ChatMessage]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM chat_messages WHERE session_id=? ORDER BY id ASC",
                (session_id,),
            ).fetchall()
        return [
            ChatMessage(
                id=r["id"],
                session_id=r["session_id"],
                role=r["role"],
                content=r["content"],
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def list_chat_sessions(self, limit: int = 50) -> list[ChatSession]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM chat_sessions ORDER BY updated_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            ChatSession(
                id=r["id"],
                title=r["title"],
                scene=r["scene"],
                created_at=r["created_at"],
                updated_at=r["updated_at"],
            )
            for r in rows
        ]

    def export_session_json(self, session_id: int) -> str:
        session_row = None
        with self._connect() as conn:
            session_row = conn.execute(
                "SELECT * FROM chat_sessions WHERE id=?", (session_id,)
            ).fetchone()
        if not session_row:
            raise ValueError("会话不存在")
        messages = self.get_chat_messages(session_id)
        data = {
            "session": dict(session_row),
            "messages": [
                {"role": m.role, "content": m.content, "created_at": m.created_at}
                for m in messages
            ],
        }
        return json.dumps(data, ensure_ascii=False, indent=2)