from contextlib import closing
import os
import sqlite3
import threading
import time


class SyncStore:
    def __init__(self, db_path):
        self.db_path = db_path
        self.lock = threading.Lock()
        os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
        with closing(sqlite3.connect(db_path)) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sync_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    direction TEXT NOT NULL,
                    peer TEXT NOT NULL,
                    files_synced INTEGER NOT NULL,
                    bytes_net INTEGER NOT NULL,
                    bytes_reused INTEGER NOT NULL,
                    duration_ms REAL NOT NULL,
                    created_at INTEGER NOT NULL
                )
                """
            )
            conn.commit()

    def add_event(self, direction, peer, files_synced, bytes_net, bytes_reused, duration_ms):
        with self.lock, closing(sqlite3.connect(self.db_path)) as conn:
            conn.execute(
                """
                INSERT INTO sync_log (direction, peer, files_synced, bytes_net, bytes_reused, duration_ms, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (direction, peer, files_synced, bytes_net, bytes_reused, round(duration_ms, 1), int(time.time())),
            )
            conn.commit()

    def recent_events(self, limit=30):
        with closing(sqlite3.connect(self.db_path)) as conn:
            rows = conn.execute(
                "SELECT id, direction, peer, files_synced, bytes_net, bytes_reused, duration_ms, created_at FROM sync_log ORDER BY id DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [
            {
                "id": r[0],
                "direction": r[1],
                "peer": r[2],
                "files_synced": r[3],
                "bytes_net": r[4],
                "bytes_reused": r[5],
                "duration_ms": r[6],
                "created_at": r[7],
            }
            for r in rows
        ]
