from pathlib import Path

import pytest

from clipforge import db
from clipforge.db import Cache
from clipforge.paths import data_dir
from clipforge.settings import Settings


def test_pragmas_and_location():
    c = Cache()
    assert c.path.parent == data_dir()
    assert c.conn.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert c.conn.execute("PRAGMA synchronous").fetchone()[0] == 1  # NORMAL
    assert c.conn.execute("PRAGMA auto_vacuum").fetchone()[0] == 2  # INCREMENTAL
    c.close()


def test_scene_roundtrip():
    c = Cache()
    assert c.get_scenes("k") is None
    c.put_scenes("k", Path("a.mp4"), [(0.0, 2.5), (3.0, 6.0)])
    assert c.get_scenes("k") == [(0.0, 2.5), (3.0, 6.0)]
    c.close()


def test_log_auto_prune(monkeypatch):
    monkeypatch.setattr(db, "MAX_LOGS", 50)
    c = Cache()
    for i in range(330):
        c.log("INFO", f"m{i}")
    n = c.conn.execute("SELECT COUNT(*) FROM logs").fetchone()[0]
    assert n <= 50 + 100  # dọn mỗi 100 bản ghi
    c.close()
    c = Cache()  # mở lại → prune ngay
    assert c.conn.execute("SELECT COUNT(*) FROM logs").fetchone()[0] == 50
    assert c.conn.execute("SELECT MIN(msg) FROM logs WHERE id=(SELECT MIN(id) FROM logs)").fetchone()[0] == "m280"
    c.close()


def test_video_cache_limit(monkeypatch):
    monkeypatch.setattr(db, "MAX_VIDEOS", 3)
    c = Cache()
    for i in range(6):
        c.put_scenes(f"k{i}", Path("a.mp4"), [(0.0, 1.0)])
    c.prune()
    keys = {r[0] for r in c.conn.execute("SELECT key FROM videos")}
    assert keys == {"k3", "k4", "k5"}
    c.close()


def test_settings_roundtrip():
    s = Settings(encoder="libx264", llm_key="abc", similarity_threshold=0.5)
    s.save()
    assert Settings.path().parent == data_dir()
    loaded = Settings.load()
    assert loaded == s


def test_settings_ignores_unknown_keys():
    Settings.path().write_text('{"encoder": "libx264", "old_field": 1}', encoding="utf-8")
    assert Settings.load().encoder == "libx264"


# ---------- danh mục sản phẩm (v1.1) ----------
def test_categories_crud_and_shared_videos(tmp_path):
    from clipforge.db import Cache
    c = Cache(tmp_path / "c.db")
    a, b = Path("D:/v/a.mp4"), Path("D:/v/b.mp4")
    c.set_category_videos("Bình giữ nhiệt", [a, b])
    c.set_category_videos("Ly sứ", [b])
    assert c.categories() == ["Bình giữ nhiệt", "Ly sứ"]
    assert c.category_videos("Bình giữ nhiệt") == [a, b] and c.category_videos("Ly sứ") == [b]  # b ở 2 danh mục
    c.rename_category("Ly sứ", "Cốc sứ")
    with pytest.raises(ValueError, match="đã tồn tại"):
        c.rename_category("Cốc sứ", "Bình giữ nhiệt")
    with pytest.raises(ValueError, match="trống"):
        c.ensure_category("  ")
    c.delete_category("Cốc sứ")
    assert c.categories() == ["Bình giữ nhiệt"] and c.category_videos("Cốc sứ") == []
    assert c.category_videos("Bình giữ nhiệt") == [a, b]
    c.close()


def test_migration_keeps_old_cache(tmp_path):
    import sqlite3

    from clipforge.db import Cache
    db = tmp_path / "old.db"
    old = sqlite3.connect(db)
    old.executescript("CREATE TABLE videos(key TEXT PRIMARY KEY, path TEXT NOT NULL, scenes TEXT NOT NULL, "
                      "used_at REAL NOT NULL); CREATE TABLE logs(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL,"
                      " level TEXT NOT NULL, msg TEXT NOT NULL);"
                      "INSERT INTO videos VALUES('k1','a.mp4','[[0,2]]',1.0); INSERT INTO logs(ts,level,msg) VALUES(1,'INFO','x');")
    old.commit()
    old.close()
    c = Cache(db)
    assert c.get_scenes("k1") == [(0, 2)] and c.categories() == []
    assert c.conn.execute("SELECT COUNT(*) FROM logs").fetchone()[0] == 1
    c.close()


def test_v11_settings_defaults_and_old_file(tmp_path):
    import json
    Settings.path().write_text(json.dumps({"llm_key": "abc", "elevenlabs_key": "e"}), encoding="utf-8")
    s = Settings.load()
    assert (s.llm_key, s.elevenlabs_key) == ("abc", "e")  # key cũ giữ nguyên
    assert s.min_order_diff == 0.6 and s.shuffle_order and s.filler_level == "Ít" and s.clip_seconds == 30
    assert s.filler_words == ["đèo mẹ", "đéo má", "đẹo móe", "trời quơi"] and not s.review_scripts and s.hook_text and s.tiktok_subs
