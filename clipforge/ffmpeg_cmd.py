"""Sinh lệnh FFmpeg 9:16 (≥1080p), dò encoder GPU/CPU, biến đổi chống trùng lặp, ffprobe."""
import json
import random
import re
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path

FPS = 30
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class FFmpegError(RuntimeError):
    pass


@dataclass(frozen=True)
class Transform:
    flip: bool = False
    speed: float = 1.0
    brightness: float = 0.0  # eq: -1..1, nên ±0.05
    contrast: float = 1.0  # eq: nên 0.95..1.08
    saturation: float = 1.0  # eq: nên 0.9..1.15
    zoom: float = 1.0  # ≥1, nên 1.0..1.08


@dataclass(frozen=True)
class TransformRanges:
    """Người dùng bật/tắt từng biến đổi; mỗi video lấy ngẫu nhiên trong khoảng → các video khác nhau."""
    flip: bool = False
    speed: tuple[float, float] | None = None
    brightness: tuple[float, float] | None = None
    contrast: tuple[float, float] | None = None
    saturation: tuple[float, float] | None = None
    zoom: tuple[float, float] | None = None

    def sample(self, rng: random.Random) -> Transform:
        def pick(r, default):
            return round(rng.uniform(*r), 3) if r else default

        return Transform(
            flip=self.flip,
            speed=pick(self.speed, 1.0),
            brightness=pick(self.brightness, 0.0),
            contrast=pick(self.contrast, 1.0),
            saturation=pick(self.saturation, 1.0),
            zoom=pick(self.zoom, 1.0),
        )


def vary(t: Transform, k: int) -> Transform:
    """Biến đổi cho lần lặp thứ k của 1 cảnh: lật ngược, zoom thêm, màu lệch → không trùng khung lần trước."""
    if k <= 0:
        return t
    return replace(t, flip=t.flip ^ (k % 2 == 1), zoom=round(min(t.zoom + 0.05 * k, 1.25), 3),
                   saturation=round(t.saturation * (1.06 if k % 2 else 0.94), 3),
                   brightness=round(t.brightness + (0.03 if k % 2 else -0.03), 3))


def run(cmd: list[str], cwd: Path | None = None) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=cwd,
                       creationflags=NO_WINDOW)
    if p.returncode != 0:
        tail = "\n".join(p.stderr.strip().splitlines()[-8:])
        raise FFmpegError(f"{Path(cmd[0]).stem} lỗi (mã {p.returncode}):\n{tail}")
    return p.stdout


def nvenc_available(ffmpeg: Path) -> bool:
    cmd = [str(ffmpeg), "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "color=black:s=1080x1920:d=0.2",
           "-c:v", "h264_nvenc", "-f", "null", "-"]
    return subprocess.run(cmd, capture_output=True, creationflags=NO_WINDOW).returncode == 0


def resolve_encoder(choice: str, ffmpeg: Path) -> str:
    if choice == "libx264":
        return "libx264"
    ok = nvenc_available(ffmpeg)
    if choice == "h264_nvenc" and not ok:
        raise FFmpegError("Đã chọn GPU (h264_nvenc) nhưng máy không encode được NVENC. "
                          "Kiểm tra card NVIDIA/driver hoặc chọn 'auto'/'libx264' trong Cài đặt.")
    return "h264_nvenc" if ok else "libx264"


def encoder_args(encoder: str, final: bool = False) -> list[str]:
    if encoder == "h264_nvenc":
        return ["-c:v", "h264_nvenc", "-preset", "p5", "-rc", "vbr", "-cq", "19" if not final else "21",
                "-b:v", "0", "-profile:v", "high"]
    if encoder == "libx264":
        return ["-c:v", "libx264", "-preset", "veryfast" if not final else "medium", "-crf", "18" if not final else "20",
                "-profile:v", "high"]
    raise ValueError(f"Encoder không hỗ trợ: {encoder}")


def video_filter(w: int, h: int, t: Transform) -> str:
    if w * 16 != h * 9:
        raise ValueError(f"Độ phân giải {w}x{h} không phải 9:16.")
    if w < 1080:
        raise ValueError(f"Độ phân giải {w}x{h} thấp hơn 1080p.")
    zw, zh = round(w * t.zoom / 2) * 2, round(h * t.zoom / 2) * 2
    f = []
    if t.speed != 1.0:
        f.append(f"setpts=PTS/{t.speed}")
    # Scale phủ kín rồi crop giữa → luôn khóa cứng 9:16 dù nguồn lệch tỷ lệ.
    f.append(f"scale={zw}:{zh}:force_original_aspect_ratio=increase:flags=lanczos,crop={w}:{h}")
    if t.flip:
        f.append("hflip")
    if (t.brightness, t.contrast, t.saturation) != (0.0, 1.0, 1.0):
        f.append(f"eq=brightness={t.brightness}:contrast={t.contrast}:saturation={t.saturation}")
    f += ["setsar=1", f"fps={FPS}", "format=yuv420p"]
    return ",".join(f)


def segment_cmd(ffmpeg: Path, src: Path, start: float, src_dur: float, out_dur: float, out: Path,
                w: int, h: int, t: Transform, encoder: str) -> list[str]:
    return [str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{start:.3f}", "-t", f"{src_dur:.3f}", "-i", str(src), "-an",
            "-vf", video_filter(w, h, t), "-t", f"{out_dur:.3f}", *encoder_args(encoder), str(out)]


