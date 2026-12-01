"""Xáo trộn cảnh thành N video khớp độ dài audio.
- Đủ hình: không lặp cảnh trong 1 video, ưu tiên cảnh ít dùng, các video khác nhau tối thiểu `min_diff`.
- Thiếu hình: lặp cảnh (không liền nhau, lần lặp đổi biến đổi) để luôn xuất đủ giọng, kèm cảnh báo."""
import random
from collections import Counter
from dataclasses import dataclass, field

from .scenes import Scene


class NotEnoughScenes(RuntimeError):
    pass


@dataclass(frozen=True)
class Clip:
    scene: Scene
    src_start: float
    src_dur: float  # thời lượng lấy từ nguồn
    out_dur: float  # thời lượng sau khi đổi tốc độ
    variant: int = 0  # 0 = lần đầu dùng trong video; ≥1 = cảnh lặp → render với biến đổi khác


@dataclass(frozen=True)
class OrderOpts:
    shuffle: bool = True  # False = giữ thứ tự thời gian của nguồn
    min_diff: float = 0.6  # độ khác nhau tối thiểu giữa các video
    spread_sources: bool = True  # không để 2 cảnh cùng video nguồn liền nhau (nếu đủ cảnh)


@dataclass
class Plan:
    clips: list[Clip]
    diff: float = 1.0  # độ khác nhau nhỏ nhất so với các video trước
    similarity: float | None = None  # chế độ làm clip tương tự: độ giống hình so với video gốc
    repeats: int = 0
    warnings: list[str] = field(default_factory=list)


def order_diff(a: list[Scene], b: list[Scene]) -> float:
    """1 − (0.5·tỉ lệ cảnh trùng + 0.5·tỉ lệ cặp liền kề trùng)."""
    if not a or not b:
        return 1.0
    sa, sb = set(a), set(b)
    pa, pb = set(zip(a, a[1:])), set(zip(b, b[1:]))
    same = len(sa & sb) / min(len(sa), len(sb))
    adj = len(pa & pb) / min(len(pa), len(pb)) if pa and pb else same
    return 1 - (0.5 * same + 0.5 * adj)


def _pick(queue: list[Scene], prev: Scene | None, spread: bool) -> int | None:
    if prev is None:
        return 0 if queue else None
    tests = [lambda s: s != prev and s.source != prev.source] if spread else []
    for ok in [*tests, lambda s: s != prev]:
        if (i := next((i for i, s in enumerate(queue) if ok(s)), None)) is not None:
            return i
    return None


def _sequence(order: list[Scene], target: float, speed: float, min_sec: float, rng: random.Random,
              opts: OrderOpts) -> list[list]:
    """[[scene, out_dur, variant], ...] phủ đúng target; hết cảnh thì sang lượt mới (lặp cảnh)."""
    picks: list[list] = []
    used: Counter = Counter()
    queue: list[Scene] = []
    total = 0.0
    spread = opts.shuffle and opts.spread_sources
    while target - total > 1e-6:
        prev = picks[-1][0] if picks else None
        i = _pick(queue, prev, spread)
        if i is None:  # hàng đợi trống hoặc chỉ còn đúng cảnh vừa dùng → thêm lượt mới
            queue += rng.sample(order, len(order)) if opts.shuffle and picks else list(order)
            i = _pick(queue, prev, spread)
            if i is None:  # chỉ có đúng 1 cảnh: buộc phải lặp liền nhau
                i = 0
        s = queue.pop(i)
        take = min(s.duration / speed, target - total)
        picks.append([s, take, used[s]])
        used[s] += 1
        total += take
    # Đoạn cuối quá ngắn (giật hình) → mượn bớt thời lượng từ đoạn liền trước.
    if len(picks) >= 2 and picks[-1][1] < min_sec:
        want = min(min_sec, picks[-1][0].duration / speed)
        need = want - picks[-1][1]
        if need > 0 and picks[-2][1] - need >= min_sec:
            picks[-2][1] -= need
            picks[-1][1] = want
    return picks


def _plan(picks: list[list], speed: float, scenes: list[Scene], target: float, vi: int) -> Plan:
    clips = []
    for s, out, var in picks:
        src = out * speed
        # Cảnh lặp lấy đoạn từ cuối cảnh (nếu cảnh dài hơn phần dùng) → khung hình khác lần trước.
        start = s.end - src if var % 2 and s.duration > src + 1e-6 else s.start
        clips.append(Clip(s, start, src, out, var))
    plan = Plan(clips, repeats=sum(c.variant > 0 for c in clips))
    if plan.repeats:
        avail = sum(s.duration for s in set(scenes)) / speed
        plan.warnings.append(f"Video {vi + 1}: thiếu {target - avail:.1f}s hình (cần {target:.1f}s, có {avail:.1f}s)"
                             f" → đã lặp {plan.repeats} cảnh, không lặp liền nhau, lần lặp đổi biến đổi.")
    if any(a.scene == b.scene for a, b in zip(clips, clips[1:])):
        plan.warnings.append(f"Video {vi + 1}: chỉ có 1 cảnh hợp lệ nên buộc phải lặp liền nhau.")
    return plan


