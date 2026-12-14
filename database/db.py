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
    detail_zh: str
    detail_ja: str
    enriched_at: str
    last_reviewed_at: str
    review_count: int
    lookup_json: str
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
        conn = sqlite3.connect(self.path, timeout=30)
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

    def update_vocabulary_enrichment(
        self,
        vocab_id: int,
        *,
        detail_zh: str = "",
        detail_ja: str = "",
        reading: Optional[str] = None,
        meaning_zh: Optional[str] = None,
        example_ja: Optional[str] = None,
        lookup_json: Optional[str] = None,
    ) -> None:
        now = self._now()
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM vocabulary WHERE id=?", (vocab_id,)).fetchone()
            if not row:
                raise ValueError("词汇不存在")
            new_reading = reading.strip() if reading is not None else row["reading"]
            new_meaning = meaning_zh.strip() if meaning_zh is not None else row["meaning_zh"]
            new_example = example_ja.strip() if example_ja is not None else row["example_ja"]
            keys = row.keys()
            new_lookup = (
                lookup_json
                if lookup_json is not None
                else (row["lookup_json"] if "lookup_json" in keys else "")
            )
            conn.execute(
                """
                UPDATE vocabulary
                SET reading=?, meaning_zh=?, example_ja=?, detail_zh=?, detail_ja=?,
                    lookup_json=?, enriched_at=?, updated_at=?
                WHERE id=?
                """,
                (
                    new_reading,
                    new_meaning,
                    new_example,
                    detail_zh.strip(),
                    detail_ja.strip(),
                    new_lookup,
                    now,
                    now,
                    vocab_id,
                ),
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

    def find_memory_lookup(self, query: str) -> Optional[tuple["Vocabulary", dict[str, Any]]]:
        """Return stored lookup payload if this query was looked up before."""
        q = query.strip()
        if not q:
            return None
        like = f"%{q}%"
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT * FROM vocabulary
                WHERE kanji=? OR reading=? OR meaning_zh LIKE ?
                   OR lookup_json LIKE ?
                ORDER BY updated_at DESC
                LIMIT 20
                """,
                (q, q, like, like),
            ).fetchall()
        for row in rows:
            vocab = self._row_to_vocab(row)
            data: dict[str, Any] = {}
            if vocab.lookup_json.strip():
                try:
                    parsed = json.loads(vocab.lookup_json)
                    if isinstance(parsed, dict):
                        data = parsed
                except json.JSONDecodeError:
                    data = {}
            if (
                vocab.kanji == q
                or vocab.reading == q
                or data.get("query") == q
                or data.get("headword") == q
            ):
                if not data:
                    data = {
                        "ok": True,
                        "kind": "grammar" if vocab.category == "grammar" else "word",
                        "headword": vocab.kanji,
                        "reading": vocab.reading,
                        "meaning_zh": vocab.meaning_zh,
                        "modules": {
                            "reading": True,
                            "meaning": bool(vocab.meaning_zh),
                            "loanword": False,
                            "frequency": False,
                            "scenes": False,
                            "examples": bool(vocab.example_ja),
                            "grammar": vocab.category == "grammar",
                        },
                        "examples": (
                            [{"ja": vocab.example_ja, "zh": "", "source": "词库"}]
                            if vocab.example_ja
                            else []
                        ),
                        "engine": "memory",
                    }
                data["ok"] = True
                data["engine"] = "memory"
                data["from_memory"] = True
                return vocab, data
        return None

    def find_vocabulary_id_by_kanji(self, kanji: str) -> Optional[int]:
        """Find one row by kanji; prefers buddhist, then daily."""
        k = kanji.strip()
        if not k:
            return None
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT id FROM vocabulary WHERE kanji=?
                ORDER BY CASE category WHEN 'buddhist' THEN 0 WHEN 'daily' THEN 1 ELSE 2 END
                LIMIT 1
                """,
                (k,),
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
        prefix = f"{q}%"
        contains = f"%{q}%"
        sql = "SELECT DISTINCT v.* FROM vocabulary v"
        params: list[Any] = []
        if tag_name:
            sql += " JOIN vocabulary_tags vt ON vt.vocab_id = v.id JOIN tags t ON t.id = vt.tag_id"
        sql += " WHERE (v.kanji LIKE ? OR v.reading LIKE ? OR v.meaning_zh LIKE ?)"
        params.extend([contains, contains, contains])
        if category in VALID_CATEGORIES:
            sql += " AND v.category=?"
            params.append(category)
        if tag_name:
            sql += " AND t.name=?"
            params.append(tag_name.strip())
        sql += """
            ORDER BY
              CASE
                WHEN v.kanji = ? OR v.reading = ? THEN 0
                WHEN v.kanji LIKE ? OR v.reading LIKE ? THEN 1
                ELSE 2
              END,
              length(v.kanji),
              v.kanji
            LIMIT ?
        """
        params.extend([q, q, prefix, prefix, int(limit)])
        with self._connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_vocab(r) for r in rows]

    def list_vocabulary_for_review(
        self,
        category: Optional[str] = None,
        limit: int = 50,
    ) -> list[Vocabulary]:
        return self.list_vocabulary_home(category=category)[:limit]

    def record_vocabulary_review(self, vocab_id: int) -> None:
        now = self._now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE vocabulary
                SET last_reviewed_at=?, review_count=review_count + 1, updated_at=?
                WHERE id=?
                """,
                (now, now, vocab_id),
            )

    def count_never_reviewed(self) -> int:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS n FROM vocabulary
                WHERE last_reviewed_at IS NULL OR TRIM(last_reviewed_at)=''
                """
            ).fetchone()
        return int(row["n"]) if row else 0

    def mark_never_reviewed_as_reviewed(self) -> int:
        """Mark never-reviewed rows as reviewed without deleting them.

        Timestamp is a few hours ago so they leave「建议复习」without flooding「刚复习」.
        """
        from datetime import datetime, timedelta

        reviewed_at = (datetime.now() - timedelta(hours=3)).isoformat(timespec="seconds")
        now = self._now()
        with self._connect() as conn:
            cur = conn.execute(
                """
                UPDATE vocabulary
                SET last_reviewed_at=?, review_count=review_count + 1, updated_at=?
                WHERE last_reviewed_at IS NULL OR TRIM(last_reviewed_at)=''
                """,
                (reviewed_at, now),
            )
            return int(cur.rowcount or 0)

    def list_vocabulary_home(
        self,
        query: str = "",
        category: Optional[str] = None,
        tag_name: Optional[str] = None,
    ) -> list[Vocabulary]:
        from utils.review_sort import home_sort_key

        items = self.search_vocabulary(query=query, category=category, tag_name=tag_name)
        return sorted(items, key=home_sort_key)

    def list_vocabulary_home_page(
        self,
        query: str = "",
        category: Optional[str] = None,
        tag_name: Optional[str] = None,
        *,
        offset: int = 0,
        limit: int = 50,
    ) -> tuple[list[Vocabulary], int]:
        items = self.list_vocabulary_home(query=query, category=category, tag_name=tag_name)
        start = max(0, int(offset))
        size = max(1, int(limit))
        return items[start : start + size], len(items)

    def mark_pack_installed(self, key: str) -> None:
        now = self._now()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE word_packs SET status='installed', installed_at=?
                WHERE key=?
                """,
                (now, key.strip()),
            )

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
            detail_zh=row["detail_zh"] if "detail_zh" in keys else "",
            detail_ja=row["detail_ja"] if "detail_ja" in keys else "",
            enriched_at=row["enriched_at"] if "enriched_at" in keys else "",
            last_reviewed_at=row["last_reviewed_at"] if "last_reviewed_at" in keys else "",
            review_count=int(row["review_count"]) if "review_count" in keys else 0,
            lookup_json=row["lookup_json"] if "lookup_json" in keys else "",
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )

    # --- Lookup cache ---

    def get_lookup_cache(self, query_key: str) -> Optional[str]:
        key = query_key.strip()
        if not key:
            return None
        with self._connect() as conn:
            row = conn.execute(
                "SELECT payload_json, fetched_at FROM lookup_cache WHERE query_key=?",
                (key,),
            ).fetchone()
        if not row:
            return None
        try:
            fetched = datetime.fromisoformat(row["fetched_at"])
            age = (datetime.now() - fetched).total_seconds()
            if age > 7 * 24 * 3600:
                return None
        except ValueError:
            pass
        return str(row["payload_json"])

    def set_lookup_cache(self, query_key: str, payload_json: str, *, ttl_sec: int = 604800) -> None:
        _ = ttl_sec
        key = query_key.strip()
        if not key:
            return
        now = self._now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO lookup_cache (query_key, payload_json, fetched_at)
                VALUES (?, ?, ?)
                ON CONFLICT(query_key) DO UPDATE SET payload_json=excluded.payload_json, fetched_at=excluded.fetched_at
                """,
                (key, payload_json, now),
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
        now = self._now()
        with self._connect() as conn:
            conn.execute("DELETE FROM vocabulary_tags WHERE vocab_id=?", (vocab_id,))
            for name in cleaned:
                conn.execute(
                    "INSERT OR IGNORE INTO tags (name, is_builtin, created_at) VALUES (?, 0, ?)",
                    (name, now),
                )
                row = conn.execute("SELECT id FROM tags WHERE name=?", (name,)).fetchone()
                conn.execute(
                    "INSERT OR IGNORE INTO vocabulary_tags (vocab_id, tag_id) VALUES (?, ?)",
                    (vocab_id, int(row["id"])),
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