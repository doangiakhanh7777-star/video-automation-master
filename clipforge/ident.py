"""Nhận diện video do ClipForge làm ra: metadata MP4 → sha1 → vân tay hình (dHash 5 khung)."""
import hashlib
import json
from pathlib import Path

import cv2

from . import ffmpeg_cmd as fc
from .db import Cache

TAG = "ClipForge916"
FRAMES = 5
MAX_HAMMING = 10  # trung bình số bit khác / khung (trên 64)


def sha1_file(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def phash_video(path: Path) -> str:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        raise RuntimeError(f"OpenCV không mở được video: {path}")
    try:
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if n <= 0:
            raise RuntimeError(f"Không đọc được số khung hình: {path}")
        out = []
        for k in range(FRAMES):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int((k + 0.5) * n / FRAMES))
            ok, frame = cap.read()
            if not ok:
                raise RuntimeError(f"Không đọc được khung {k + 1}/{FRAMES} của {path}")
            small = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (9, 8), interpolation=cv2.INTER_AREA)
            bits = (small[:, 1:] > small[:, :-1]).flatten()
            out.append(f"{int(''.join('1' if b else '0' for b in bits), 2):016x}")
        return ",".join(out)
    finally:
        cap.release()


def hamming(a: str, b: str) -> float:
    xa, xb = a.split(","), b.split(",")
    if len(xa) != len(xb):
        return float("inf")
    return sum(bin(int(x, 16) ^ int(y, 16)).count("1") for x, y in zip(xa, xb)) / len(xa)


def identify(path: Path, cache: Cache, ffprobe: Path) -> tuple[dict, str] | None:
    """(manifest, cách nhận ra) hoặc None nếu không phải video do app làm."""
    tags = fc.format_tags(ffprobe, path)
    if tags.get("comment", "").startswith(TAG + ":") and tags.get("description"):
        return json.loads(tags["description"]), "metadata"
    if m := cache.output_by_sha1(sha1_file(path)):
        return m, "sha1"
    h = phash_video(path)
    best = min(((hamming(h, ph), m) for m, ph in cache.output_hashes()), default=None, key=lambda x: x[0])
    if best and best[0] <= MAX_HAMMING:
        return best[1], "phash"
    return None
