"""Phụ đề tiếng Việt → .srt + .ass (burn bằng FFmpeg).
- Giọng AI theo cảnh: lấy thẳng từ câu kịch bản + độ dài từng câu (chính xác, không cần nhận dạng).
- Âm thanh có sẵn: faster-whisper offline.
- Kiểu TikTok: chữ to đậm, tô màu từng từ đang đọc. Hook: chữ to đầu video."""
import re
from dataclasses import dataclass
from pathlib import Path

MAX_WORDS = 7
MAX_LINE_SEC = 2.8
HOOK_SEC = 2.5


@dataclass(frozen=True)
class Cue:
    start: float
    end: float
    text: str
    words: tuple[tuple[float, float, str], ...] = ()  # (start, end, từ) — dùng cho kiểu TikTok


def group_words(words: list[tuple[float, float, str]]) -> list[Cue]:
    """Gom từ thành dòng phụ đề ngắn kiểu video dọc."""
    cues, buf = [], []

    def flush():
        cues.append(Cue(buf[0][0], buf[-1][1], " ".join(x[2].strip() for x in buf),
                        tuple((s, e, w.strip()) for s, e, w in buf)))

    for w in words:
        if buf and (len(buf) >= MAX_WORDS or w[1] - buf[0][0] > MAX_LINE_SEC or buf[-1][2].rstrip()[-1:] in ".!?…,"):
            flush()
            buf = []
        buf.append(w)
    if buf:
        flush()
    return cues


def cues_from_lines(lines: list[str], durations: list[float]) -> list[Cue]:
    """Câu thứ i đọc trong khoảng [Σd<i, Σd≤i]; thời điểm từng từ chia theo số ký tự (đủ khớp cho phụ đề)."""
    words, t = [], 0.0
    for line, d in zip(lines, durations, strict=True):
        toks = line.split()
        weights = [len(x) + 1 for x in toks]
        total, acc = sum(weights) or 1, t
        for tok, wgt in zip(toks, weights):
            step = d * wgt / total
            words.append((acc, acc + step, tok))
            acc += step
        t += d
    return group_words(words)


def load_audio_16k(audio: Path):
    """Giải mã bằng FFmpeg đóng gói kèm → float32 mono 16 kHz (không phụ thuộc API PyAV)."""
    import subprocess

    import numpy as np

    from .ffmpeg_cmd import NO_WINDOW
    from .paths import tool

    p = subprocess.run([str(tool("ffmpeg")), "-hide_banner", "-loglevel", "error", "-i", str(audio),
                        "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True, creationflags=NO_WINDOW)
    if p.returncode != 0:
        raise RuntimeError(f"FFmpeg không giải mã được audio {audio.name}: {p.stderr.decode(errors='replace')[-400:]}")
    return np.frombuffer(p.stdout, dtype=np.float32)


def transcribe(audio: Path, model_dir: Path, log=print) -> list[Cue]:
    from faster_whisper import WhisperModel

    if not (model_dir / "model.bin").is_file():
        raise FileNotFoundError(f"Không tìm thấy model Whisper tại {model_dir}")
    model = WhisperModel(str(model_dir), device="cpu", compute_type="int8")
    segments, _ = model.transcribe(load_audio_16k(audio), language="vi", word_timestamps=True, beam_size=5)
    words = [(w.start, w.end, w.word) for seg in segments for w in (seg.words or [])]
    if not words:
        raise RuntimeError(f"Whisper không nhận được lời nói nào trong {audio.name}.")
    cues = group_words(words)
    log(f"Phụ đề: {len(cues)} dòng từ {audio.name}")
    return cues


def _ts(t: float, ass: bool) -> str:
    h, rem = divmod(t, 3600)
    m, s = divmod(rem, 60)
    if ass:
        return f"{int(h)}:{int(m):02d}:{s:05.2f}"
    return f"{int(h):02d}:{int(m):02d}:{int(s):02d},{int(round((s % 1) * 1000)) % 1000:03d}"


def write_srt(cues: list[Cue], path: Path) -> Path:
    lines = [f"{i}\n{_ts(c.start, False)} --> {_ts(c.end, False)}\n{c.text}\n" for i, c in enumerate(cues, 1)]
    path.write_text("\n".join(lines), encoding="utf-8")
    return path


def _esc(text: str) -> str:
    return re.sub(r"[{}\\]", "", text.replace("\n", " "))


def write_ass(cues: list[Cue], path: Path, width: int, height: int, font_size: int = 64,
              position: str = "bottom", tiktok: bool = False, hook: str | None = None) -> Path:
    """tiktok=True: chữ đậm viền dày, từ đang đọc màu vàng. hook: chữ to trên đầu video HOOK_SEC giây đầu."""
    scale = width / 1080
    align = {"bottom": 2, "middle": 5, "top": 8}[position]
    margin_v = int(height * 0.18) if position != "middle" else 0
    size, outline = int(font_size * scale * (1.15 if tiktok else 1)), max(2, int((6 if tiktok else 4) * scale))
    hook_size = int(font_size * 1.35 * scale)
    head = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Arial,{size},&H00FFFFFF,&H00FFFFFF,&H00000000,&H64000000,-1,0,0,0,100,100,0,0,1,{outline},1,{align},{int(60 * scale)},{int(60 * scale)},{margin_v},1
Style: Hook,Arial,{hook_size},&H00FFFFFF,&H00FFFFFF,&H00000000,&HC8E6464F,-1,0,0,0,100,100,0,0,3,{int(18 * scale)},0,8,{int(70 * scale)},{int(70 * scale)},{int(height * 0.12)},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for c in cues:
        if tiktok and c.words:  # mỗi từ 1 sự kiện: cả dòng trắng, từ đang đọc vàng
            toks = [_esc(w).upper() for _, _, w in c.words]  # viết hoa chữ, KHÔNG viết hoa mã màu \c
            for k, (s, e, _) in enumerate(c.words):
                text = " ".join(f"{{\\c&H00F0FF&}}{t}{{\\c&HFFFFFF&}}" if j == k else t for j, t in enumerate(toks))
                end = c.words[k + 1][0] if k + 1 < len(c.words) else c.end
                events.append(f"Dialogue: 0,{_ts(s, True)},{_ts(end, True)},Default,,0,0,0,,{text}")
        else:
            events.append(f"Dialogue: 0,{_ts(c.start, True)},{_ts(c.end, True)},Default,,0,0,0,,{_esc(c.text)}")
    if hook:
        events.append(f"Dialogue: 1,{_ts(0, True)},{_ts(HOOK_SEC, True)},Hook,,0,0,0,,{_esc(hook).upper()}")
    path.write_text(head + "\n".join(events) + "\n", encoding="utf-8-sig")
    return path
