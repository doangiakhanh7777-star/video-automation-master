"""Giao diện PySide6 tiếng Việt: thanh điều hướng theo bước, thẻ bo tròn, ô nhập màu nổi bật."""
import os
import threading
import traceback
from pathlib import Path

from PySide6.QtCore import QThread, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette
from PySide6.QtWidgets import (
    QAbstractItemView, QAbstractSpinBox, QApplication, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox,
    QDoubleSpinBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSizePolicy,
    QSpinBox, QStackedWidget, QTabWidget, QVBoxLayout, QWidget,
)

from . import __version__
from . import ffmpeg_cmd as fc
from .db import Cache
from .llm import LLMConfig, chat, list_models
from .ident import identify
from .paths import BUNDLE_DIR, bundled_whisper_model, tool
from .pipeline import Cancelled, Job, run_job, similar_job
from .scenescript import custom_styles, styles
from .scenes import SceneParams
from .settings import DEFAULT_MODELS, ENCODERS, FILLER_LEVELS, LLM_PROVIDERS, RESOLUTIONS, SUB_POSITIONS, TTS_MODELS, Settings
from .shuffle import OrderOpts
from .subtitles import transcribe
from .textsim import words
from .tts import list_voices, plain_text

VIDEO_EXT = {".mp4", ".mov", ".mkv", ".avi", ".webm"}
VIDEO_FILTER = "Video (*.mp4 *.mov *.mkv *.avi *.webm)"
AUDIO_FILTER = "Âm thanh (*.mp3 *.wav *.m4a)"
ACCENT = "#6366f1"

QSS = """
* { font-family: "Segoe UI"; font-size: 10pt; color: #1f2937; }
#root { background: #f4f6fb; }
#sidebar { background: #ffffff; border-right: 1px solid #e6e8f0; }
#brand { font-size: 17pt; font-weight: 700; color: #4f46e5; }
#brandSub { color: #8b90a0; font-size: 9pt; }
QPushButton#nav { text-align: left; padding: 11px 14px; border: none; border-radius: 12px;
    background: transparent; font-size: 10.5pt; color: #4b5563; }
QPushButton#nav:hover { background: #f1f3ff; }
QPushButton#nav:checked { background: #e0e7ff; color: #3730a3; font-weight: 600; }
#chip { background: #eef2ff; color: #4338ca; border-radius: 10px; padding: 8px 10px; font-size: 9pt; }
#pageTitle { font-size: 17pt; font-weight: 700; color: #111827; }
#pageDesc { color: #6b7280; font-size: 10pt; }
QFrame#card { background: #ffffff; border: 1px solid #e8ebf3; border-radius: 18px; }
QLabel#cardTitle { font-size: 11.5pt; font-weight: 600; color: #111827; }
QLabel#hint { color: #6b7280; font-size: 9pt; }
QLabel#field { color: #374151; font-weight: 600; }

QLineEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox {
    background: #eef2ff; border: 1.5px solid #c7d2fe; border-radius: 10px; padding: 7px 10px;
    selection-background-color: #6366f1; selection-color: white; color: #1e1b4b; }
QLineEdit:hover, QPlainTextEdit:hover, QAbstractSpinBox:hover, QComboBox:hover { border-color: #818cf8; }
QLineEdit:focus, QPlainTextEdit:focus, QAbstractSpinBox:focus, QComboBox:focus {
    border: 2px solid #6366f1; background: #ffffff; }
QLineEdit:disabled, QComboBox:disabled, QAbstractSpinBox:disabled { background: #f3f4f6; border-color: #e5e7eb;
    color: #9ca3af; }
QAbstractSpinBox { padding-right: 30px; }
QAbstractSpinBox::up-button, QAbstractSpinBox::down-button { subcontrol-origin: border; width: 26px;
    border: none; background: #e0e7ff; }
QAbstractSpinBox::up-button { subcontrol-position: top right; border-top-right-radius: 9px; }
QAbstractSpinBox::down-button { subcontrol-position: bottom right; border-bottom-right-radius: 9px; }
QAbstractSpinBox::up-button:hover, QAbstractSpinBox::down-button:hover { background: #c7d2fe; }
QComboBox QAbstractItemView { background: white; border: 1px solid #c7d2fe; border-radius: 8px;
    selection-background-color: #e0e7ff; selection-color: #312e81; padding: 4px; }

QListWidget#videos { background: #f7f8ff; border: 2px dashed #a5b4fc; border-radius: 16px; padding: 8px; }
QListWidget#videos::item { padding: 9px 10px; border-radius: 10px; margin: 2px 0; }
QListWidget#videos::item:hover { background: #eef2ff; }
QListWidget#videos::item:selected { background: #e0e7ff; color: #312e81; }

QPushButton { background: #ffffff; border: 1.5px solid #dfe3ec; border-radius: 11px; padding: 8px 16px;
    color: #374151; }
QPushButton:hover { border-color: #a5b4fc; background: #f7f8ff; }
QPushButton:pressed { background: #eef2ff; }
QPushButton:disabled { color: #a1a7b5; background: #f3f4f6; border-color: #e5e7eb; }
QPushButton#primary { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366f1, stop:1 #a855f7);
    color: white; border: none; font-weight: 600; padding: 11px 28px; font-size: 11pt; border-radius: 13px; }
QPushButton#primary:hover { background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #7c7ff5, stop:1 #b874f9); }
QPushButton#primary:disabled { background: #c7d2fe; color: #eef2ff; }
QPushButton#soft { background: #eef2ff; border: none; color: #4338ca; font-weight: 600; }
QPushButton#soft:hover { background: #e0e7ff; }
QPushButton#danger { color: #dc2626; border-color: #fecaca; background: #fff7f7; }
QPushButton#danger:disabled { color: #d1a3a3; border-color: #f3e3e3; }
QPushButton#choice { text-align: left; padding: 12px 14px; border: 1.5px solid #e3e6ef; border-radius: 14px;
    background: #fafbff; color: #374151; }
QPushButton#choice:hover { border-color: #a5b4fc; }
QPushButton#choice:checked { border: 2px solid #6366f1; background: #eef2ff; color: #312e81; font-weight: 600; }
QPushButton#choice:disabled { color: #b0b5c2; background: #f6f7f9; }
QPushButton#seg { padding: 10px 0; border-radius: 12px; border: 1.5px solid #e3e6ef; background: #fafbff; }
QPushButton#seg:checked { border: 2px solid #6366f1; background: #eef2ff; color: #312e81; font-weight: 600; }

QCheckBox { spacing: 9px; color: #1f2937; }
QCheckBox::indicator { width: 18px; height: 18px; }
QProgressBar { background: #e8eaf2; border: none; border-radius: 8px; min-height: 16px; max-height: 16px;
    text-align: center; font-size: 8.5pt; color: #312e81; }
QProgressBar::chunk { border-radius: 8px;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #6366f1, stop:1 #a855f7); }
QPlainTextEdit#log { background: #161827; color: #d6d9e6; font-family: Consolas; font-size: 9pt;
    border: none; border-radius: 14px; padding: 8px; }
QScrollArea { border: none; background: transparent; }
QScrollArea > QWidget > QWidget { background: transparent; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 4px; }
QScrollBar::handle:vertical { background: #cfd4e6; border-radius: 4px; min-height: 30px; }
QScrollBar::add-line, QScrollBar::sub-line { height: 0; }
"""


class Task(QThread):
    """Chạy 1 hàm nền (kiểm tra key, dò GPU) để giao diện không bị đứng."""
    ok = Signal(object)
    fail = Signal(str)

    def __init__(self, fn):
        super().__init__()
        self.fn = fn

    def run(self):
        try:
            self.ok.emit(self.fn())
        except Exception as e:  # đưa lỗi lên giao diện, không nuốt
            self.fail.emit(f"{type(e).__name__}: {e}")


class Worker(QThread):
    progress = Signal(float, str)
    log = Signal(str, str)
    done = Signal(list)
    failed = Signal(str)
    review_request = Signal(list)

    def __init__(self, job: Job, settings: Settings):
        super().__init__()
        self.job, self.settings, self.cancel = job, settings, threading.Event()
        self.warnings: list[str] = []
        self._review_event, self._review_result = threading.Event(), None

    def review(self, scripts: list[str]) -> list[str]:
        """Gọi từ luồng nền: nhờ giao diện mở hộp duyệt, chờ người dùng bấm Đọc giọng / Hủy."""
        self._review_result = None
        self._review_event.clear()
        self.review_request.emit(scripts)
        while not self._review_event.wait(0.2):
            if self.cancel.is_set():
                break
        if self._review_result is None:
            raise Cancelled("Đã hủy ở bước duyệt kịch bản.")
        return self._review_result

    def answer_review(self, result: list[str] | None) -> None:
        self._review_result = result
        self._review_event.set()

    def run(self):
        cache = Cache()

        def log(level: str, msg: str):
            cache.log(level, msg)
            if level == "WARN":
                self.warnings.append(msg)
            self.log.emit(level, msg)

        try:
            outs = run_job(self.job, self.settings, self.progress.emit, log, self.cancel, self.review)
            self.done.emit([str(p) for p in outs])
        except Cancelled as e:
            log("WARN", str(e))
            self.failed.emit(str(e))
        except Exception as e:  # báo lên UI đầy đủ, không nuốt lỗi
            log("ERROR", traceback.format_exc())
            self.failed.emit(f"{type(e).__name__}: {e}")
        finally:
            cache.close()


