"""Tách rõ: file đóng gói (read-only, _MEIPASS) và dữ liệu ghi (%LOCALAPPDATA%\\ClipForge916)."""
import os
import shutil
import sys
from pathlib import Path

APP_NAME = "ClipForge916"

# Khi chạy từ PyInstaller: sys._MEIPASS; khi chạy source: thư mục gốc dự án.
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def data_dir() -> Path:
    override = os.environ.get("CLIPFORGE_DATA_DIR")
    base = Path(override) if override else Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local")) / APP_NAME
    base.mkdir(parents=True, exist_ok=True)
    return base


def tool(name: str) -> Path:
    """Trả về đường dẫn ffmpeg/ffprobe: ưu tiên bản đóng gói kèm, sau đó PATH. Không có → lỗi rõ ràng."""
    bundled = BUNDLE_DIR / "vendor" / "ffmpeg" / f"{name}.exe"
    if bundled.is_file():
        return bundled
    found = shutil.which(name)
    if found:
        return Path(found)
    raise FileNotFoundError(
        f"Không tìm thấy {name}.exe. Đã tìm ở {bundled} và trong PATH. "
        "Hãy cài lại ClipForge hoặc thêm FFmpeg vào PATH."
    )


def bundled_whisper_model() -> Path:
    return BUNDLE_DIR / "vendor" / "whisper-small"
