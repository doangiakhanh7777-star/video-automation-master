# PyInstaller spec — onedir (khởi động nhanh, Inno Setup đóng gói thành 1 file Setup)
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

ROOT = Path(SPECPATH)
FF = ROOT / "vendor" / "ffmpeg"
WH = ROOT / "vendor" / "whisper-small"

ASSETS = [ROOT / "assets" / n for n in ("icon.ico", "arrow_up.png", "arrow_down.png")]
for f in (FF / "ffmpeg.exe", FF / "ffprobe.exe", WH / "model.bin", *ASSETS):
    if not f.is_file():
        raise SystemExit(f"Thiếu file cần đóng gói: {f}")

datas = [
    (str(FF / "ffmpeg.exe"), "vendor/ffmpeg"),
    (str(FF / "ffprobe.exe"), "vendor/ffmpeg"),
    *[(str(f), "assets") for f in ASSETS],
    (str(ROOT / "clipforge" / "voice_tags.json"), "clipforge"),  # thư viện tag giọng Adam
    (str(ROOT / "clipforge" / "script_styles.json"), "clipforge"),  # phong cách kịch bản
]
datas += [(str(WH / n), "vendor/whisper-small") for n in ("model.bin", "config.json", "tokenizer.json", "vocabulary.txt")]
datas += collect_data_files("faster_whisper")
binaries = collect_dynamic_libs("ctranslate2")

a = Analysis(
    ["main.py"],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    hiddenimports=[],
    excludes=["tkinter", "matplotlib", "pandas", "onnxruntime",  # onnxruntime chỉ dùng cho VAD, app không bật
"PySide6.QtWebEngineCore", "PySide6.QtQml", "PySide6.QtQuick",
              "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtPdf"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="ClipForge916",
    icon=str(ROOT / "assets" / "icon.ico"),
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="ClipForge916", upx=False)