class VideoList(QListWidget):
    """Danh sách video, hỗ trợ kéo & thả file từ Explorer."""
    changed = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("videos")
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DropOnly)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setMinimumHeight(220)

    def paths(self) -> list[Path]:
        return [Path(self.item(i).data(Qt.UserRole)) for i in range(self.count())]

    def add_paths(self, paths) -> None:
        existing = {str(p) for p in self.paths()}
        for p in map(Path, paths):
            if str(p) in existing or p.suffix.lower() not in VIDEO_EXT:
                continue
            it = QListWidgetItem(f"🎞   {p.name}")
            it.setData(Qt.UserRole, str(p))
            it.setToolTip(str(p))
            self.addItem(it)
            existing.add(str(p))
        self.changed.emit()

    def remove_selected(self) -> None:
        for it in self.selectedItems():
            self.takeItem(self.row(it))
        self.changed.emit()

    def clear_all(self) -> None:
        self.clear()
        self.changed.emit()

    def dragEnterEvent(self, e):
        e.acceptProposedAction() if e.mimeData().hasUrls() else e.ignore()

    def dragMoveEvent(self, e):
        e.acceptProposedAction() if e.mimeData().hasUrls() else e.ignore()

    def dropEvent(self, e):
        self.add_paths(u.toLocalFile() for u in e.mimeData().urls())
        e.acceptProposedAction()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.count():
            return
        p = QPainter(self.viewport())
        p.setPen(QColor("#7c83a6"))
        p.drawText(self.viewport().rect(), Qt.AlignCenter,
                   "📥\n\nKéo & thả video 9:16 vào đây\nhoặc bấm “Thêm video”")
        p.end()


def llm_model_mismatch(s: Settings) -> str | None:
    """Tên model không khớp nhà cung cấp (vd gemini-* khi chọn openai) → thông báo, ngược lại None."""
    for label_, name in (("Model", s.llm_model), ("Model dự phòng", s.llm_fallback_model)):
        if not name:
            continue
        if s.llm_provider == "openai" and name.startswith("gemini"):
            return f"{label_} “{name}” là model Gemini nhưng nhà cung cấp đang là openai. Chọn lại model rồi Lưu."
        if s.llm_provider == "gemini" and not name.startswith(("gemini", "gemma")):
            return f"{label_} “{name}” không phải model Gemini. Chọn lại model rồi Lưu."
    return None


class ReviewDialog(QDialog):
    """Duyệt / sửa kịch bản từng clip trước khi gửi ElevenLabs (tốn credit)."""

    def __init__(self, scripts: list[str], words_per_sec: float, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Duyệt kịch bản trước khi đọc giọng")
        self.resize(860, 600)
        lay = QVBoxLayout(self)
        lay.addWidget(label("Sửa trực tiếp nếu cần. Bấm “Đọc giọng” để gửi ElevenLabs (tốn credit), "
                            "“Hủy” để dừng job.", "hint"))
        tabs = QTabWidget()
        self.edits: list[QPlainTextEdit] = []
        for i, text in enumerate(scripts):
            w = QWidget()
            v = QVBoxLayout(w)
            e = QPlainTextEdit(text)
            info = label("", "hint")

            def upd(e=e, info=info):
                n = len(words(plain_text(e.toPlainText())))
                info.setText(f"{n} từ · ước tính ≈ {n / words_per_sec:.0f} giây")

            e.textChanged.connect(upd)
            upd()
            v.addWidget(e)
            v.addWidget(info)
            tabs.addTab(w, f"Clip {i + 1}")
            self.edits.append(e)
        lay.addWidget(tabs)
        bb = QDialogButtonBox()
        bb.addButton("🎙  Đọc giọng", QDialogButtonBox.AcceptRole)
        bb.addButton("Hủy", QDialogButtonBox.RejectRole)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)

    def texts(self) -> list[str]:
        return [e.toPlainText().strip() for e in self.edits]


# ---------- tiện ích dựng giao diện ----------
def card(title: str, hint: str = "") -> tuple[QFrame, QVBoxLayout]:
    f = QFrame()
    f.setObjectName("card")
    lay = QVBoxLayout(f)
    lay.setContentsMargins(20, 16, 20, 18)
    lay.setSpacing(10)
    t = QLabel(title)
    t.setObjectName("cardTitle")
    lay.addWidget(t)
    if hint:
        lay.addWidget(label(hint, "hint"))
    return f, lay


def label(text: str, name: str = "field") -> QLabel:
    lb = QLabel(text)
    lb.setObjectName(name)
    lb.setWordWrap(True)
    return lb


def button(text: str, name: str = "", fn=None, checkable: bool = False) -> QPushButton:
    b = QPushButton(text.replace("&", "&&"))  # '&' đơn bị Qt hiểu là phím tắt
    if name:
        b.setObjectName(name)
    b.setCheckable(checkable)
    b.setCursor(Qt.PointingHandCursor)
    if fn:
        b.clicked.connect(fn)
    return b


def dspin(lo: float, hi: float, val: float, step: float = 0.01, dec: int = 2) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setSingleStep(step)
    s.setValue(val)
    s.setFixedWidth(150)
    return s


def combo(items, current: str, editable: bool = False) -> QComboBox:
    c = QComboBox()
    c.setEditable(editable)
    c.addItems(list(items))
    c.setCurrentText(current)
    return c


def row(*widgets, stretch_first: bool = True) -> QWidget:
    w = QWidget()
    lay = QHBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(8)
    for i, x in enumerate(widgets):
        lay.addWidget(x, 1 if (i == 0 and stretch_first) else 0)
    return w


def grid_form(rows: list[tuple[str, QWidget, str]]) -> QWidget:
    """Lưới 2 cột: nhãn đậm + ô nhập, chú thích nhỏ bên dưới ô nhập."""
    w = QWidget()
    g = QGridLayout(w)
    g.setContentsMargins(0, 4, 0, 0)
    g.setHorizontalSpacing(16)
    g.setVerticalSpacing(4)
    r = 0
    for text, widget, hint in rows:
        g.addWidget(label(text), r, 0, Qt.AlignVCenter)
        fixed = isinstance(widget, (QAbstractSpinBox, QPushButton)) or widget.maximumWidth() < 10000
        g.addWidget(widget, r, 1, Qt.AlignLeft if fixed else Qt.Alignment())
        r += 1
        if hint:
            g.addWidget(label(hint, "hint"), r, 1)
            r += 1
        g.setRowMinimumHeight(r, 8)
        r += 1
    g.setColumnStretch(1, 1)
    g.setColumnMinimumWidth(0, 210)
    return w


def secret(value: str) -> tuple[QLineEdit, QWidget]:
    edit = QLineEdit(value)
    edit.setEchoMode(QLineEdit.Password)
    eye = button("👁", "soft", checkable=True)
    eye.setFixedWidth(44)
    eye.setToolTip("Hiện / ẩn")
    eye.toggled.connect(lambda on: edit.setEchoMode(QLineEdit.Normal if on else QLineEdit.Password))
    return edit, row(edit, eye)


def page(*cards: QWidget) -> QScrollArea:
    inner = QWidget()
    lay = QVBoxLayout(inner)
    lay.setContentsMargins(0, 0, 8, 0)
    lay.setSpacing(16)
    for c in cards:
        lay.addWidget(c)
    lay.addStretch(1)
    sc = QScrollArea()
    sc.setWidget(inner)
    sc.setWidgetResizable(True)
    return sc


