import pytest

from clipforge import scenes
from clipforge.db import Cache
from clipforge.scenes import SceneParams, analyze, reject_reason, split_range


def test_split_drops_short():
    assert split_range(0, 1.5, 2, 6) == []


def test_split_keeps_in_range():
    assert split_range(1, 5, 2, 6) == [(1, 5)]


def test_split_long_equal_pieces():
    pieces = split_range(0, 14, 2, 5)
    assert len(pieces) == 3
    assert all(2 <= e - s <= 5 for s, e in pieces)
    assert pieces[0][0] == 0 and pieces[-1][1] == pytest.approx(14)


def test_split_when_equal_split_violates_min():
    # min=4, max=5, d=5.5: chia đều 2 đoạn = 2.75 < min → lấy 1 đoạn 5s, bỏ dư
    assert split_range(0, 5.5, 4, 5) == [(0, 5)]


def test_split_all_pieces_respect_bounds():
    for d in [2.1, 6.0, 6.01, 9.9, 10.5, 33.3]:
        for lo, hi in [(1.5, 3), (2, 6), (3, 4)]:
            for s, e in split_range(0, d, lo, hi):
                assert lo - 1e-9 <= e - s <= hi + 1e-9


def test_invalid_params():
    with pytest.raises(ValueError):
        SceneParams(min_sec=5, max_sec=3)


def test_reject_reasons():
    p = SceneParams()
    assert reject_reason({"luma": 5, "sharp": 500, "motion": 10}, p) == "đen"
    assert reject_reason({"luma": 100, "sharp": 5, "motion": 10}, p) == "mờ"
    assert reject_reason({"luma": 100, "sharp": 500, "motion": 0.1}, p) == "tĩnh"
    assert reject_reason({"luma": 100, "sharp": 500, "motion": 10}, p) is None


def test_analyze_filters_and_caches(synthetic_video, monkeypatch):
    p = SceneParams(min_sec=2, max_sec=5)
    cache = Cache()
    found = analyze(synthetic_video, p, cache, log=lambda m: None)
    # cảnh tốt 4s → 1; đen/mờ/tĩnh bị loại; cảnh 12s → 3 đoạn; cảnh 1s < min bị loại
    assert len(found) == 4
    assert all(2 <= s.duration <= 5 for s in found)
    starts = sorted(round(s.start) for s in found)
    assert starts[0] == 0 and all(st >= 13 for st in starts[1:])

    # Lần 2 phải lấy từ cache, không phân tích lại
    monkeypatch.setattr(scenes, "detect_cuts", lambda *a: pytest.fail("không được phân tích lại"))
    again = analyze(synthetic_video, p, cache, log=lambda m: None)
    assert again == found
    cache.close()
