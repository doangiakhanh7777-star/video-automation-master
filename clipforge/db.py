"""SQLite siêu nhẹ (WAL, tự dọn): cache cảnh, log, danh mục sản phẩm, sổ video đã xuất (nhận diện)."""
import json
import sqlite3
import time
from pathlib import Path

from .paths import data_dir

MAX_LOGS = 2000
MAX_VIDEOS = 500

SCHEMA = """
CREATE TABLE IF NOT EXISTS videos(
    key TEXT PRIMARY KEY, path TEXT NOT NULL, scenes TEXT NOT NULL, used_at REAL NOT NULL);
CREATE TABLE IF NOT EXISTS logs(
    id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, level TEXT NOT NULL, msg TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS categories(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS category_videos(
    category_id INTEGER NOT NULL REFERENCES categories(id) ON DELETE CASCADE, path TEXT NOT NULL,
    added REAL NOT NULL, PRIMARY KEY(category_id, path));
CREATE TABLE IF NOT EXISTS outputs(
    id INTEGER PRIMARY KEY, category_id INTEGER, path TEXT NOT NULL, sha1 TEXT NOT NULL, job_id TEXT NOT NULL,
    clip_no INTEGER NOT NULL, manifest TEXT NOT NULL, phash TEXT NOT NULL, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS outputs_sha1 ON outputs(sha1);
CREATE TABLE IF NOT EXISTS scene_desc(key TEXT PRIMARY KEY, desc TEXT NOT NULL, used_at REAL NOT NULL);
"""
MAX_DESCS = 5000


