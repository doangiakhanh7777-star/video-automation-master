"""Cài đặt người dùng, lưu JSON trong %LOCALAPPDATA%\\ClipForge916\\settings.json."""
import json
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from .paths import data_dir

RESOLUTIONS: dict[str, tuple[int, int]] = {
    "1080p (1080×1920)": (1080, 1920),
    "2K (1440×2560)": (1440, 2560),
    "4K (2160×3840)": (2160, 3840),
}
ENCODERS = ("auto", "h264_nvenc", "libx264")
TTS_MODELS = ("eleven_v3", "eleven_flash_v2_5", "eleven_turbo_v2_5")
LLM_PROVIDERS = ("gemini", "openai")
# (model chính, model dự phòng) mặc định khi chọn / đổi nhà cung cấp
DEFAULT_MODELS = {"gemini": ("gemini-3.6-flash", "gemini-3.5-flash"), "openai": ("gpt-4o-mini", "gpt-4.1-mini")}
SUB_POSITIONS = ("bottom", "middle", "top")
FILLER_LEVELS = ("Tắt", "Ít", "Vừa", "Nhiều")
DEFAULT_FILLERS = ["đèo mẹ", "đéo má", "đẹo móe", "trời quơi"]


@dataclass
class Settings:
    encoder: str = "auto"
    elevenlabs_key: str = ""
    elevenlabs_voice_id: str = ""
    elevenlabs_model: str = "eleven_v3"
    llm_provider: str = "gemini"
    llm_key: str = ""
    llm_model: str = "gemini-3.6-flash"  # 2.5-flash đã ngừng cấp; 3.7/3.8-flash hay quá tải (kiểm tra 30/11/2026)
    llm_fallback_model: str = "gemini-3.5-flash"  # dùng khi model chính vẫn quá tải (503/429) sau khi thử lại; trống = tắt
    llm_base_url: str = "https://api.openai.com/v1"
    similarity_threshold: float = 0.6
    whisper_model_dir: str = ""  # trống = dùng model đóng gói kèm
    sub_font_size: int = 64  # px ở chuẩn 1080 ngang, tự nhân theo độ phân giải
    sub_position: str = "bottom"
    output_dir: str = str(Path.home() / "Videos" / "ClipForge")  # thư mục gốc; video xuất vào <gốc>/<danh mục>
    # v1.1
    shuffle_order: bool = True
    min_order_diff: float = 0.6
    spread_sources: bool = True
    clip_seconds: int = 30
    words_per_sec: float = 2.8  # tự đo lại sau mỗi lần đọc giọng
    voice_speed: float = 1.0
    filler_words: list[str] = field(default_factory=lambda: list(DEFAULT_FILLERS))
    filler_level: str = "Ít"
    review_scripts: bool = False  # v1.2: mặc định KHÔNG duyệt kịch bản (thay skip_review)
    hook_text: bool = True
    tiktok_subs: bool = True
    music_volume: float = 0.2
    selected_styles: list[str] = field(default_factory=lambda: ["Chồng – vợ lầy", "Bạn thân tao – mày"])
    custom_styles: list[str] = field(default_factory=list)  # mỗi dòng "Tên: mô tả"
    last_category: str = "Chung"

    @staticmethod
    def path() -> Path:
        return data_dir() / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        p = cls.path()
        if not p.exists():
            return cls()
        raw = json.loads(p.read_text(encoding="utf-8"))  # JSON hỏng → để lỗi nổi lên cho UI báo
        known = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in raw.items() if k in known})

    def save(self) -> None:
        self.path().write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