PAGES = [
    ("🎬", "Video nguồn", "Thêm video 9:16 và chọn cách cắt cảnh. App tự bỏ cảnh đen, mờ, đứng yên."),
    ("🎙", "Âm thanh & Giọng AI", "Dùng file âm thanh có sẵn, tách tiếng từ video, hoặc để AI đọc kịch bản tiếng Việt."),
    ("📤", "Xuất video", "Chọn số lượng, độ phân giải (luôn 9:16) và phụ đề."),
    ("✨", "Chống trùng lặp", "Biến đổi nhẹ từng video và xáo trộn thứ tự các đoạn cắt."),
    ("🔁", "Làm clip tương tự", "Đưa vào 1 video app đã làm, chọn mức giống, app tự làm thêm các clip tương tự."),
    ("🔑", "API & Cài đặt", "Nhập API key ElevenLabs và LLM, chọn giọng đọc, chọn GPU/CPU."),
]
API_PAGE = 5


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f"ClipForge 9:16 — v{__version__}")
        self.resize(1260, 880)
        self.setMinimumSize(1020, 700)
        icon = BUNDLE_DIR / "assets" / "icon.ico"
        if icon.is_file():
            self.setWindowIcon(QIcon(str(icon)))
        self.worker: Worker | None = None
        self._tasks: list[Task] = []
        self.settings, settings_error = self._load_settings()
        self.db = Cache()
        self._loading = False

        root = QWidget()
        root.setObjectName("root")
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        h.addWidget(self._sidebar())

        main = QVBoxLayout()
        main.setContentsMargins(28, 22, 28, 18)
        main.setSpacing(14)
        self.page_title = label("", "pageTitle")
        self.page_desc = label("", "pageDesc")
        main.addWidget(self.page_title)
        main.addWidget(self.page_desc)
        self.stack = QStackedWidget()
        for build in (self._page_videos, self._page_audio, self._page_output, self._page_transform,
                      self._page_similar, self._page_api):
            self.stack.addWidget(build())
        main.addWidget(self.stack, 1)
        main.addWidget(self._bottom_bar())
        h.addLayout(main, 1)
        self.setCentralWidget(root)

        self._load_categories()
        self.go(0)
        self._sync()
        if settings_error:
            self.append_log("ERROR", settings_error)
            self.log_toggle.setChecked(True)
        try:
            ff = tool("ffmpeg")
            self.append_log("INFO", f"FFmpeg: {ff}")
            self._run_task(lambda: fc.nvenc_available(ff), self._show_gpu, lambda m: self.gpu_chip.setText("⚠ " + m))
        except FileNotFoundError as e:
            self.append_log("ERROR", str(e))
            self.gpu_chip.setText("⚠ Thiếu FFmpeg")
            self.log_toggle.setChecked(True)

    # ---------- khung ----------
    def _sidebar(self) -> QWidget:
        sb = QFrame()
        sb.setObjectName("sidebar")
        sb.setFixedWidth(240)
        lay = QVBoxLayout(sb)
        lay.setContentsMargins(16, 22, 16, 18)
        lay.setSpacing(6)
        lay.addWidget(label("ClipForge 9:16", "brand"))
        lay.addWidget(label(f"Cắt • Xáo trộn • Lồng tiếng AI   v{__version__}", "brandSub"))
        lay.addSpacing(14)
        lay.addWidget(label("Danh mục sản phẩm", "hint"))
        self.cat_box = QComboBox()
        self.cat_box.currentTextChanged.connect(self.switch_category)
        lay.addWidget(self.cat_box)
        btns = [button(t, "soft", fn) for t, fn in (("＋", self.add_category), ("✎", self.rename_category),
                                                    ("🗑", self.delete_category))]
        for b, tip in zip(btns, ("Thêm danh mục", "Đổi tên danh mục", "Xóa danh mục (không xóa file video)")):
            b.setToolTip(tip)
        lay.addWidget(row(*btns, stretch_first=False))
        lay.addSpacing(10)
        self.nav = QButtonGroup(self)
        self.nav.setExclusive(True)
        for i, (ico, name, _) in enumerate(PAGES):
            b = button(f"{ico}   {i + 1}. {name}" if i < API_PAGE else f"{ico}   {name}", "nav", checkable=True)
            self.nav.addButton(b, i)
            if i == API_PAGE:
                lay.addSpacing(10)
            lay.addWidget(b)
        self.nav.idClicked.connect(self.go)
        lay.addStretch(1)
        self.gpu_chip = label("⏳ Đang kiểm tra GPU…", "chip")
        lay.addWidget(self.gpu_chip)
        return sb

    def _bottom_bar(self) -> QWidget:
        f, lay = card("Tiến trình")
        f.findChild(QLabel, "cardTitle").hide()
        top = QHBoxLayout()
        self.btn_open = button("📂  Thư mục xuất", fn=lambda: os.startfile(self._output_dir()))
        self.log_toggle = button("📝  Nhật ký", checkable=True)
        self.btn_cancel = button("■  Hủy", "danger", self.cancel)
        self.btn_cancel.setEnabled(False)
        self.btn_start = button("▶   Bắt đầu xuất video", "primary", self.start)
        top.addWidget(self.btn_open)
        top.addWidget(self.log_toggle)
        top.addStretch(1)
        top.addWidget(self.btn_cancel)
        top.addWidget(self.btn_start)
        lay.addLayout(top)
        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setFormat("%p%")
        self.status = label("Sẵn sàng — thêm video và chọn âm thanh để bắt đầu.", "hint")
        lay.addWidget(self.progress)
        lay.addWidget(self.status)
        self.logbox = QPlainTextEdit()
        self.logbox.setObjectName("log")
        self.logbox.setReadOnly(True)
        self.logbox.setMaximumBlockCount(5000)
        self.logbox.setMinimumHeight(170)
        self.logbox.setVisible(False)
        self.log_toggle.toggled.connect(self.logbox.setVisible)
        lay.addWidget(self.logbox)
        return f

    # ---------- các trang ----------
    def _page_videos(self) -> QWidget:
        c1, l1 = card("Danh sách video nguồn", "Video đầu vào nên là 9:16. Có thể thêm nhiều video cùng lúc.")
        self.video_list = VideoList()
        self.video_list.changed.connect(self._sync)
        self.video_list.changed.connect(self._save_category_videos)
        self.video_count = label("Chưa có video", "hint")
        l1.addWidget(self.video_list)
        l1.addWidget(row(self.video_count,
                         button("＋  Thêm video", "soft", self.add_videos),
                         button("Xóa mục chọn", fn=self.video_list.remove_selected),
                         button("Xóa hết", fn=self.video_list.clear_all)))
        c2, l2 = card("Cắt & lọc cảnh")
        self.min_sec = dspin(0.5, 60, 2.0, 0.5, 1)
        self.max_sec = dspin(1.0, 120, 6.0, 0.5, 1)
        self.cut_thr = dspin(5, 60, 27, 1, 0)
        self.static_thr = dspin(0.0, 20, 1.0, 0.1, 1)
        l2.addWidget(grid_form([
            ("Mỗi cảnh dài tối thiểu (giây)", self.min_sec, "Cảnh ngắn hơn mức này sẽ bị bỏ."),
            ("Mỗi cảnh dài tối đa (giây)", self.max_sec, "Cảnh dài hơn sẽ được chia đều thành nhiều đoạn."),
            ("Độ nhạy phát hiện chuyển cảnh", self.cut_thr, "Thấp = cắt nhiều cảnh hơn. Mặc định 27."),
            ("Ngưỡng lọc cảnh đứng yên", self.static_thr, "Cao = lọc mạnh hơn các cảnh ít chuyển động."),
        ]))
        return page(c1, c2)

    def _page_audio(self) -> QWidget:
        c1, l1 = card("Chọn nguồn âm thanh")
        self.rb_file = button("🎵  Âm thanh có sẵn\nFile .mp3 / .wav / .m4a", "choice", checkable=True)
        self.rb_video = button("🎞  Tách tiếng từ video\nLấy âm thanh gốc của 1 video", "choice", checkable=True)
        self.rb_tts = button("🤖  Giọng AI tiếng Việt\nElevenLabs đọc kịch bản", "choice", checkable=True)
        self.mode_group = QButtonGroup(self)
        for i, b in enumerate((self.rb_file, self.rb_video, self.rb_tts)):
            b.setMinimumHeight(64)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            self.mode_group.addButton(b, i)
        self.rb_file.setChecked(True)
        self.mode_group.idToggled.connect(lambda *_: self._sync())
        l1.addWidget(row(self.rb_file, self.rb_video, self.rb_tts, stretch_first=False))

        self.file_card, l2 = card("File âm thanh")
        self.audio_path = QLineEdit()
        self.audio_path.setPlaceholderText("Chọn file…")
        l2.addWidget(row(self.audio_path, button("Chọn file…", "soft", self.browse_audio)))

        self.script_card, l3 = card(
            "Giọng AI theo cảnh",
            "App dựng thứ tự cảnh trước, AI xem từng cảnh rồi viết MỖI CẢNH 1 CÂU ngắn đúng thứ đang hiện. "
            "Cảnh dài đúng bằng câu đọc. Giọng đọc và API key chỉnh ở mục 🔑 API & Cài đặt.")
        st = self.settings
        self.info_topic = QLineEdit()
        self.info_topic.setPlaceholderText("Ví dụ: Bình giữ nhiệt Fanhouse 700ml / Mẹo nấu ăn nhanh / Review xe máy…")
        self.info_facts = QPlainTextEdit()
        self.info_facts.setPlaceholderText("Điểm nổi bật, giá, khuyến mãi… (mỗi ý 1 dòng). AI chỉ dùng thông tin ở đây, "
                                           "không bịa thêm.")
        self.info_facts.setMaximumHeight(110)
        self.info_cta = QLineEdit()
        self.info_cta.setPlaceholderText("Câu kêu gọi cuối video, ví dụ: bấm giỏ hàng góc trái / follow để xem tập sau")
        self.style_list = QListWidget()
        self.style_list.setMinimumHeight(190)
        self.custom_style_box = QPlainTextEdit("\n".join(st.custom_styles))
        self.custom_style_box.setPlaceholderText("Mỗi dòng 1 phong cách:  Tên: mô tả cách nói, xưng hô, câu mở đầu…")
        self.custom_style_box.setMaximumHeight(80)
        self.custom_style_box.textChanged.connect(lambda: self._fill_styles(self._checked_styles()))
        self._fill_styles(st.selected_styles)
        self.script = QPlainTextEdit()
        self.script.setPlaceholderText("Không bắt buộc. Dán kịch bản cũ / ý tưởng, AI lấy ý rồi viết lại theo cảnh.")
        self.script.setMinimumHeight(110)
        self.script_count = label("0 ký tự", "hint")
        self.script.textChanged.connect(lambda: self.script_count.setText(f"{len(self.script.toPlainText())} ký tự"))
        self.chk_emph = QCheckBox("AI thêm biểu cảm giọng Adam (tag cảm xúc) và từ đệm")
        self.chk_emph.setChecked(True)
        self.chk_hook = QCheckBox("Chữ hook to trên đầu video 2–3 giây đầu (AI viết)")
        self.chk_hook.setChecked(st.hook_text)
        self.clip_sec = QSpinBox()
        self.clip_sec.setRange(5, 180)
        self.clip_sec.setSuffix(" giây")
        self.clip_sec.setValue(self.settings.clip_seconds)
        self.clip_sec.setFixedWidth(150)
        l3.addWidget(grid_form([
            ("Thời lượng clip", self.clip_sec, "Độ dài dự kiến; video thực tế dài đúng bằng giọng đọc."),
            ("Chủ đề / sản phẩm", self.info_topic, "Lưu riêng theo danh mục đang chọn."),
            ("Thông tin chính", self.info_facts, ""),
            ("Kêu gọi cuối video", self.info_cta, "Để trống = AI tự chọn câu kêu gọi hợp phong cách."),
            ("Phong cách", self.style_list, "Tick nhiều kiểu → mỗi clip một kiểu (xoay vòng) cho đỡ trùng."),
            ("Phong cách tự thêm", self.custom_style_box, ""),
            ("Kịch bản gốc", self.script, ""),
        ]))
        l3.addWidget(row(self.chk_emph, self.script_count))
        l3.addWidget(self.chk_hook)
        l3.addWidget(button("🔑  Mở API & Cài đặt", "soft", lambda: self.go(API_PAGE)), 0, Qt.AlignLeft)
        return page(c1, self.file_card, self.script_card)

    def _page_output(self) -> QWidget:
        c1, l1 = card("Số lượng video")
        self.count = QSpinBox()
        self.count.setRange(1, 100)
        self.count.setFixedWidth(150)
        self.count.valueChanged.connect(lambda *_: self._sync())
        l1.addWidget(grid_form([("Số video cần xuất (N)", self.count, "")]))
        self.rb_shared = button("🔁  Dùng chung âm thanh\nCả N video dùng cùng 1 âm thanh / kịch bản", "choice",
                                checkable=True)
        self.rb_variant = button("📝  Biến tấu kịch bản\nClip 1 giữ gốc, clip 2..N do AI viết lại, không trùng",
                                 "choice", checkable=True)
        grp = QButtonGroup(self)
        for b in (self.rb_shared, self.rb_variant):
            b.setMinimumHeight(64)
            b.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            grp.addButton(b)
        self.rb_shared.setChecked(True)
        self.variant_hint = label("Chọn giữa 2 cách này khi dùng âm thanh có sẵn / tách từ video. "
                                  "Giọng AI theo cảnh: mỗi clip tự có lời riêng theo cảnh của nó.", "hint")
        l1.addWidget(row(self.rb_shared, self.rb_variant, stretch_first=False))
        l1.addWidget(self.variant_hint)

        c2, l2 = card("Độ phân giải", "Luôn khóa tỷ lệ 9:16, thấp nhất 1080p.")
        self.res_group = QButtonGroup(self)
        self.res_buttons = []
        for i, name in enumerate(RESOLUTIONS):
            b = button(name, "seg", checkable=True)
            self.res_group.addButton(b, i)
            self.res_buttons.append(b)
        self.res_buttons[0].setChecked(True)
        l2.addWidget(row(*self.res_buttons, stretch_first=False))

        c3, l3 = card("Phụ đề tự động", "Giọng AI: lấy đúng chữ từ kịch bản. Âm thanh có sẵn: nhận dạng offline (Whisper).")
        self.chk_subs = QCheckBox("Bật phụ đề")
        self.chk_tiktok = QCheckBox("Kiểu TikTok: chữ to đậm, tô màu vàng từng chữ đang đọc")
        self.chk_tiktok.setChecked(self.settings.tiktok_subs)
        self.sub_font = QSpinBox()
        self.sub_font.setRange(20, 160)
        self.sub_font.setValue(self.settings.sub_font_size)
        self.sub_font.setFixedWidth(150)
        self.sub_pos = combo(SUB_POSITIONS, self.settings.sub_position)
        self.sub_pos.setFixedWidth(220)
        l3.addWidget(self.chk_subs)
        self.sub_opts = grid_form([("Kiểu chữ", self.chk_tiktok, ""),
                                   ("Cỡ chữ (chuẩn 1080p)", self.sub_font, ""),
                                   ("Vị trí", self.sub_pos, "bottom = dưới, middle = giữa, top = trên")])
        l3.addWidget(self.sub_opts)
        self.chk_subs.toggled.connect(self.sub_opts.setEnabled)
        self.sub_opts.setEnabled(False)

        cm, lm = card("Nhạc nền", "Nhạc lặp cho đủ độ dài, tự vặn nhỏ khi có giọng đọc. Để trống = không có nhạc.")
        self.music_path = QLineEdit()
        self.music_path.setPlaceholderText("Chọn file nhạc .mp3 / .wav / .m4a…")
        self.music_vol = QSpinBox()
        self.music_vol.setRange(5, 100)
        self.music_vol.setSuffix(" %")
        self.music_vol.setValue(round(self.settings.music_volume * 100))
        self.music_vol.setFixedWidth(150)
        lm.addWidget(row(self.music_path, button("Chọn…", "soft", self.browse_music),
                         button("Bỏ", fn=self.music_path.clear)))
        lm.addWidget(grid_form([("Âm lượng nhạc", self.music_vol, "So với giọng đọc. Gợi ý 15–25%.")]))

        c4, l4 = card("Thư mục lưu video")
        self.out_dir = QLineEdit(self.settings.output_dir)
        l4.addWidget(row(self.out_dir, button("Chọn…", "soft", self.browse_out)))

        cq, lq = card("Hàng đợi nhiều danh mục",
                      "Chỉnh xong cấu hình của 1 danh mục → bấm Thêm. Đổi danh mục, chỉnh tiếp, Thêm. "
                      "Cuối cùng bấm Chạy hàng đợi để app xuất lần lượt (để qua đêm).")
        self.queue_list = QListWidget()
        self.queue_list.setMinimumHeight(110)
        self.queue: list[tuple[str, Job]] = []
        self._queue_running, self._queue_report = False, []
        self.btn_queue_run = button("▶  Chạy hàng đợi", "primary", self.run_queue)
        lq.addWidget(self.queue_list)
        lq.addWidget(row(button("＋  Thêm cấu hình hiện tại", "soft", self.add_to_queue),
                         button("Xóa mục chọn", fn=self.remove_from_queue), self.btn_queue_run, stretch_first=False))
        return page(c1, c2, c3, cm, c4, cq)

    def _page_transform(self) -> QWidget:
        c1, l1 = card("Biến đổi nhẹ cho từng video",
                      "Bật mục nào thì mỗi video lấy ngẫu nhiên một giá trị trong khoảng [từ → đến].")
        self.flip = QCheckBox("Lật ngang hình (horizontal flip)")
        l1.addWidget(self.flip)
        g = QGridLayout()
        g.setHorizontalSpacing(14)
        g.setVerticalSpacing(10)
        g.addWidget(label("Từ", "hint"), 0, 1)
        g.addWidget(label("Đến", "hint"), 0, 2)
        self.tf = {}
        rows = [("speed", "Tốc độ", 1.0, 1.2, 1.01, 1.05, True, "1.00 = giữ nguyên"),
                ("brightness", "Độ sáng", -0.2, 0.2, -0.03, 0.03, False, "0 = giữ nguyên"),
                ("contrast", "Tương phản", 0.8, 1.2, 0.97, 1.06, False, "1.00 = giữ nguyên"),
                ("saturation", "Độ bão hòa màu", 0.7, 1.4, 0.95, 1.12, False, "1.00 = giữ nguyên"),
                ("zoom", "Phóng to nhẹ", 1.0, 1.2, 1.0, 1.06, False, "1.00 = giữ nguyên")]
        for i, (key, text, lo, hi, a, b, on, hint) in enumerate(rows, 1):
            cb = QCheckBox(text)
            cb.setChecked(on)
            s1, s2 = dspin(lo, hi, a), dspin(lo, hi, b)
            for s in (s1, s2):
                s.setEnabled(on)
                cb.toggled.connect(s.setEnabled)
            g.addWidget(cb, i, 0)
            g.addWidget(s1, i, 1)
            g.addWidget(s2, i, 2)
            g.addWidget(label(hint, "hint"), i, 3)
            self.tf[key] = (cb, s1, s2)
        g.setColumnStretch(3, 1)
        l1.addLayout(g)

        st = self.settings
        c2, l2 = card("Thứ tự các đoạn cắt", "Mỗi video ghép cảnh theo thứ tự khác nhau để không trùng lặp.")
        self.chk_shuffle = QCheckBox("Xáo trộn thứ tự cảnh (tắt = giữ thứ tự thời gian của video nguồn)")
        self.chk_shuffle.setChecked(st.shuffle_order)
        self.min_diff = QSpinBox()
        self.min_diff.setRange(30, 95)
        self.min_diff.setSuffix(" %")
        self.min_diff.setValue(round(st.min_order_diff * 100))
        self.min_diff.setFixedWidth(150)
        self.chk_spread = QCheckBox("Không để 2 cảnh của cùng 1 video nguồn đứng liền nhau (khi đủ cảnh)")
        self.chk_spread.setChecked(st.spread_sources)
        for w in (self.min_diff, self.chk_spread):
            w.setEnabled(st.shuffle_order)
            self.chk_shuffle.toggled.connect(w.setEnabled)
        l2.addWidget(self.chk_shuffle)
        l2.addWidget(grid_form([("Độ khác nhau tối thiểu giữa các clip", self.min_diff,
                                 "Tính theo cảnh trùng và cặp cảnh liền kề trùng. Không đạt thì app ghi cảnh báo.")]))
        l2.addWidget(self.chk_spread)
        return page(c1, c2)

    def _page_similar(self) -> QWidget:
        c1, l1 = card("Video đã làm bằng ClipForge",
                      "Kéo thả hoặc chọn 1 video app đã xuất. App đọc lại cảnh, kịch bản, giọng và biến đổi của video đó.")
        self.sim_path = QLineEdit()
        self.sim_path.setPlaceholderText("Kéo thả video vào đây hoặc bấm Chọn…")
        self.btn_sim_analyze = button("🔍  Phân tích", "soft", self.analyze_similar)
        l1.addWidget(row(self.sim_path, button("Chọn…", "soft", self.browse_similar), self.btn_sim_analyze))
        self.sim_info = label("", "hint")
        self.btn_whisper_script = button("📝  Tái tạo kịch bản bằng Whisper", "soft", self.whisper_script)
        self.btn_whisper_script.hide()
        l1.addWidget(self.sim_info)
        l1.addWidget(self.btn_whisper_script, 0, Qt.AlignLeft)

        c2, l2 = card("Mức giống & số lượng")
        self.sim_visual, self.sim_script, self.sim_count = QSpinBox(), QSpinBox(), QSpinBox()
        for sp, lo, hi, val, suf in ((self.sim_visual, 0, 100, 70, " %"), (self.sim_script, 0, 100, 70, " %"),
                                     (self.sim_count, 1, 20, 3, " clip")):
            sp.setRange(lo, hi)
            sp.setValue(val)
            sp.setSuffix(suf)
            sp.setFixedWidth(150)
        l2.addWidget(grid_form([
            ("Độ giống hình", self.sim_visual, "100% = giữ nguyên cảnh và thứ tự; thấp = thay nhiều cảnh mới, đảo thứ tự."),
            ("Độ giống kịch bản", self.sim_script, "Chỉ áp dụng khi video gốc dùng Giọng AI."),
            ("Số clip cần làm", self.sim_count, ""),
        ]))
        self.btn_sim_start = button("🔁   Làm clip tương tự", "primary", self.start_similar)
        self.btn_sim_start.setEnabled(False)
        l2.addWidget(self.btn_sim_start, 0, Qt.AlignRight)
        self.sim_manifest: dict | None = None
        return page(c1, c2)

    def _page_api(self) -> QWidget:
        st = self.settings
        c1, l1 = card("🗣  ElevenLabs — giọng đọc AI", "Lấy API key tại elevenlabs.io → Profile → API Keys.")
        self.el_key, el_key_row = secret(st.elevenlabs_key)
        self.btn_voices = button("Kiểm tra key & tải giọng", "soft", self.load_voices)
        self.voice_pick = QComboBox()
        self.voice_pick.addItem("— bấm “Kiểm tra key & tải giọng” để chọn —")
        self.voice_pick.activated.connect(self._pick_voice)
        self.el_voice = QLineEdit(st.elevenlabs_voice_id)
        self.el_voice.setPlaceholderText("Voice ID (tự điền khi chọn giọng ở trên)")
        self.el_model = combo(TTS_MODELS, st.elevenlabs_model, editable=True)
        self.el_status = label("", "hint")
        l1.addWidget(grid_form([
            ("API key", el_key_row, ""),
            ("", self.btn_voices, ""),
            ("Chọn giọng", self.voice_pick, ""),
            ("Voice ID", self.el_voice, ""),
            ("Model", self.el_model, "eleven_v3: có cảm xúc. flash/turbo v2.5: nhanh, rẻ. Cả hai đều có tiếng Việt."),
        ]))
        l1.addWidget(self.el_status)

        cv, lv = card("🎭  Giọng đọc & từ đệm")
        self.voice_speed = dspin(0.7, 2.0, st.voice_speed, 0.05)
        self.filler_level = combo(FILLER_LEVELS, st.filler_level)
        self.filler_level.setFixedWidth(220)
        self.filler_words = QPlainTextEdit("\n".join(st.filler_words))
        self.filler_words.setMaximumHeight(110)
        self.chk_review = QCheckBox("Dừng lại cho tôi duyệt / sửa kịch bản trước khi đọc giọng (mặc định tắt)")
        self.chk_review.setChecked(st.review_scripts)
        lv.addWidget(grid_form([
            ("Tốc độ đọc", self.voice_speed, "0.70 → 2.00 (1.00 = bình thường). flash/turbo v2.5: ElevenLabs đọc "
             "trực tiếp tới 1.2, phần vượt app tăng bằng FFmpeg. eleven_v3: app chỉnh hoàn toàn bằng FFmpeg "
             "(giữ cao độ giọng). Trên 1.6 tiếng Việt bắt đầu khó nghe."),
            ("Mức chèn từ đệm", self.filler_level, "Ít ≈ 4 câu 1 từ · Vừa ≈ 2 câu 1 từ · Nhiều ≈ mỗi câu 1 từ."),
            ("Danh sách từ đệm", self.filler_words, "Mỗi dòng 1 từ/cụm. AI chỉ chèn từ trong danh sách này."),
        ]))
        lv.addWidget(self.chk_review)

        c2, l2 = card("🧠  LLM — nhấn nhá & biến tấu kịch bản", "Hỗ trợ Gemini API và mọi API tương thích OpenAI.")
        self.llm_provider = combo(LLM_PROVIDERS, st.llm_provider)
        self.llm_provider.setFixedWidth(220)
        self.llm_key, llm_key_row = secret(st.llm_key)
        self.llm_model = combo([st.llm_model], st.llm_model, editable=True)
        self.btn_models = button("Tải danh sách model", "soft", self.load_models)
        self.llm_fallback = combo([st.llm_fallback_model], st.llm_fallback_model, editable=True)
        self.llm_url = QLineEdit(st.llm_base_url)
        self.sim = dspin(0.2, 0.95, st.similarity_threshold, 0.05)
        self.btn_llm = button("Kiểm tra kết nối LLM", "soft", self.test_llm)
        self.llm_status = label("", "hint")
        self.llm_provider.currentTextChanged.connect(lambda *_: self._sync())
        self.llm_provider.currentTextChanged.connect(self._provider_changed)
        l2.addWidget(grid_form([
            ("Nhà cung cấp", self.llm_provider, "gemini = Google Gemini; openai = OpenAI hoặc dịch vụ tương thích"),
            ("API key", llm_key_row, ""),
            ("Model", row(self.llm_model, self.btn_models),
             "Bấm “Tải danh sách model” để chọn model key của bạn được dùng. Model đã bị Google ngừng cấp sẽ báo lỗi 404."),
            ("Model dự phòng", self.llm_fallback,
             "Khi model chính quá tải (503) hoặc hết quota (429) dù đã thử lại ~1 phút, app tự chuyển sang model này "
             "và ghi cảnh báo vào Nhật ký. Để trống = không dùng."),
            ("Base URL", self.llm_url, "Chỉ dùng cho openai / dịch vụ tương thích"),
            ("Độ giống tối đa giữa các bản", self.sim, "Bản biến tấu giống hơn mức này sẽ bị viết lại."),
            ("", self.btn_llm, ""),
        ]))
        l2.addWidget(self.llm_status)

        c3, l3 = card("⚙  Hệ thống")
        self.encoder = combo(ENCODERS, st.encoder)
        self.whisper = QLineEdit(st.whisper_model_dir)
        self.whisper.setPlaceholderText("Để trống = dùng model 'small' có sẵn")
        l3.addWidget(grid_form([
            ("Bộ mã hóa video", row(self.encoder, button("Kiểm tra GPU", "soft", self.check_gpu)),
             "auto = tự dùng GPU NVIDIA nếu có, không có thì dùng CPU"),
            ("Model Whisper (phụ đề)", row(self.whisper, button("Chọn…", "soft", self.browse_whisper)), ""),
        ]))

        self.btn_save = button("💾   Lưu cài đặt", "primary", self.save_settings)
        self.save_status = label("", "hint")
        foot = row(self.save_status, self.btn_save)
        return page(c1, cv, c2, c3, foot)

    # ---------- hành vi ----------
    def go(self, idx: int):
        self.stack.setCurrentIndex(idx)
        self.nav.button(idx).setChecked(True)
        ico, name, desc = PAGES[idx]
        self.page_title.setText(f"{ico}  {name}")
        self.page_desc.setText(desc)

    def _load_settings(self) -> tuple[Settings, str | None]:
        try:
            return Settings.load(), None
        except Exception as e:  # file cài đặt hỏng: báo rõ, dùng mặc định, không ghi đè cho tới khi người dùng lưu
            return Settings(), f"Không đọc được {Settings.path()}: {e}. Đang dùng cài đặt mặc định."

    def _sync(self):
        tts = self.rb_tts.isChecked()
        self.file_card.setVisible(not tts)
        self.script_card.setVisible(tts)
        self.file_card.findChild(QLabel, "cardTitle").setText(
            "Video có tiếng" if self.rb_video.isChecked() else "File âm thanh")
        self.rb_shared.setEnabled(not tts)
        self.rb_variant.setEnabled(False)  # biến tấu kịch bản liền nay thay bằng Giọng AI theo cảnh
        self.rb_shared.setChecked(True)
        n = self.video_list.count()
        self.video_count.setText(f"{n} video" if n else "Chưa có video")
        self.llm_url.setEnabled(self.llm_provider.currentText() == "openai")

    def _run_task(self, fn, on_ok, on_fail):
        t = Task(fn)
        t.ok.connect(on_ok)
        t.fail.connect(on_fail)
        t.finished.connect(lambda: self._tasks.remove(t))
        self._tasks.append(t)
        t.start()

    def _show_gpu(self, ok: bool):
        self.gpu_chip.setText("⚡ GPU NVIDIA sẵn sàng (NVENC)" if ok else "🖥 Không có NVENC — dùng CPU")

    def _base_output_dir(self) -> Path:
        d = Path(self.out_dir.text().strip() or self.settings.output_dir)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def _output_dir(self) -> str:
        d = self._base_output_dir() / self.category()
        d.mkdir(parents=True, exist_ok=True)
        return str(d)

    # ----- danh mục -----
    def category(self) -> str:
        return self.cat_box.currentText()

    def _load_categories(self, select: str | None = None):
        if not self.db.categories():
            self.db.ensure_category("Chung")
        cats = self.db.categories()
        pick = select or (self.settings.last_category if self.settings.last_category in cats else cats[0])
        self.cat_box.blockSignals(True)
        self.cat_box.clear()
        self.cat_box.addItems(cats)
        self.cat_box.setCurrentText(pick)
        self.cat_box.blockSignals(False)
        self.switch_category(pick)

    def switch_category(self, name: str):
        if not name:
            return
        self._save_category_info()
        self._loading = True
        self.video_list.clear()
        self.video_list.add_paths(self.db.category_videos(name))
        info = self.db.category_info(name)
        self.info_topic.setText(info.get("topic", ""))
        self.info_facts.setPlainText(info.get("facts", ""))
        self.info_cta.setText(info.get("cta", ""))
        self._loading = False
        self._cat_current = name
        self.settings.last_category = name
        self.setWindowTitle(f"ClipForge 9:16 — v{__version__} — {name}")
        if self.worker is None or self.worker.isFinished():
            self._busy(False)
        self._sync()

    def _info(self) -> dict:
        return {"topic": self.info_topic.text().strip(), "facts": self.info_facts.toPlainText().strip(),
                "cta": self.info_cta.text().strip()}

    def _save_category_info(self):
        if not self._loading and getattr(self, "_cat_current", None):
            self.db.set_category_info(self._cat_current, self._info())

    # ----- phong cách kịch bản -----
    def _all_styles(self) -> list[dict]:
        return [*styles(), *custom_styles(self.custom_style_box.toPlainText().splitlines())]

    def _checked_styles(self) -> list[str]:
        return [self.style_list.item(i).data(Qt.UserRole) for i in range(self.style_list.count())
                if self.style_list.item(i).checkState() == Qt.Checked]

    def _fill_styles(self, checked: list[str]):
        self.style_list.clear()
        for st in self._all_styles():
            it = QListWidgetItem(f"[{st['group']}]  {st['name']}")
            it.setData(Qt.UserRole, st["name"])
            it.setToolTip(st["guide"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if st["name"] in checked else Qt.Unchecked)
            self.style_list.addItem(it)

    def selected_styles(self) -> list[dict]:
        names = self._checked_styles()
        return [st for st in self._all_styles() if st["name"] in names]

    def browse_music(self):
        f, _ = QFileDialog.getOpenFileName(self, "Chọn nhạc nền", "", AUDIO_FILTER)
        if f:
            self.music_path.setText(f)

    # ----- hàng đợi -----
    def add_to_queue(self):
        job = self._checked_job()
        if job is None:
            return
        self._save_category_info()
        mode = {"tts": "Giọng AI", "file": "âm thanh có sẵn", "video": "tiếng từ video"}[job.audio_mode]
        label_ = f"{job.category} · {job.count} video · {mode}"
        self.queue.append((label_, job))
        self.queue_list.addItem(f"{len(self.queue)}. {label_}")

    def remove_from_queue(self):
        for it in self.queue_list.selectedItems():
            del self.queue[self.queue_list.row(it)]
        self.queue_list.clear()
        self.queue_list.addItems([f"{i + 1}. {lb}" for i, (lb, _) in enumerate(self.queue)])

    def run_queue(self):
        if not self.queue:
            QMessageBox.information(self, "Hàng đợi", "Hàng đợi đang trống.")
            return
        self._queue_running, self._queue_report = True, []
        self._next_in_queue()

    def _next_in_queue(self):
        if not self.queue:
            self._queue_running = False
            ok = sum(r.startswith("✅") for r in self._queue_report)
            self.status.setText(f"Hàng đợi xong: {ok}/{len(self._queue_report)} mục thành công.")
            QMessageBox.information(self, "Hàng đợi xong", "\n".join(self._queue_report))
            return
        label_, job = self.queue.pop(0)
        self.queue_list.takeItem(0)
        self._queue_label = label_
        self._launch(job)

    def _save_category_videos(self):
        if not self._loading and self.category():
            self.db.set_category_videos(self.category(), self.video_list.paths())

    def add_category(self):
        name, ok = QInputDialog.getText(self, "Thêm danh mục", "Tên danh mục sản phẩm:")
        if ok and name.strip():
            self.db.ensure_category(name)
            self._load_categories(name.strip())

    def rename_category(self):
        old = self.category()
        name, ok = QInputDialog.getText(self, "Đổi tên danh mục", "Tên mới:", text=old)
        if not (ok and name.strip() and name.strip() != old):
            return
        try:
            self.db.rename_category(old, name)
        except ValueError as e:
            QMessageBox.warning(self, "Đổi tên danh mục", str(e))
            return
        self._load_categories(name.strip())

    def delete_category(self):
        name = self.category()
        if QMessageBox.question(self, "Xóa danh mục", f"Xóa danh mục “{name}”?\n"
                                "Chỉ xóa danh sách trong app, KHÔNG xóa file video.") != QMessageBox.Yes:
            return
        self.db.delete_category(name)
        self._load_categories()

    # ----- làm clip tương tự -----
    def browse_similar(self):
        f, _ = QFileDialog.getOpenFileName(self, "Chọn video đã làm", self._output_dir(), VIDEO_FILTER)
        if f:
            self.sim_path.setText(f)

    def _sim_file(self) -> Path:
        t = self.sim_path.text().strip().strip('"')
        return Path(QUrl(t).toLocalFile() if t.startswith("file:") else t)

    def analyze_similar(self):
        path = self._sim_file()
        if not path.is_file():
            QMessageBox.warning(self, "Làm clip tương tự", f"Không tìm thấy file: {path}")
            return
        self.btn_sim_analyze.setEnabled(False)
        self.sim_info.setText("⏳ Đang phân tích…")

        def job():
            cache = Cache()
            try:
                return identify(path, cache, tool("ffprobe"))
            finally:
                cache.close()

        def ok(res):
            self.btn_sim_analyze.setEnabled(True)
            self.sim_manifest = res[0] if res else None
            self.btn_sim_start.setEnabled(bool(res))
            self.btn_whisper_script.setVisible(not res)
            if not res:
                self.sim_info.setText("❌ Video này không do ClipForge làm (không có thông tin nhúng, không khớp vân tay "
                                      "hình). Có thể tái tạo kịch bản bằng Whisper, cảnh lấy từ danh mục đang chọn.")
                return
            m, how = res
            how_vn = {"metadata": "thông tin nhúng", "sha1": "mã file", "phash": "vân tay hình"}[how]
            mode = {"tts": "Giọng AI", "file": "file âm thanh", "video": "tiếng từ video"}[m["audio_mode"]]
            self.sim_script.setEnabled(m["audio_mode"] == "tts")
            script = plain_text(m["script"] or "")
            self.sim_info.setText(
                f"✅ Video do ClipForge làm (nhận ra qua {how_vn}). Danh mục: {m['category'] or '—'} · "
                f"{len(m['scenes'])} cảnh · {m['duration']:.1f}s · âm thanh: {mode}"
                + (f"\nKịch bản: {script[:200]}{'…' if len(script) > 200 else ''}" if script else ""))

        def fail(msg):
            self.btn_sim_analyze.setEnabled(True)
            self.sim_info.setText(f"❌ {msg}")

        self._run_task(job, ok, fail)

    def whisper_script(self):
        path = self._sim_file()
        model = Path(self.settings.whisper_model_dir) if self.settings.whisper_model_dir else bundled_whisper_model()
        self.btn_whisper_script.setEnabled(False)
        self.sim_info.setText("⏳ Whisper đang nghe lại video…")

        def ok(text):
            self.btn_whisper_script.setEnabled(True)
            if not text.strip():
                self.sim_info.setText("❌ Whisper không nghe được lời thoại nào trong video.")
                return
            self.script.setPlainText(text)
            self.rb_tts.setChecked(True)
            self.go(1)
            QMessageBox.information(self, "Đã tái tạo kịch bản",
                                    f"Đã đưa kịch bản vào mục Giọng AI. Cảnh sẽ lấy từ danh mục “{self.category()}”.")

        def fail(msg):
            self.btn_whisper_script.setEnabled(True)
            self.sim_info.setText(f"❌ {msg}")

        self._run_task(lambda: " ".join(c.text for c in transcribe(path, model, log=lambda m: None)), ok, fail)

    def start_similar(self):
        m = self.sim_manifest
        if not m:
            return
        self._collect_settings()
        s = self.settings
        if m["audio_mode"] == "tts" and not (s.elevenlabs_key and s.elevenlabs_voice_id and s.llm_key):
            self.go(API_PAGE)
            QMessageBox.warning(self, "Thiếu thông tin", "Video gốc dùng Giọng AI: cần API key ElevenLabs, giọng đọc "
                                "và API key LLM.")
            return
        try:
            job = similar_job(m, self.sim_count.value(), self.sim_visual.value() / 100, self.sim_script.value() / 100,
                              m["category"] or self.category())
            job.validate()
        except (ValueError, FileNotFoundError) as e:
            QMessageBox.warning(self, "Làm clip tương tự", str(e))
            return
        self._launch(job)

    def add_videos(self):
        files, _ = QFileDialog.getOpenFileNames(self, "Chọn video nguồn 9:16", "", VIDEO_FILTER)
        self.video_list.add_paths(files)

    def browse_audio(self):
        flt = VIDEO_FILTER if self.rb_video.isChecked() else AUDIO_FILTER
        f, _ = QFileDialog.getOpenFileName(self, "Chọn file", "", flt)
        if f:
            self.audio_path.setText(f)

    def browse_out(self):
        if d := QFileDialog.getExistingDirectory(self, "Thư mục xuất", self.out_dir.text()):
            self.out_dir.setText(d)

    def browse_whisper(self):
        if d := QFileDialog.getExistingDirectory(self, "Thư mục model Whisper", self.whisper.text()):
            self.whisper.setText(d)

    # ----- trang API -----
    def load_voices(self):
        key = self.el_key.text().strip()
        self.btn_voices.setEnabled(False)
        self.el_status.setText("⏳ Đang kết nối ElevenLabs…")

        def ok(voices):
            self.btn_voices.setEnabled(True)
            self.voice_pick.clear()
            for name, vid in voices:
                self.voice_pick.addItem(f"{name}   ·   {vid}", vid)
            current = self.el_voice.text().strip()
            idx = self.voice_pick.findData(current)
            if idx >= 0:
                self.voice_pick.setCurrentIndex(idx)
            elif voices and not current:
                self._pick_voice(0)
            self.el_status.setText(f"✅ Key hợp lệ — tải được {len(voices)} giọng. Chọn giọng rồi bấm Lưu.")

        def fail(msg):
            self.btn_voices.setEnabled(True)
            self.el_status.setText(f"❌ {msg}")

        self._run_task(lambda: list_voices(key), ok, fail)

    def _pick_voice(self, idx: int):
        vid = self.voice_pick.itemData(idx)
        if vid:
            self.el_voice.setText(vid)

    def _llm_cfg(self) -> LLMConfig:
        return LLMConfig(self.llm_provider.currentText(), self.llm_key.text().strip(),
                         self.llm_model.currentText().strip(), self.llm_url.text().strip(),
                         self.llm_fallback.currentText().strip())

    def load_models(self):
        cfg = self._llm_cfg()
        self.btn_models.setEnabled(False)
        self.llm_status.setText("⏳ Đang lấy danh sách model…")

        def ok(names):
            self.btn_models.setEnabled(True)
            current = self.llm_model.currentText().strip()
            self.llm_model.clear()
            self.llm_model.addItems(names)
            default, default_fb = DEFAULT_MODELS.get(cfg.provider, ("", ""))
            pick = current if current in names else default if default in names else names[0]
            self.llm_model.setCurrentText(pick)
            fb = self.llm_fallback.currentText().strip()
            fb = fb if fb in names else default_fb if default_fb in names and default_fb != pick else ""
            self.llm_fallback.clear()
            self.llm_fallback.addItems(["", *names])
            self.llm_fallback.setCurrentText(fb)
            note = "" if pick == current else f" “{current}” không còn trong danh sách → đã chọn {pick}."
            self.llm_status.setText(f"✅ Key hợp lệ — {len(names)} model.{note} Bấm Kiểm tra kết nối rồi Lưu.")

        def fail(msg):
            self.btn_models.setEnabled(True)
            self.llm_status.setText(f"❌ {msg}")

        self._run_task(lambda: list_models(cfg), ok, fail)

    def _provider_changed(self, provider: str):
        """Đổi nhà cung cấp → đổi luôn model chính + dự phòng, tránh gửi tên model Gemini sang OpenAI (và ngược lại)."""
        model, fb = DEFAULT_MODELS.get(provider, ("", ""))
        for box, value in ((self.llm_model, model), (self.llm_fallback, fb)):
            box.clear()
            box.addItems([value])
            box.setCurrentText(value)
        self.llm_status.setText(f"Đã chọn model mặc định của {provider}: {model} (dự phòng {fb}). "
                                "Bấm “Tải danh sách model” nếu muốn chọn model khác, rồi Lưu.")

    def test_llm(self):
        cfg = self._llm_cfg()
        self.btn_llm.setEnabled(False)
        self.llm_status.setText("⏳ Đang gửi thử…")

        def ok(reply):
            self.btn_llm.setEnabled(True)
            self.llm_status.setText(f"✅ Kết nối được. LLM trả lời: “{reply[:60]}”")

        def fail(msg):
            self.btn_llm.setEnabled(True)
            self.llm_status.setText(f"❌ {msg}")

        self._run_task(lambda: chat(cfg, "Trả lời đúng một từ: OK", "ping", temperature=0), ok, fail)

    def check_gpu(self):
        try:
            ff = tool("ffmpeg")
        except FileNotFoundError as e:
            QMessageBox.critical(self, "Thiếu FFmpeg", str(e))
            return
        self.gpu_chip.setText("⏳ Đang kiểm tra GPU…")
        self._run_task(lambda: fc.nvenc_available(ff), self._show_gpu, lambda m: self.gpu_chip.setText("⚠ " + m))

    def _collect_settings(self) -> None:
        s = self.settings
        s.encoder = self.encoder.currentText()
        s.elevenlabs_key, s.elevenlabs_voice_id = self.el_key.text().strip(), self.el_voice.text().strip()
        s.elevenlabs_model = self.el_model.currentText().strip()
        s.llm_provider, s.llm_key = self.llm_provider.currentText(), self.llm_key.text().strip()
        s.llm_model, s.llm_base_url = self.llm_model.currentText().strip(), self.llm_url.text().strip()
        s.llm_fallback_model = self.llm_fallback.currentText().strip()
        s.similarity_threshold = self.sim.value()
        s.whisper_model_dir = self.whisper.text().strip()
        s.sub_font_size, s.sub_position = self.sub_font.value(), self.sub_pos.currentText()
        s.output_dir = self.out_dir.text().strip() or s.output_dir
        s.shuffle_order, s.min_order_diff = self.chk_shuffle.isChecked(), self.min_diff.value() / 100
        s.spread_sources, s.clip_seconds = self.chk_spread.isChecked(), self.clip_sec.value()
        s.voice_speed, s.filler_level = round(self.voice_speed.value(), 2), self.filler_level.currentText()
        s.filler_words = [w.strip() for w in self.filler_words.toPlainText().splitlines() if w.strip()]
        s.review_scripts, s.last_category = self.chk_review.isChecked(), self.category()
        s.hook_text, s.tiktok_subs = self.chk_hook.isChecked(), self.chk_tiktok.isChecked()
        s.music_volume = self.music_vol.value() / 100
        s.selected_styles = self._checked_styles()
        s.custom_styles = [x.strip() for x in self.custom_style_box.toPlainText().splitlines() if x.strip()]

    def save_settings(self):
        self._collect_settings()
        self.settings.save()
        self.save_status.setText(f"✅ Đã lưu vào {Settings.path()}")

    # ----- chạy job -----
    def resolution(self) -> tuple[int, int]:
        return list(RESOLUTIONS.values())[self.res_group.checkedId()]

    def build_job(self) -> Job:
        ranges = {k: (s1.value(), s2.value()) if cb.isChecked() else None for k, (cb, s1, s2) in self.tf.items()}
        for k, r in ranges.items():
            if r and r[0] > r[1]:
                raise ValueError(f"Khoảng '{k}' không hợp lệ: {r[0]} > {r[1]}")
        mode = "tts" if self.rb_tts.isChecked() else "video" if self.rb_video.isChecked() else "file"
        audio = self.audio_path.text().strip()
        return Job(
            videos=self.video_list.paths(),
            count=self.count.value(),
            audio_mode=mode,
            audio_path=Path(audio) if audio else None,
            script=self.script.toPlainText(),
            script_mode="variants" if self.rb_variant.isChecked() else "shared",
            emphasize=self.chk_emph.isChecked(),
            subtitles=self.chk_subs.isChecked(),
            resolution=self.resolution(),
            scene=SceneParams(min_sec=self.min_sec.value(), max_sec=self.max_sec.value(),
                              cut_threshold=self.cut_thr.value(), static_diff=self.static_thr.value()),
            transforms=fc.TransformRanges(flip=self.flip.isChecked(), **ranges),
            order=OrderOpts(self.chk_shuffle.isChecked(), self.min_diff.value() / 100, self.chk_spread.isChecked()),
            target_sec=float(self.clip_sec.value()) if mode == "tts" else None,
            category=self.category(),
            styles=self.selected_styles(),
            info=self._info(),
            hook=self.chk_hook.isChecked() and mode == "tts",
            tiktok_subs=self.chk_tiktok.isChecked(),
            music=Path(self.music_path.text().strip()) if self.music_path.text().strip() else None,
            music_volume=self.music_vol.value() / 100,
        )

    def _precheck(self) -> tuple[int, str] | None:
        """Lỗi thiếu thông tin → (trang cần mở, thông báo)."""
        if not self.video_list.count():
            return 0, "Chưa có video nguồn. Hãy thêm ít nhất 1 video 9:16."
        tts = self.rb_tts.isChecked()
        if not tts and not Path(self.audio_path.text().strip() or "\0").is_file():
            return 1, "Chưa chọn file âm thanh / video có tiếng hợp lệ."
        if tts and not (self.script.toPlainText().strip() or any(self._info().values())):
            return 1, "Giọng AI cần thông tin sản phẩm / chủ đề (hoặc kịch bản gốc)."
        if tts and not self._checked_styles():
            return 1, "Chọn ít nhất 1 phong cách kịch bản."
        s = self.settings
        if tts and not (s.elevenlabs_key and s.elevenlabs_voice_id):
            return API_PAGE, "Chưa nhập ElevenLabs API key hoặc chưa chọn giọng đọc."
        if tts and not s.llm_key:
            return API_PAGE, "Giọng AI cần API key LLM để viết kịch bản theo thời lượng, nhấn nhá và biến tấu."
        if tts and (bad := llm_model_mismatch(s)):
            return API_PAGE, bad
        return None

    def _checked_job(self) -> Job | None:
        self._collect_settings()
        if problem := self._precheck():
            self.go(problem[0])
            QMessageBox.warning(self, "Thiếu thông tin", problem[1])
            return None
        try:
            job = self.build_job()
            job.validate()
        except (ValueError, FileNotFoundError) as e:
            QMessageBox.warning(self, "Thiếu thông tin", str(e))
            return None
        return job

    def start(self):
        if job := self._checked_job():
            self._save_category_info()
            self._launch(job)

    def _launch(self, job: Job):
        self.settings.output_dir = str(self._base_output_dir())
        self.settings.save()
        self.logbox.clear()
        self.progress.setValue(0)
        self.worker = Worker(job, self.settings)
        self.worker.review_request.connect(self._on_review)
        self.worker.progress.connect(self.on_progress)
        self.worker.log.connect(self.append_log)
        self.worker.done.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.finished.connect(lambda: self._busy(False))
        self._busy(True)
        self.worker.start()

    def cancel(self):
        if self.worker:
            self.worker.cancel.set()
            self.status.setText("⏳ Đang hủy sau bước hiện tại…")

    def _on_review(self, scripts: list[str]):
        dlg = ReviewDialog(scripts, self.settings.words_per_sec, self)
        self.worker.answer_review(dlg.texts() if dlg.exec() == QDialog.Accepted else None)

    def _busy(self, busy: bool):
        self.btn_queue_run.setEnabled(not busy)
        self.btn_start.setEnabled(not busy)
        self.btn_sim_start.setEnabled(not busy and self.sim_manifest is not None)
        self.btn_cancel.setEnabled(busy)
        self.btn_start.setText("⏳   Đang xử lý…" if busy else f"▶   Bắt đầu xuất video · {self.category()}")

    def on_progress(self, pct: float, msg: str):
        self.progress.setValue(int(pct * 10))
        self.status.setText(msg)

    def append_log(self, level: str, msg: str):
        color = {"ERROR": "#f87171", "WARN": "#fbbf24"}.get(level, "#d6d9e6")
        safe = msg.replace("&", "&amp;").replace("<", "&lt;").replace("\n", "<br>")
        self.logbox.appendHtml(f'<span style="color:{color}">[{level}] {safe}</span>')

    def on_done(self, outs: list[str]):
        warns = self.worker.warnings if self.worker else []
        if self._queue_running:
            self._queue_report.append(f"✅ {self._queue_label}: {len(outs)} video" + (f", {len(warns)} lưu ý" if warns else ""))
            self.worker.finished.connect(self._next_in_queue)
            return
        self.status.setText(f"✅ Hoàn tất {len(outs)} video." + (f" ⚠ {len(warns)} lưu ý — xem Nhật ký." if warns else ""))
        note = ("\n\nLưu ý:\n" + "\n".join(f"• {w}" for w in warns[:8]) + ("\n…" if len(warns) > 8 else "")) if warns else ""
        QMessageBox.information(self, "Hoàn tất", "Đã xuất:\n" + "\n".join(outs) + note)

    def on_failed(self, msg: str):
        if self._queue_running:  # lỗi 1 mục: ghi lại, chạy tiếp mục sau (nhật ký lỗi giữ trong cache.db)
            self._queue_report.append(f"❌ {self._queue_label}: {msg}")
            self.worker.finished.connect(self._next_in_queue)
            return
        self.status.setText("❌ Dừng do lỗi — xem Nhật ký.")
        self.log_toggle.setChecked(True)
        QMessageBox.critical(self, "Lỗi", msg)


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    pal = app.palette()
    pal.setColor(QPalette.Window, QColor("#f4f6fb"))
    pal.setColor(QPalette.Highlight, QColor(ACCENT))
    pal.setColor(QPalette.HighlightedText, QColor("white"))
    pal.setColor(QPalette.Base, QColor("#eef2ff"))
    app.setPalette(pal)
    a = (BUNDLE_DIR / "assets").as_posix()
    arrows = f"""
QAbstractSpinBox::up-arrow {{ image: url("{a}/arrow_up.png"); width: 12px; height: 7px; }}
QAbstractSpinBox::down-arrow {{ image: url("{a}/arrow_down.png"); width: 12px; height: 7px; }}
QComboBox {{ padding-right: 34px; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center right; width: 30px; border: none; }}
QComboBox::down-arrow {{ image: url("{a}/arrow_down.png"); width: 12px; height: 7px; }}
"""
    app.setStyleSheet(QSS + arrows)


def main() -> int:
    import ctypes
    import sys

    if sys.platform == "win32":
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ClipForge.916")
    app = QApplication(sys.argv)
    apply_theme(app)
    w = MainWindow()
    w.show()
    return app.exec()