class Cache:
    def __init__(self, path: Path | None = None):
        self.path = path or data_dir() / "cache.db"
        self.conn = sqlite3.connect(self.path)
        # auto_vacuum phải đặt trước khi tạo bảng mới có hiệu lực.
        self.conn.execute("PRAGMA auto_vacuum=INCREMENTAL")
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA synchronous=NORMAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(SCHEMA)
        if "info" not in {r[1] for r in self.conn.execute("PRAGMA table_info(categories)")}:  # v1.2: thẻ sản phẩm
            with self.conn:
                self.conn.execute("ALTER TABLE categories ADD COLUMN info TEXT NOT NULL DEFAULT '{}'")
        self.prune()

    def close(self) -> None:
        self.conn.close()

    def get_scenes(self, key: str) -> list[tuple[float, float]] | None:
        row = self.conn.execute("SELECT scenes FROM videos WHERE key=?", (key,)).fetchone()
        if row is None:
            return None
        with self.conn:
            self.conn.execute("UPDATE videos SET used_at=? WHERE key=?", (time.time(), key))
        return [tuple(x) for x in json.loads(row[0])]

    def put_scenes(self, key: str, path: Path, scenes: list[tuple[float, float]]) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO videos(key, path, scenes, used_at) VALUES(?,?,?,?)",
                (key, str(path), json.dumps(scenes), time.time()),
            )

    def log(self, level: str, msg: str) -> None:
        with self.conn:
            cur = self.conn.execute("INSERT INTO logs(ts, level, msg) VALUES(?,?,?)", (time.time(), level, msg))
            if cur.lastrowid % 100 == 0:
                self._prune_logs()

    def _prune_logs(self) -> None:
        self.conn.execute("DELETE FROM logs WHERE id <= (SELECT MAX(id) FROM logs) - ?", (MAX_LOGS,))

    def prune(self) -> None:
        with self.conn:
            self._prune_logs()
            self.conn.execute(
                "DELETE FROM videos WHERE key NOT IN (SELECT key FROM videos ORDER BY used_at DESC, rowid DESC LIMIT ?)",
                (MAX_VIDEOS,),
            )
            self.conn.execute("DELETE FROM scene_desc WHERE key NOT IN "
                              "(SELECT key FROM scene_desc ORDER BY used_at DESC, rowid DESC LIMIT ?)", (MAX_DESCS,))
        self.conn.execute("PRAGMA incremental_vacuum")

    # ----- danh mục sản phẩm (1 video có thể nằm ở nhiều danh mục) -----
    def categories(self) -> list[str]:
        return [r[0] for r in self.conn.execute("SELECT name FROM categories ORDER BY id")]

    def ensure_category(self, name: str) -> int:
        name = name.strip()
        if not name:
            raise ValueError("Tên danh mục không được để trống.")
        with self.conn:
            self.conn.execute("INSERT OR IGNORE INTO categories(name, created) VALUES(?,?)", (name, time.time()))
        return self.conn.execute("SELECT id FROM categories WHERE name=?", (name,)).fetchone()[0]

    def rename_category(self, old: str, new: str) -> None:
        new = new.strip()
        if not new:
            raise ValueError("Tên danh mục không được để trống.")
        if new in self.categories():
            raise ValueError(f"Danh mục “{new}” đã tồn tại.")
        with self.conn:
            self.conn.execute("UPDATE categories SET name=? WHERE name=?", (new, old))

    def delete_category(self, name: str) -> None:
        """Chỉ xóa danh mục và liên kết; không xóa file video."""
        with self.conn:
            self.conn.execute("DELETE FROM categories WHERE name=?", (name,))

    def category_videos(self, name: str) -> list[Path]:
        rows = self.conn.execute("SELECT v.path FROM category_videos v JOIN categories c ON c.id = v.category_id "
                                 "WHERE c.name=? ORDER BY v.rowid", (name,))
        return [Path(r[0]) for r in rows]

    def set_category_videos(self, name: str, paths: list[Path]) -> None:
        cid = self.ensure_category(name)
        with self.conn:
            self.conn.execute("DELETE FROM category_videos WHERE category_id=?", (cid,))
            self.conn.executemany("INSERT OR IGNORE INTO category_videos(category_id, path, added) VALUES(?,?,?)",
                                  [(cid, str(p), time.time()) for p in paths])

    def category_info(self, name: str) -> dict:
        row = self.conn.execute("SELECT info FROM categories WHERE name=?", (name,)).fetchone()
        return json.loads(row[0]) if row else {}

    def set_category_info(self, name: str, info: dict) -> None:
        self.ensure_category(name)
        with self.conn:
            self.conn.execute("UPDATE categories SET info=? WHERE name=?", (json.dumps(info, ensure_ascii=False), name))

    # ----- mô tả cảnh do AI xem hình (cảnh đã xem không tốn tiền lần sau) -----
    def get_desc(self, key: str) -> str | None:
        row = self.conn.execute("SELECT desc FROM scene_desc WHERE key=?", (key,)).fetchone()
        if row:
            with self.conn:
                self.conn.execute("UPDATE scene_desc SET used_at=? WHERE key=?", (time.time(), key))
        return row[0] if row else None

    def put_desc(self, key: str, desc: str) -> None:
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO scene_desc(key, desc, used_at) VALUES(?,?,?)",
                              (key, desc, time.time()))

    # ----- sổ video đã xuất -----
    def add_output(self, category: str, path: Path, sha1: str, job_id: str, clip_no: int, manifest: dict,
                   phash: str) -> None:
        cid = self.ensure_category(category) if category else None
        with self.conn:
            self.conn.execute("INSERT INTO outputs(category_id, path, sha1, job_id, clip_no, manifest, phash, created) "
                              "VALUES(?,?,?,?,?,?,?,?)", (cid, str(path), sha1, job_id, clip_no,
                                                          json.dumps(manifest, ensure_ascii=False), phash, time.time()))

    def output_by_sha1(self, sha1: str) -> dict | None:
        row = self.conn.execute("SELECT manifest FROM outputs WHERE sha1=? ORDER BY id DESC", (sha1,)).fetchone()
        return json.loads(row[0]) if row else None

    def output_hashes(self) -> list[tuple[dict, str]]:
        return [(json.loads(m), h) for m, h in self.conn.execute("SELECT manifest, phash FROM outputs ORDER BY id DESC")]
