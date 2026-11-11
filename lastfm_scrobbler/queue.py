import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from .config import get_data_dir


@dataclass
class ScrobbleRecord:
    id: int
    artist: str
    title: str
    timestamp: int
    album: str
    album_artist: str
    duration: int
    created_at: float
    attempts: int
    last_error: str


class OfflineQueue:
    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or (get_data_dir() / "offline_queue.db")
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._get_connection() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS queue (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    artist TEXT NOT NULL,
                    title TEXT NOT NULL,
                    timestamp INTEGER NOT NULL,
                    album TEXT DEFAULT '',
                    album_artist TEXT DEFAULT '',
                    duration INTEGER DEFAULT 0,
                    created_at REAL NOT NULL,
                    attempts INTEGER DEFAULT 0,
                    last_error TEXT DEFAULT ''
                );
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_queue_timestamp ON queue(timestamp);"
            )
            conn.commit()

    def enqueue(
        self,
        artist: str,
        title: str,
        timestamp: int,
        album: str = "",
        album_artist: str = "",
        duration: int = 0,
    ) -> int:
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                INSERT INTO queue (artist, title, timestamp, album, album_artist, duration, created_at, attempts)
                VALUES (?, ?, ?, ?, ?, ?, ?, 0)
                """,
                (
                    artist,
                    title,
                    timestamp,
                    album or "",
                    album_artist or "",
                    int(duration or 0),
                    time.time(),
                ),
            )
            conn.commit()
            return cur.lastrowid

    def peek(self, limit: int = 50) -> List[ScrobbleRecord]:
        with self._get_connection() as conn:
            cur = conn.execute(
                """
                SELECT id, artist, title, timestamp, album, album_artist, duration, created_at, attempts, last_error
                FROM queue
                ORDER BY timestamp ASC
                LIMIT ?
                """,
                (limit,),
            )
            rows = cur.fetchall()
            return [
                ScrobbleRecord(
                    id=row["id"],
                    artist=row["artist"],
                    title=row["title"],
                    timestamp=row["timestamp"],
                    album=row["album"] or "",
                    album_artist=row["album_artist"] or "",
                    duration=row["duration"] or 0,
                    created_at=row["created_at"],
                    attempts=row["attempts"],
                    last_error=row["last_error"] or "",
                )
                for row in rows
            ]

    def remove(self, ids: List[int]) -> int:
        if not ids:
            return 0
        with self._get_connection() as conn:
            placeholders = ",".join("?" for _ in ids)
            cur = conn.execute(f"DELETE FROM queue WHERE id IN ({placeholders})", ids)
            conn.commit()
            return cur.rowcount

    def record_failure(self, rec_id: int, error_msg: str) -> None:
        with self._get_connection() as conn:
            conn.execute(
                """
                UPDATE queue
                SET attempts = attempts + 1, last_error = ?
                WHERE id = ?
                """,
                (error_msg[:255], rec_id),
            )
            conn.commit()

    def count(self) -> int:
        with self._get_connection() as conn:
            cur = conn.execute("SELECT COUNT(*) FROM queue")
            return cur.fetchone()[0]

    def clear(self) -> int:
        with self._get_connection() as conn:
            cur = conn.execute("DELETE FROM queue")
            conn.commit()
            return cur.rowcount

    def prune_expired(self, max_days: int = 14) -> int:
        """Last.fm rejects scrobbles older than 14 days."""
        cutoff = int(time.time()) - (max_days * 86400)
        with self._get_connection() as conn:
            cur = conn.execute("DELETE FROM queue WHERE timestamp < ?", (cutoff,))
            conn.commit()
            return cur.rowcount
