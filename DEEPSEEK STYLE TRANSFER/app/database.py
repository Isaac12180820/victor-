from __future__ import annotations

import json
import hashlib
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any


class HistoryRepository:
    def __init__(self, database_path: Path, retention_days: int = 30) -> None:
        self.database_path = database_path
        self.retention_days = retention_days

    def _connect(self) -> sqlite3.Connection:
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.database_path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize(self) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS rewrite_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    article_to_rewrite TEXT NOT NULL,
                    style_reference_text TEXT NOT NULL,
                    author_context TEXT NOT NULL DEFAULT '',
                    workspace_mode TEXT NOT NULL DEFAULT 'zh',
                    processing_mode TEXT NOT NULL DEFAULT 'standard',
                    output_language TEXT NOT NULL DEFAULT 'auto',
                    temperature INTEGER NOT NULL,
                    error_injection INTEGER NOT NULL,
                    grammar_swapping INTEGER NOT NULL,
                    logic_humanization INTEGER NOT NULL DEFAULT 0,
                    noun_humanization INTEGER NOT NULL DEFAULT 0,
                    style_profile TEXT NOT NULL,
                    rewritten_article TEXT NOT NULL,
                    style_consistency_report TEXT NOT NULL,
                    warnings TEXT NOT NULL,
                    operation_logs TEXT NOT NULL DEFAULT '[]',
                    quality_metrics TEXT NOT NULL DEFAULT '{}'
                )
                """
            )
            existing_columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(rewrite_history)")
            }
            migrations = {
                "logic_humanization": "INTEGER NOT NULL DEFAULT 0",
                "noun_humanization": "INTEGER NOT NULL DEFAULT 0",
                "operation_logs": "TEXT NOT NULL DEFAULT '[]'",
                "author_context": "TEXT NOT NULL DEFAULT ''",
                "quality_metrics": "TEXT NOT NULL DEFAULT '{}'",
                "output_language": "TEXT NOT NULL DEFAULT 'auto'",
                "workspace_mode": "TEXT NOT NULL DEFAULT 'zh'",
                "processing_mode": "TEXT NOT NULL DEFAULT 'standard'",
            }
            for column, definition in migrations.items():
                if column not in existing_columns:
                    connection.execute(
                        f"ALTER TABLE rewrite_history ADD COLUMN {column} {definition}"
                    )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS style_profile_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    last_used_at TEXT NOT NULL,
                    workspace_mode TEXT NOT NULL,
                    reference_hash TEXT NOT NULL,
                    style_reference_text TEXT NOT NULL,
                    style_profile TEXT NOT NULL,
                    use_count INTEGER NOT NULL DEFAULT 0,
                    UNIQUE (workspace_mode, reference_hash)
                )
                """
            )
            legacy_profiles = connection.execute(
                """
                SELECT created_at, workspace_mode, style_reference_text, style_profile
                FROM rewrite_history
                ORDER BY created_at DESC
                """
            ).fetchall()
            for row in legacy_profiles:
                reference_text = row["style_reference_text"]
                reference_hash = self._reference_hash(reference_text)
                connection.execute(
                    """
                    INSERT INTO style_profile_history (
                        created_at, updated_at, last_used_at, workspace_mode,
                        reference_hash, style_reference_text, style_profile, use_count
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                    ON CONFLICT(workspace_mode, reference_hash) DO NOTHING
                    """,
                    (
                        row["created_at"],
                        row["created_at"],
                        row["created_at"],
                        row["workspace_mode"],
                        reference_hash,
                        reference_text,
                        row["style_profile"],
                    ),
                )
        self.cleanup_expired()

    @staticmethod
    def _reference_hash(style_reference_text: str) -> str:
        return hashlib.sha256(style_reference_text.encode("utf-8")).hexdigest()

    def cleanup_expired(self, now: datetime | None = None) -> int:
        current = now or datetime.now(timezone.utc)
        cutoff = (current - timedelta(days=self.retention_days)).isoformat()
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM rewrite_history WHERE created_at < ?", (cutoff,)
            )
            rewrite_count = cursor.rowcount
            profile_cursor = connection.execute(
                "DELETE FROM style_profile_history WHERE last_used_at < ?", (cutoff,)
            )
            return rewrite_count + profile_cursor.rowcount

    def save_style_profile(
        self,
        style_reference_text: str,
        workspace_mode: str,
        style_profile: dict[str, Any],
        *,
        now: datetime | None = None,
    ) -> int:
        timestamp = (now or datetime.now(timezone.utc)).isoformat()
        reference_hash = self._reference_hash(style_reference_text)
        encoded_profile = json.dumps(style_profile, ensure_ascii=False)
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO style_profile_history (
                    created_at, updated_at, last_used_at, workspace_mode,
                    reference_hash, style_reference_text, style_profile, use_count
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 1)
                ON CONFLICT(workspace_mode, reference_hash) DO UPDATE SET
                    updated_at = excluded.updated_at,
                    last_used_at = excluded.last_used_at,
                    style_reference_text = excluded.style_reference_text,
                    style_profile = excluded.style_profile,
                    use_count = style_profile_history.use_count + 1
                """,
                (
                    timestamp,
                    timestamp,
                    timestamp,
                    workspace_mode,
                    reference_hash,
                    style_reference_text,
                    encoded_profile,
                ),
            )
            row = connection.execute(
                """
                SELECT id FROM style_profile_history
                WHERE workspace_mode = ? AND reference_hash = ?
                """,
                (workspace_mode, reference_hash),
            ).fetchone()
        return int(row["id"])

    @staticmethod
    def _decode_style_profile(row: sqlite3.Row) -> dict[str, Any] | None:
        item = dict(row)
        try:
            profile = json.loads(item["style_profile"])
        except (TypeError, json.JSONDecodeError):
            return None
        if not isinstance(profile, dict):
            return None
        item["style_profile"] = profile
        return item

    def list_style_profiles(
        self, workspace_mode: str | None = None, limit: int = 100
    ) -> list[dict[str, Any]]:
        self.cleanup_expired()
        query = """
            SELECT id, created_at, updated_at, last_used_at, workspace_mode,
                   style_reference_text, use_count
            FROM style_profile_history
        """
        parameters: tuple[Any, ...]
        if workspace_mode is None:
            query += " ORDER BY last_used_at DESC LIMIT ?"
            parameters = (limit,)
        else:
            query += " WHERE workspace_mode = ? ORDER BY last_used_at DESC LIMIT ?"
            parameters = (workspace_mode, limit)
        with self._connect() as connection:
            rows = connection.execute(query, parameters).fetchall()
        return [
            {
                "id": row["id"],
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "last_used_at": row["last_used_at"],
                "workspace_mode": row["workspace_mode"],
                "reference_preview": row["style_reference_text"][:120],
                "use_count": row["use_count"],
            }
            for row in rows
        ]

    def get_style_profile(
        self,
        profile_id: int,
        workspace_mode: str | None = None,
        *,
        mark_used: bool = False,
    ) -> dict[str, Any] | None:
        self.cleanup_expired()
        with self._connect() as connection:
            if workspace_mode is None:
                row = connection.execute(
                    "SELECT * FROM style_profile_history WHERE id = ?", (profile_id,)
                ).fetchone()
            else:
                row = connection.execute(
                    """
                    SELECT * FROM style_profile_history
                    WHERE id = ? AND workspace_mode = ?
                    """,
                    (profile_id, workspace_mode),
                ).fetchone()
            if row is None:
                return None
            if mark_used:
                timestamp = datetime.now(timezone.utc).isoformat()
                connection.execute(
                    """
                    UPDATE style_profile_history
                    SET last_used_at = ?, use_count = use_count + 1
                    WHERE id = ?
                    """,
                    (timestamp, profile_id),
                )
        return self._decode_style_profile(row)

    def delete_style_profile(self, profile_id: int) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM style_profile_history WHERE id = ?", (profile_id,)
            )
            return cursor.rowcount > 0

    def delete_all_style_profiles(self) -> int:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM style_profile_history")
            return cursor.rowcount

    def create(
        self,
        *,
        article_to_rewrite: str,
        style_reference_text: str,
        author_context: str,
        workspace_mode: str,
        processing_mode: str,
        output_language: str,
        temperature: int,
        error_injection: int,
        grammar_swapping: int,
        logic_humanization: int,
        noun_humanization: int,
        style_profile: dict[str, Any],
        rewritten_article: str,
        style_consistency_report: list[str],
        warnings: list[str],
        operation_logs: list[dict[str, Any]],
        quality_metrics: dict[str, Any],
    ) -> int:
        created_at = datetime.now(timezone.utc).isoformat()
        # 歷史記錄只保存最終文章，移除所有中途稿以節省儲存空間
        safe_logs: list[dict[str, Any]] = []
        for entry in operation_logs:
            entry_copy = dict(entry)
            entry_copy.pop("intermediate_article", None)
            entry_copy.pop("intermediate_article_preview", None)
            safe_logs.append(entry_copy)
        with self._connect() as connection:
            cursor = connection.execute(
                """
                INSERT INTO rewrite_history (
                    created_at, article_to_rewrite, style_reference_text, author_context,
                    workspace_mode, processing_mode, output_language,
                    temperature, error_injection, grammar_swapping,
                    logic_humanization, noun_humanization,
                    style_profile, rewritten_article,
                    style_consistency_report, warnings, operation_logs, quality_metrics
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    created_at,
                    article_to_rewrite,
                    style_reference_text,
                    author_context,
                    workspace_mode,
                    processing_mode,
                    output_language,
                    temperature,
                    error_injection,
                    grammar_swapping,
                    logic_humanization,
                    noun_humanization,
                    json.dumps(style_profile, ensure_ascii=False),
                    rewritten_article,
                    json.dumps(style_consistency_report, ensure_ascii=False),
                    json.dumps(warnings, ensure_ascii=False),
                    json.dumps(safe_logs, ensure_ascii=False),
                    json.dumps(quality_metrics, ensure_ascii=False),
                ),
            )
            return int(cursor.lastrowid)

    @staticmethod
    def _decode(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        for key in (
            "style_profile",
            "style_consistency_report",
            "warnings",
            "operation_logs",
            "quality_metrics",
        ):
            item[key] = json.loads(item[key])
        item["parameters"] = {
            "workspace_mode": item.pop("workspace_mode"),
            "processing_mode": item.pop("processing_mode"),
            "output_language": item.pop("output_language"),
            "temperature": item.pop("temperature"),
            "error_injection": item.pop("error_injection"),
            "grammar_swapping": item.pop("grammar_swapping"),
            "logic_humanization": item.pop("logic_humanization"),
            "noun_humanization": item.pop("noun_humanization"),
        }
        return item

    def list(self, limit: int = 100) -> list[dict[str, Any]]:
        self.cleanup_expired()
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT id, created_at, article_to_rewrite,
                       temperature, error_injection, grammar_swapping,
                       logic_humanization, noun_humanization, workspace_mode,
                       processing_mode,
                       output_language
                FROM rewrite_history ORDER BY created_at DESC LIMIT ?
                """,
                (limit,),
            ).fetchall()
        return [
            {
                "id": row["id"],
                "created_at": row["created_at"],
                "article_preview": row["article_to_rewrite"][:120],
                "parameters": {
                    "workspace_mode": row["workspace_mode"],
                    "processing_mode": row["processing_mode"],
                    "output_language": row["output_language"],
                    "temperature": row["temperature"],
                    "error_injection": row["error_injection"],
                    "grammar_swapping": row["grammar_swapping"],
                    "logic_humanization": row["logic_humanization"],
                    "noun_humanization": row["noun_humanization"],
                },
            }
            for row in rows
        ]

    def get(self, record_id: int) -> dict[str, Any] | None:
        self.cleanup_expired()
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM rewrite_history WHERE id = ?", (record_id,)
            ).fetchone()
        return self._decode(row) if row else None

    def find_style_profile(
        self, style_reference_text: str, workspace_mode: str
    ) -> dict[str, Any] | None:
        self.cleanup_expired()
        reference_hash = self._reference_hash(style_reference_text)
        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT id, style_profile FROM style_profile_history
                WHERE reference_hash = ? AND style_reference_text = ?
                      AND workspace_mode = ?
                ORDER BY last_used_at DESC LIMIT 1
                """,
                (reference_hash, style_reference_text, workspace_mode),
            ).fetchone()
            if row is not None:
                connection.execute(
                    """
                    UPDATE style_profile_history
                    SET last_used_at = ?, use_count = use_count + 1
                    WHERE id = ?
                    """,
                    (datetime.now(timezone.utc).isoformat(), row["id"]),
                )
            else:
                row = connection.execute(
                    """
                    SELECT style_profile FROM rewrite_history
                    WHERE style_reference_text = ? AND workspace_mode = ?
                    ORDER BY created_at DESC LIMIT 1
                    """,
                    (style_reference_text, workspace_mode),
                ).fetchone()
        if row is None:
            return None
        try:
            profile = json.loads(row["style_profile"])
        except (TypeError, json.JSONDecodeError):
            return None
        if not isinstance(profile, dict):
            return None
        if "id" not in row.keys():
            self.save_style_profile(style_reference_text, workspace_mode, profile)
        return profile

    def delete(self, record_id: int) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM rewrite_history WHERE id = ?", (record_id,)
            )
            return cursor.rowcount > 0

    def delete_all(self) -> int:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM rewrite_history")
            return cursor.rowcount
