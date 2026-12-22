"""SQLite storage for analyses and channel monitoring."""
from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
import threading
from sponsorship import brand_names


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self._initialized = False
        self._lock = threading.Lock()

    @contextmanager
    def connection(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=15)
        db.row_factory = sqlite3.Row
        try:
            with self._lock:
                if not self._initialized:
                    db.executescript("""
                        PRAGMA journal_mode=WAL;
                        CREATE TABLE IF NOT EXISTS analyses (
                            id INTEGER PRIMARY KEY, video_id TEXT NOT NULL,
                            title TEXT NOT NULL, channel_title TEXT NOT NULL,
                            created_at TEXT NOT NULL, video_json TEXT NOT NULL,
                            result_json TEXT NOT NULL
                        );
                        CREATE INDEX IF NOT EXISTS analyses_video ON analyses(video_id, id);
                        CREATE TABLE IF NOT EXISTS channels (
                            id TEXT PRIMARY KEY, title TEXT NOT NULL, uploads TEXT NOT NULL,
                            added_at TEXT NOT NULL, last_checked TEXT, error TEXT
                        );
                        CREATE TABLE IF NOT EXISTS seen (
                            channel_id TEXT NOT NULL, video_id TEXT NOT NULL,
                            PRIMARY KEY(channel_id, video_id)
                        );
                    """)
                    self._initialized = True
            with db:
                yield db
        finally:
            db.close()

    @staticmethod
    def _analysis(row):
        if row is None:
            return None
        result = json.loads(row["result_json"])
        result["brands"] = brand_names(result.get("findings", []))
        return {"id": row["id"], "created_at": row["created_at"],
                "video": json.loads(row["video_json"]), "result": result}

    def save_analysis(self, video, result):
        with self.connection() as db:
            cursor = db.execute(
                "INSERT INTO analyses(video_id,title,channel_title,created_at,video_json,result_json) VALUES(?,?,?,?,?,?)",
                (video["id"], video["title"], video["channel_title"], now(), json.dumps(video), json.dumps(result)),
            )
            return self._analysis(db.execute("SELECT * FROM analyses WHERE id=?", (cursor.lastrowid,)).fetchone())

    def latest(self, video_id):
        with self.connection() as db:
            return self._analysis(db.execute(
                "SELECT * FROM analyses WHERE video_id=? ORDER BY id DESC LIMIT 1", (video_id,)
            ).fetchone())

    def analysis(self, ident):
        with self.connection() as db:
            return self._analysis(db.execute("SELECT * FROM analyses WHERE id=?", (ident,)).fetchone())

    def analyses(self, query="", status="", limit=100, offset=0):
        with self.connection() as db:
            rows = db.execute("SELECT * FROM analyses ORDER BY id DESC").fetchall()
        results = []
        skipped = 0
        for row in rows:
            item = self._analysis(row)
            if status == "detected" and not item["result"]["sponsorship_detected"]:
                continue
            if status == "none" and item["result"]["sponsorship_detected"]:
                continue
            haystack = " ".join([item["video"]["title"], item["video"]["channel_title"],
                                 json.dumps(item["result"]["findings"], ensure_ascii=False)])
            if query.casefold() not in haystack.casefold():
                continue
            if skipped < offset:
                skipped += 1
                continue
            results.append(item)
            if len(results) >= limit:
                break
        return results

    def add_channel(self, channel, baseline):
        with self.connection() as db:
            cursor = db.execute(
                "INSERT OR IGNORE INTO channels(id,title,uploads,added_at,last_checked) VALUES(?,?,?,?,?)",
                (channel["id"], channel["title"], channel["uploads"], now(), now()),
            )
            if cursor.rowcount:
                db.executemany("INSERT OR IGNORE INTO seen VALUES(?,?)", [(channel["id"], v) for v in baseline])
            return bool(cursor.rowcount)

    def channels(self):
        with self.connection() as db:
            return [dict(row) for row in db.execute("SELECT * FROM channels ORDER BY title")]

    def channel(self, ident):
        with self.connection() as db:
            row = db.execute("SELECT * FROM channels WHERE id=?", (ident,)).fetchone()
            return dict(row) if row else None

    def remove_channel(self, ident):
        with self.connection() as db:
            db.execute("DELETE FROM seen WHERE channel_id=?", (ident,))
            return bool(db.execute("DELETE FROM channels WHERE id=?", (ident,)).rowcount)

    def is_seen(self, channel_id, video_id):
        with self.connection() as db:
            return db.execute("SELECT 1 FROM seen WHERE channel_id=? AND video_id=?",
                              (channel_id, video_id)).fetchone() is not None

    def mark_seen(self, channel_id, video_id):
        with self.connection() as db:
            db.execute("INSERT OR IGNORE INTO seen VALUES(?,?)", (channel_id, video_id))

    def checked(self, channel_id, error=None):
        with self.connection() as db:
            db.execute("UPDATE channels SET last_checked=?, error=? WHERE id=?", (now(), error, channel_id))
