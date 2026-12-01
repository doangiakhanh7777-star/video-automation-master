import random
from pathlib import Path

import pytest

from clipforge.ffmpeg_cmd import Transform, vary
from clipforge.scenes import Scene
from clipforge.shuffle import NotEnoughScenes, OrderOpts, order_diff, plan_videos


def make_scenes(n=12, dur=3.0):
    return [Scene(Path(f"v{i % 3}.mp4"), i * 10.0, i * 10.0 + dur) for i in range(n)]


def seq(plan):
    return [c.scene for c in plan.clips]


def test_no_repeat_and_exact_duration():
    plans = plan_videos(make_scenes(), [20.0, 17.3, 25.0], [1.0, 1.03, 1.05], 2.0, random.Random(1))
    for plan, target in zip(plans, [20.0, 17.3, 25.0]):
        assert len(set(seq(plan))) == len(plan.clips) and plan.repeats == 0 and not plan.warnings
        assert sum(c.out_dur for c in plan.clips) == pytest.approx(target)


def test_speed_maps_source_duration():
    plans = plan_videos(make_scenes(), [10.0], [1.05], 2.0, random.Random(2))
    for c in plans[0].clips:
        assert c.src_dur == pytest.approx(c.out_dur * 1.05)
        assert c.src_dur <= c.scene.duration + 1e-9


def test_orders_differ_between_videos():
    plans = plan_videos(make_scenes(), [9.0] * 5, [1.0] * 5, 2.0, random.Random(3))
    assert len({tuple(seq(p)) for p in plans}) == 5


def test_prefers_unused_scenes():
    plans = plan_videos(make_scenes(12), [18.0, 18.0], [1.0, 1.0], 2.0, random.Random(4))
    assert not (set(seq(plans[0])) & set(seq(plans[1])))


def test_missing_footage_repeats_scenes_not_adjacent():
    scenes = make_scenes(5)  # 15s hình
    plan = plan_videos(scenes, [100.0], [1.0], 2.0, random.Random(0))[0]
    assert sum(c.out_dur for c in plan.clips) == pytest.approx(100.0)
    assert plan.repeats > 0 and "thiếu 85.0s" in plan.warnings[0]
    assert all(a.scene != b.scene for a, b in zip(plan.clips, plan.clips[1:]))
    assert {c.variant for c in plan.clips} >= {0, 1, 2}


def test_repeat_uses_other_part_of_long_scene():
    s = Scene(Path("a.mp4"), 0.0, 10.0)
    t = Scene(Path("b.mp4"), 0.0, 3.0)
    plan = plan_videos([s, t], [16.0], [1.0], 2.0, random.Random(1))[0]
    long_clips = [c for c in plan.clips if c.scene == s]
    assert len(long_clips) == 2 or all(c.src_dur == 10.0 for c in long_clips)
    for c in long_clips:
        assert s.start - 1e-9 <= c.src_start and c.src_start + c.src_dur <= s.end + 1e-9


def test_single_scene_forced_adjacent_with_warning():
    plan = plan_videos(make_scenes(1), [7.0], [1.0], 2.0, random.Random(0))[0]
    assert sum(c.out_dur for c in plan.clips) == pytest.approx(7.0)
    assert any("1 cảnh" in w for w in plan.warnings)


def test_no_scenes_raises():
    with pytest.raises(NotEnoughScenes):
        plan_videos([], [5.0], [1.0], 2.0, random.Random(0))


def test_tail_not_too_short():
    plans = plan_videos(make_scenes(6, 4.0), [8.5], [1.0], 2.0, random.Random(5))
    assert plans[0].clips[-1].out_dur >= 2.0
    assert sum(c.out_dur for c in plans[0].clips) == pytest.approx(8.5)


def test_shuffle_off_keeps_source_order():
    scenes = make_scenes(8)
    plan = plan_videos(scenes, [15.0], [1.0], 2.0, random.Random(0), OrderOpts(shuffle=False))[0]
    assert seq(plan) == scenes[:5]


def test_min_diff_between_videos():
    plans = plan_videos(make_scenes(10), [12.0] * 4, [1.0] * 4, 2.0, random.Random(7), OrderOpts(min_diff=0.6))
    for i, p in enumerate(plans):
        for q in plans[:i]:
            assert order_diff(seq(p), seq(q)) >= 0.6
        assert p.diff >= 0.6


def test_unreachable_min_diff_warns():
    plans = plan_videos(make_scenes(4), [12.0] * 2, [1.0] * 2, 2.0, random.Random(7), OrderOpts(min_diff=0.95))
    assert any("độ khác nhau" in w for w in plans[1].warnings)


def test_spread_sources():
    plan = plan_videos(make_scenes(12), [30.0], [1.0], 2.0, random.Random(8))[0]
    assert all(a.scene.source != b.scene.source for a, b in zip(plan.clips, plan.clips[1:]))


def test_order_diff():
    a, b, c, d = make_scenes(4)
    assert order_diff([a, b, c], [a, b, c]) == 0
    assert order_diff([a, b], [c, d]) == 1
    assert 0 < order_diff([a, b, c], [c, b, a]) < 1


def test_vary_changes_repeat_transform():
    t = Transform(flip=False, zoom=1.0)
    assert vary(t, 0) == t
    v1, v2 = vary(t, 1), vary(t, 2)
    assert v1.flip and not v2.flip and v1.zoom > 1 and v2.zoom > v1.zoom and v1 != v2