def write_ffmetadata(path: Path, tags: dict[str, str]) -> Path:
    """File FFMETADATA1 (không giới hạn độ dài như dòng lệnh); escape các ký tự = ; # \\ và xuống dòng."""
    lines = [f"{k}=" + re.sub(r"([=;#\\\n])", r"\\\1", v) for k, v in tags.items()]
    path.write_text(";FFMETADATA1\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return path


def final_cmd(ffmpeg: Path, concat_list: Path, audio: Path, out: Path, encoder: str,
              subtitles: str | None = None, metadata: Path | None = None, music: Path | None = None,
              music_volume: float = 0.2) -> list[str]:
    """subtitles: tên file .ass tương đối với cwd (tránh lỗi escape đường dẫn Windows).
    metadata: file FFMETADATA1 → ghi tag comment/description vào MP4 (nhận diện video do app làm).
    music: nhạc nền lặp lại, tự vặn nhỏ khi có giọng (sidechaincompress), dài đúng bằng giọng."""
    vcodec = ["-vf", f"subtitles={subtitles}", *encoder_args(encoder, final=True)] if subtitles else ["-c:v", "copy"]
    inputs = ["-f", "concat", "-safe", "0", "-i", str(concat_list), "-i", str(audio)]
    amap = ["-map", "1:a:0"]
    if music:
        if not 0.0 < music_volume <= 1.0:
            raise ValueError(f"Âm lượng nhạc nền {music_volume} phải trong (0, 1].")
        inputs += ["-stream_loop", "-1", "-i", str(music)]
        fmt = "aformat=sample_rates=48000:channel_layouts=stereo"
        amap = ["-filter_complex",
                f"[1:a]{fmt},asplit=2[v][sc];[2:a]{fmt},volume={music_volume}[m];"
                "[m][sc]sidechaincompress=threshold=0.02:ratio=8:attack=20:release=400[duck];"
                "[v][duck]amix=inputs=2:duration=first:normalize=0[aout]", "-map", "[aout]"]
    meta = []
    if metadata:
        meta = ["-i", str(metadata), "-map_metadata", str(3 if music else 2)]
    return [str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error", *inputs, *meta,
            "-map", "0:v:0", *amap, *vcodec, "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
            "-shortest", "-movflags", "+faststart", str(out)]


def keyframe_cmd(ffmpeg: Path, src: Path, at: float, out: Path, width: int = 384) -> list[str]:
    """1 khung hình JPG nhỏ để AI xem cảnh (rẻ: ảnh 384px, detail low)."""
    return [str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{at:.3f}", "-i", str(src),
            "-frames:v", "1", "-vf", f"scale={width}:-2", "-q:v", "5", str(out)]


def concat_audio_cmd(ffmpeg: Path, parts: list[Path], out: Path) -> list[str]:
    """Nối các câu giọng đọc thành 1 file WAV (giải mã lại nên các mp3 khác nhau vẫn nối khít)."""
    ins = [a for p in parts for a in ("-i", str(p))]
    chain = "".join(f"[{i}:a]aformat=sample_rates=48000:channel_layouts=mono[a{i}];" for i in range(len(parts)))
    chain += "".join(f"[a{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=0:a=1[out]"
    return [str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error", *ins, "-filter_complex", chain,
            "-map", "[out]", "-c:a", "pcm_s16le", str(out)]


def atempo_cmd(ffmpeg: Path, src: Path, out: Path, factor: float) -> list[str]:
    if not 0.5 <= factor <= 2.0:
        raise ValueError(f"Hệ số tốc độ đọc {factor} ngoài khoảng 0.5–2.0")
    return [str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error", "-i", str(src),
            "-filter:a", f"atempo={factor:.3f}", "-c:a", "libmp3lame", "-q:a", "2", str(out)]


def extract_audio_cmd(ffmpeg: Path, video: Path, out_wav: Path) -> list[str]:
    return [str(ffmpeg), "-y", "-hide_banner", "-loglevel", "error", "-i", str(video), "-vn",
            "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", str(out_wav)]


def probe(ffprobe: Path, path: Path) -> dict:
    out = run([str(ffprobe), "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height,codec_name",
               "-of", "json", str(path)])
    return json.loads(out)


def format_tags(ffprobe: Path, path: Path) -> dict[str, str]:
    out = run([str(ffprobe), "-v", "error", "-show_entries", "format_tags", "-of", "json", str(path)])
    return {k.lower(): v for k, v in json.loads(out).get("format", {}).get("tags", {}).items()}


def duration(ffprobe: Path, path: Path) -> float:
    d = probe(ffprobe, path).get("format", {}).get("duration")
    if d is None:
        raise FFmpegError(f"ffprobe không đọc được thời lượng: {path}")
    return float(d)


def verify_output(ffprobe: Path, path: Path, w: int, h: int) -> dict:
    info = probe(ffprobe, path)
    v = next((s for s in info["streams"] if s["codec_type"] == "video"), None)
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    if v is None or a is None:
        raise FFmpegError(f"File xuất thiếu luồng {'hình' if v is None else 'tiếng'}: {path}")
    if (v["width"], v["height"]) != (w, h) or v["width"] * 16 != v["height"] * 9 or v["width"] < 1080:
        raise FFmpegError(f"File xuất sai kích thước {v['width']}x{v['height']} (mong đợi {w}x{h}, 9:16): {path}")
    return info
