"""TTS: interface TTSProvider + ElevenLabs (REST qua httpx) + parser đánh dấu nhấn nhá."""
import math
import re
from pathlib import Path
from typing import Protocol

import httpx

from .net import APIError, post, request

PAUSE_RE = re.compile(r"\[pause:\s*([\d.]+)\s*s?\]", re.I)
# Chấp nhận dấu chấm/khoảng trắng thừa trong tag (vd "[smile.]", "[ excited ]") → chuẩn hóa thành [smile].
TAG_RE = re.compile(r"\[\s*([a-zA-Z][a-zA-Z \-]{0,30}?)[\s.]*\]")
CHUNK_CHARS = 2500
V3_MODELS = {"eleven_v3"}  # kiểm tra 30/11/2026: v3 bỏ qua voice_settings.speed → chỉnh tốc độ bằng FFmpeg atempo


HALF_RATE_MODELS = {"eleven_flash_v2_5", "eleven_turbo_v2_5", "eleven_flash_v2", "eleven_turbo_v2"}
SUB_URL = "https://api.elevenlabs.io/v1/user/subscription"


def speed_via_api(model: str) -> bool:
    return model not in V3_MODELS


def credit_cost(text: str, model: str) -> int:
    """Credit ElevenLabs cho 1 lần đọc: tính theo ký tự chữ, tag [..] không tính (kiểm thật 30/11/2026:
    câu 49 ký tự + tag [surprised] → 49 credit). flash/turbo: 0,5 credit/ký tự."""
    return math.ceil(len(plain_text(text)) * (0.5 if model in HALF_RATE_MODELS else 1))


class TTSError(RuntimeError):
    pass


class TTSProvider(Protocol):
    def synthesize(self, text: str, out_path: Path) -> Path: ...


def _tidy(text: str) -> str:
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return text.strip()


def plain_text(marked: str) -> str:
    """Bỏ toàn bộ đánh dấu → văn bản thuần (để so khớp nội dung)."""
    return _tidy(TAG_RE.sub(" ", PAUSE_RE.sub(" ", marked)))


def to_provider_markup(marked: str, model: str) -> str:
    """Đổi đánh dấu trung lập sang cú pháp của model ElevenLabs.
    - eleven_v3: giữ audio tag [excited]...; ngắt nghỉ → dấu '…' (v3 không hỗ trợ <break>).
    - v2.5 (flash/turbo): ngắt nghỉ → <break time="Xs" /> (≤3s); bỏ tag cảm xúc (model sẽ đọc thành chữ)."""
    if model in V3_MODELS:
        out = PAUSE_RE.sub(lambda m: " … … " if float(m.group(1)) >= 1.0 else " … ", marked)
        out = TAG_RE.sub(lambda m: f"[{m.group(1).strip().lower()}]", out)
    else:
        out = PAUSE_RE.sub(lambda m: f' <break time="{min(float(m.group(1)), 3.0):.1f}s" /> ', marked)
        out = TAG_RE.sub(" ", out)
    return _tidy(out)


def chunk_text(text: str, limit: int = CHUNK_CHARS) -> list[str]:
    if len(text) <= limit:
        return [text]
    parts = re.split(r"(?<=[.!?…\n])\s+", text)
    chunks, cur = [], ""
    for p in parts:
        if len(p) > limit:
            raise TTSError(f"Một câu dài {len(p)} ký tự vượt giới hạn {limit} — hãy thêm dấu chấm câu.")
        if len(cur) + len(p) + 1 > limit:
            chunks.append(cur.strip())
            cur = ""
        cur += p + " "
    if cur.strip():
        chunks.append(cur.strip())
    return chunks


def list_voices(api_key: str, client: httpx.Client | None = None) -> list[tuple[str, str]]:
    """[(tên giọng, voice_id)] — dùng để kiểm tra key và cho người dùng chọn giọng."""
    if not api_key:
        raise TTSError("Chưa nhập ElevenLabs API key.")
    client = client or httpx.Client(timeout=30)
    try:
        resp = request(client, "GET", "https://api.elevenlabs.io/v1/voices", service="ElevenLabs",
                       headers={"xi-api-key": api_key})
    except APIError as e:
        raise TTSError(str(e)) from e
    voices = resp.json().get("voices")
    if voices is None:
        raise TTSError(f"ElevenLabs trả về dữ liệu lạ: {resp.text[:200]}")
    return [(v.get("name", "?"), v["voice_id"]) for v in voices]


def credits_left(api_key: str, client: httpx.Client | None = None) -> int | None:
    """Credit còn lại của tài khoản; None = key bị giới hạn quyền, không đọc được gói (thiếu User → Read)."""
    try:
        resp = request(client or httpx.Client(timeout=30), "GET", SUB_URL, service="ElevenLabs",
                       headers={"xi-api-key": api_key})
    except APIError as e:
        if e.code == "missing_permissions":
            return None
        raise TTSError(str(e)) from e
    d = resp.json()
    try:
        return int(d["character_limit"]) - int(d["character_count"])
    except (KeyError, TypeError, ValueError) as e:
        raise TTSError(f"ElevenLabs trả dữ liệu credit lạ: {str(d)[:200]}") from e


class ElevenLabsTTS:
    URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice}?output_format=mp3_44100_128"

    def __init__(self, api_key: str, voice_id: str, model_id: str = "eleven_v3", client: httpx.Client | None = None,
                 speed: float = 1.0):
        if not api_key:
            raise TTSError("Chưa nhập ElevenLabs API key trong Cài đặt.")
        if not voice_id:
            raise TTSError("Chưa nhập ElevenLabs Voice ID trong Cài đặt.")
        if not 0.7 <= speed <= 1.2:
            raise TTSError(f"Tốc độ đọc {speed} ngoài khoảng ElevenLabs cho phép (0.7–1.2).")
        self.api_key, self.voice_id, self.model_id, self.speed = api_key, voice_id, model_id, speed
        self.client = client or httpx.Client(timeout=180)

    def synthesize(self, text: str, out_path: Path) -> Path:
        audio = b""
        for chunk in chunk_text(text):
            body = {"text": chunk, "model_id": self.model_id}
            if self.model_id not in V3_MODELS:
                body["language_code"] = "vi"
            if self.speed != 1.0 and speed_via_api(self.model_id):
                body["voice_settings"] = {"speed": self.speed}
            try:
                resp = post(self.client, self.URL.format(voice=self.voice_id), service="ElevenLabs",
                            headers={"xi-api-key": self.api_key, "Accept": "audio/mpeg"}, json=body)
            except APIError as e:
                raise TTSError(str(e)) from e
            if not resp.headers.get("content-type", "").startswith("audio"):
                raise TTSError(f"ElevenLabs không trả về audio: {resp.text[:200]}")
            audio += resp.content  # các khung MP3 nối trực tiếp được
        out_path.write_bytes(audio)
        return out_path
