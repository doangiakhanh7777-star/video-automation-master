"""Phát hiện cảnh (PySceneDetect) + lọc cảnh đen/mờ/tĩnh (OpenCV) + chia theo min/max."""
import hashlib
import math
from dataclasses import asdict, dataclass
from pathlib import Path

import cv2
import numpy as np


@dataclass(frozen=True)
class Scene:
    source: Path
    start: float
    end: float

    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass(frozen=True)
class SceneParams:
    min_sec: float = 2.0
    max_sec: float = 6.0
    cut_threshold: float = 27.0  # ContentDetector
    black_luma: float = 20.0  # độ sáng TB (0-255) dưới mức này = cảnh đen
    blur_var: float = 40.0  # phương sai Laplacian dưới mức này = mờ/nhòe
    static_diff: float = 1.0  # chênh lệch pixel TB giữa 2 khung cách 0.3s dưới mức này = tĩnh

    def __post_init__(self):
        if self.min_sec <= 0 or self.max_sec < self.min_sec:
            raise ValueError(f"min_sec/max_sec không hợp lệ: {self.min_sec}/{self.max_sec} (cần 0 < min ≤ max).")


def video_info(path: Path) -> tuple[float, float]:
    """(fps, duration giây)."""
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV không mở được video: {path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0.0
    cap.release()
    if fps <= 0 or frames <= 0:
        raise RuntimeError(f"Không đọc được FPS/số khung của video: {path}")
    return fps, frames / fps


def detect_cuts(path: Path, threshold: float) -> list[tuple[float, float]]:
    from scenedetect import ContentDetector, detect

    fps, duration = video_info(path)
    found = detect(str(path), ContentDetector(threshold=threshold, min_scene_len=int(fps * 0.5)))
    ranges = [(s.seconds, e.seconds) for s, e in found] or [(0.0, duration)]
    # Bỏ 1 khung ở mỗi biên để không dính khung chuyển cảnh.
    pad = 1.0 / fps
    return [(s + pad, e - pad) for s, e in ranges if e - s > 2 * pad]


def split_range(start: float, end: float, min_sec: float, max_sec: float) -> list[tuple[float, float]]:
    d = end - start
    if d < min_sec:
        return []
    if d <= max_sec:
        return [(start, end)]
    n = math.ceil(d / max_sec)
    if d / n >= min_sec:
        step = d / n
        return [(start + i * step, start + (i + 1) * step) for i in range(n)]
    # Không chia đều được mà vẫn ≥ min: lấy các đoạn dài max_sec, bỏ phần dư < min_sec.
    return [(start + i * max_sec, start + (i + 1) * max_sec) for i in range(int(d // max_sec))]


def _gray(cap: cv2.VideoCapture, t: float) -> np.ndarray | None:
    cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    ok, frame = cap.read()
    if not ok:
        return None
    h, w = frame.shape[:2]
    frame = cv2.resize(frame, (360, int(360 * h / w)), interpolation=cv2.INTER_AREA)
    return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


def segment_quality(cap: cv2.VideoCapture, start: float, end: float) -> dict[str, float]:
    """Lấy 3 cặp khung trong đoạn: đo độ sáng, độ nét, chuyển động."""
    luma, sharp, motion = [], [], []
    gap = min(0.3, (end - start) / 4)
    for frac in (0.2, 0.5, 0.8):
        t = start + (end - start - gap) * frac
        a, b = _gray(cap, t), _gray(cap, t + gap)
        if a is None or b is None:
            continue
        luma.append(float(a.mean()))
        sharp.append(float(cv2.Laplacian(a, cv2.CV_64F).var()))
        motion.append(float(cv2.absdiff(a, b).mean()))
    if not luma:
        raise RuntimeError(f"Không đọc được khung hình trong đoạn {start:.2f}-{end:.2f}s")
    return {"luma": float(np.median(luma)), "sharp": float(np.median(sharp)), "motion": float(np.mean(motion))}


def reject_reason(q: dict[str, float], p: SceneParams) -> str | None:
    if q["luma"] < p.black_luma:
        return "đen"
    if q["sharp"] < p.blur_var:
        return "mờ"
    if q["motion"] < p.static_diff:
        return "tĩnh"
    return None


def cache_key(path: Path, p: SceneParams) -> str:
    st = path.stat()
    raw = f"{path.resolve()}|{st.st_size}|{st.st_mtime_ns}|{sorted(asdict(p).items())}"
    return hashlib.sha1(raw.encode()).hexdigest()


def analyze(path: Path, p: SceneParams, cache=None, log=print) -> list[Scene]:
    key = cache_key(path, p)
    if cache is not None and (hit := cache.get_scenes(key)) is not None:
        log(f"Cache: {path.name} → {len(hit)} cảnh (không phân tích lại)")
        return [Scene(path, s, e) for s, e in hit]

    cuts = detect_cuts(path, p.cut_threshold)
    pieces = [r for s, e in cuts for r in split_range(s, e, p.min_sec, p.max_sec)]
    cap = cv2.VideoCapture(str(path))
    kept: list[tuple[float, float]] = []
    dropped: dict[str, int] = {}
    try:
        for s, e in pieces:
            reason = reject_reason(segment_quality(cap, s, e), p)
            if reason:
                dropped[reason] = dropped.get(reason, 0) + 1
            else:
                kept.append((round(s, 3), round(e, 3)))
    finally:
        cap.release()
    log(f"{path.name}: {len(cuts)} điểm cảnh → {len(pieces)} đoạn → giữ {len(kept)}, loại {dropped or 0}")
    if cache is not None:
        cache.put_scenes(key, path, kept)
    return [Scene(path, s, e) for s, e in kept]