def plan_videos(scenes: list[Scene], targets: list[float], speeds: list[float], min_sec: float,
                rng: random.Random, opts: OrderOpts = OrderOpts()) -> list[Plan]:
    if not scenes:
        raise NotEnoughScenes(f"Không có cảnh nào đạt yêu cầu (≥ {min_sec}s, không đen/mờ/tĩnh).")
    index = {s: i for i, s in enumerate(scenes)}  # thứ tự gốc (theo video nguồn, theo thời gian)
    usage = Counter()
    plans: list[Plan] = []
    for vi, (target, speed) in enumerate(zip(targets, speeds, strict=True)):
        best, best_diff = None, -1.0
        for _ in range(30 if opts.shuffle else 1):
            key = (lambda s: (usage[s], rng.random())) if opts.shuffle else (lambda s: (usage[s], index[s]))
            picks = _sequence(sorted(scenes, key=key), target, speed, min_sec, rng, opts)
            seq = [p[0] for p in picks]
            diff = min((order_diff(seq, [c.scene for c in p.clips]) for p in plans), default=1.0)
            if diff > best_diff:
                best, best_diff = picks, diff
            if diff >= opts.min_diff:
                break
        plan = _plan(best, speed, scenes, target, vi)
        plan.diff = best_diff
        usage.update(c.scene for c in plan.clips)
        if plans and opts.shuffle and best_diff < opts.min_diff:
            plan.warnings.append(f"Video {vi + 1}: độ khác nhau thứ tự cảnh chỉ đạt {best_diff:.0%} "
                                 f"(< {opts.min_diff:.0%}) sau 30 lần xáo — dùng bản khác nhiều nhất.")
        plans.append(plan)
    return plans


def plan_similar(pool: list[Scene], ref: list[Scene], targets: list[float], speeds: list[float], min_sec: float,
                 sim: float, rng: random.Random) -> list[Plan]:
    """Làm clip giống video gốc `ref` khoảng `sim` (0..1) về hình: giữ một phần cảnh gốc đúng vị trí,
    thay phần còn lại bằng cảnh mới trong `pool`, đảo nhẹ thứ tự khi sim thấp. Đo bằng 1 − order_diff."""
    if not pool and not ref:
        raise NotEnoughScenes("Không có cảnh nào để làm clip tương tự.")
    ref_set = set(ref)
    fresh = [s for s in pool if s not in ref_set]
    keep_opts = OrderOpts(shuffle=False)
    plans: list[Plan] = []
    for vi, (target, speed) in enumerate(zip(targets, speeds, strict=True)):
        best = None
        for _ in range(200):
            keep = min(len(ref), max(0, round(sim * len(ref)) + rng.choice((-1, 0, 0, 1))))
            kept = set(rng.sample(range(len(ref)), keep))
            others = rng.sample(fresh, len(fresh))
            seq = [ref[i] if i in kept or not others else others.pop() for i in range(len(ref))]
            for _ in range(round((1 - sim) * len(seq) / 2)):  # đảo nhẹ thứ tự
                a, b = rng.randrange(len(seq)), rng.randrange(len(seq))
                seq[a], seq[b] = seq[b], seq[a]
            extra = [s for s in [*others, *pool, *ref] if s not in seq]
            picks = _sequence(list(dict.fromkeys(seq + extra)), target, speed, min_sec, rng, keep_opts)
            got = 1 - order_diff([p[0] for p in picks], ref)
            dup = any([p[0] for p in picks] == [c.scene for c in q.clips] for q in plans)
            score = abs(got - sim) + (1 if dup else 0)
            if best is None or score < best[0]:
                best = (score, picks, got)
            if score <= 0.05:
                break
        plan = _plan(best[1], speed, pool or ref, target, vi)
        plan.similarity = best[2]
        if abs(best[2] - sim) > 0.10:
            plan.warnings.append(f"Video {vi + 1}: độ giống hình đạt {best[2]:.0%} (mục tiêu {sim:.0%}) — "
                                 "kho cảnh không đủ để đạt sát hơn.")
        plans.append(plan)
    return plans
