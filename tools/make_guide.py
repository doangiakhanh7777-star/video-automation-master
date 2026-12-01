"""Dựng PDF hướng dẫn sử dụng từ ảnh trong docs/guide/img (chạy tools/guide_shots.py trước).
Kết quả: docs/HuongDan_ClipForge_9x16.pdf"""
import json
import re
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (BaseDocTemplate, Frame, Image, KeepTogether, NextPageTemplate, PageBreak,
                                PageTemplate, Paragraph, Spacer, Table, TableStyle)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parent.parent
IMG = ROOT / "docs" / "guide" / "img"
LEG = json.loads((ROOT / "docs" / "guide" / "legends.json").read_text(encoding="utf-8"))
OUT = ROOT / "docs" / "HuongDan_ClipForge_9x16.pdf"
VERSION = re.search(r'"(.+)"', (Path(__file__).resolve().parent.parent / "clipforge" / "__init__.py").read_text()).group(1)

F = r"C:\Windows\Fonts"
for name, file in [("Segoe", "segoeui.ttf"), ("Segoe-B", "segoeuib.ttf"), ("Segoe-I", "segoeuii.ttf"),
                   ("Segoe-SB", "seguisb.ttf"), ("Mono", "consola.ttf")]:
    pdfmetrics.registerFont(TTFont(name, f"{F}\\{file}"))
pdfmetrics.registerFontFamily("Segoe", normal="Segoe", bold="Segoe-B", italic="Segoe-I", boldItalic="Segoe-B")

INDIGO, VIOLET, RED = colors.HexColor("#4f46e5"), colors.HexColor("#a855f7"), colors.HexColor("#e11d48")
INK, MUTED, LINE = colors.HexColor("#1f2937"), colors.HexColor("#6b7280"), colors.HexColor("#e5e7eb")
PAGE_W, PAGE_H = A4
MARGIN = 18 * mm
FRAME_W = PAGE_W - 2 * MARGIN

S = {
    "body": ParagraphStyle("body", fontName="Segoe", fontSize=10.5, leading=15.5, textColor=INK, spaceAfter=6),
    "h1": ParagraphStyle("h1", fontName="Segoe-B", fontSize=19, leading=24, textColor=INDIGO, spaceBefore=4,
                         spaceAfter=10),
    "h2": ParagraphStyle("h2", fontName="Segoe-SB", fontSize=13.5, leading=18, textColor=INK, spaceBefore=10,
                         spaceAfter=6),
    "cap": ParagraphStyle("cap", fontName="Segoe-I", fontSize=9, leading=12, textColor=MUTED, alignment=TA_CENTER,
                          spaceBefore=4, spaceAfter=6),
    "cell": ParagraphStyle("cell", fontName="Segoe", fontSize=9.5, leading=13, textColor=INK),
    "cellh": ParagraphStyle("cellh", fontName="Segoe-B", fontSize=9.5, leading=13, textColor=colors.white),
    "num": ParagraphStyle("num", fontName="Segoe-B", fontSize=10, leading=12, textColor=colors.white,
                          alignment=TA_CENTER),
    "box": ParagraphStyle("box", fontName="Segoe", fontSize=10, leading=14.5, textColor=INK),
    "toc0": ParagraphStyle("toc0", fontName="Segoe", fontSize=11.5, leading=20, textColor=INK),
    "code": ParagraphStyle("code", fontName="Mono", fontSize=9, leading=12.5, textColor=colors.HexColor("#111827"),
                           backColor=colors.HexColor("#f3f4f6"), borderPadding=6, spaceBefore=4, spaceAfter=8),
}


# ---------- khối nội dung ----------
def P(text, style="body"):
    return Paragraph(text, S[style])


class H1(Paragraph):
    def __init__(self, text):
        super().__init__(text, S["h1"])
        self.toc_text = text


def H2(text):
    return P(text, "h2")


def bullets(items, style="body"):
    return [Paragraph(f"•&nbsp;&nbsp;{t}", ParagraphStyle("b", parent=S[style], leftIndent=12, firstLineIndent=-9,
                                                          spaceAfter=3)) for t in items]


def steps(items):
    rows = [[P(str(i), "num"), P(t, "cell")] for i, t in enumerate(items, 1)]
    t = Table(rows, colWidths=[8 * mm, FRAME_W - 8 * mm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), INDIGO), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LINEBELOW", (0, 0), (-1, -2), 0.5, colors.white), ("LINEBELOW", (1, 0), (1, -2), 0.5, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (1, 0), (1, -1), 8),
    ]))
    return [t, Spacer(1, 6)]


def box(title, text, kind="tip"):
    bg, bar = {"tip": ("#eef2ff", "#6366f1"), "warn": ("#fff7ed", "#f97316"), "ok": ("#ecfdf5", "#10b981")}[kind]
    t = Table([[P(f"<b>{title}</b><br/>{text}", "box")]], colWidths=[FRAME_W])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(bg)),
        ("LINEBEFORE", (0, 0), (0, -1), 3.5, colors.HexColor(bar)),
        ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ("TOPPADDING", (0, 0), (-1, -1), 7), ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
    ]))
    return [t, Spacer(1, 8)]


def figure(name, caption, max_h=118 * mm, scale=1.0):
    path = IMG / f"{name}.png"
    iw, ih = ImageReader(str(path)).getSize()
    w = FRAME_W * scale
    h = w * ih / iw
    if h > max_h:
        h, w = max_h, max_h * iw / ih
    img = Image(str(path), width=w, height=h)
    frame = Table([[img]], colWidths=[w + 6])
    frame.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.6, LINE), ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                               ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
    rows = [[P(str(i), "num"), P(f"<b>{t}</b> — {d}", "cell")] for i, (t, d) in enumerate(LEG[name], 1)]
    leg = Table(rows, colWidths=[10 * mm, FRAME_W - 10 * mm])
    leg.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), RED), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (1, 0), (1, -1), [colors.white, colors.HexColor("#f9fafb")]),
        ("LINEBELOW", (0, 0), (0, -2), 0.6, colors.white), ("LINEBELOW", (1, 0), (1, -2), 0.4, LINE),
        ("BOX", (1, 0), (1, -1), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (1, 0), (1, -1), 8),
    ]))
    return [KeepTogether([frame, P(caption, "cap"), leg]), Spacer(1, 10)]


def table(header, rows, widths):
    data = [[P(h, "cellh") for h in header]] + [[P(c, "cell") for c in r] for r in rows]
    t = Table(data, colWidths=[w * FRAME_W for w in widths], repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), INDIGO), ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f7f8ff")]),
        ("GRID", (0, 0), (-1, -1), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return [t, Spacer(1, 8)]


# ---------- trang ----------
def draw_cover(c, doc):
    c.saveState()
    band = 118 * mm
    for i in range(120):  # dải gradient tím
        t = i / 119
        col = colors.Color(0.39 + (0.66 - 0.39) * t, 0.40 + (0.33 - 0.40) * t, 0.95 + (0.97 - 0.95) * t)
        c.setFillColor(col)
        c.rect(PAGE_W * i / 120, PAGE_H - band, PAGE_W / 120 + 1, band, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Segoe-SB", 14)
    c.drawString(MARGIN, PAGE_H - 34 * mm, "HƯỚNG DẪN SỬ DỤNG")
    c.setFont("Segoe-B", 40)
    c.drawString(MARGIN, PAGE_H - 54 * mm, "ClipForge 9:16")
    c.setFont("Segoe", 14)
    c.drawString(MARGIN, PAGE_H - 66 * mm, "Cắt cảnh thông minh  •  Xáo trộn  •  Lồng tiếng AI tiếng Việt")
    c.setFont("Segoe", 11)
    c.drawString(MARGIN, PAGE_H - 78 * mm, f"Phiên bản {VERSION}  —  Tháng 11/2026")
    img = ImageReader(str(IMG / "01_tong_quan.png"))
    iw, ih = img.getSize()
    w = FRAME_W
    h = w * ih / iw
    y = PAGE_H - band - h + 32 * mm
    c.setFillColor(colors.HexColor("#e5e7eb"))
    c.roundRect(MARGIN - 1.5, y - 1.5, w + 3, h + 3, 6, stroke=0, fill=1)
    c.drawImage(img, MARGIN, y, w, h)
    feats = [("Cắt cảnh tự động", "Bỏ cảnh đen, mờ, đứng yên; không cắt ngang cảnh"),
             ("Xuất 1 hoặc N video", "Xáo trộn, không lặp cảnh, khớp độ dài âm thanh"),
             ("Giọng AI tiếng Việt", "ElevenLabs + AI nhấn nhá, biến tấu kịch bản"),
             ("Phụ đề offline, 1080p–4K", "Tự dùng GPU NVIDIA nếu có, không có thì CPU")]
    col_w = FRAME_W / 2
    for i, (title, desc) in enumerate(feats):
        fx = MARGIN + (i % 2) * col_w
        fy = y - 16 * mm - (i // 2) * 15 * mm
        c.setFillColor(VIOLET if i % 2 else INDIGO)
        c.circle(fx + 3 * mm, fy + 1.3 * mm, 2.2 * mm, stroke=0, fill=1)
        c.setFillColor(INK)
        c.setFont("Segoe-SB", 11.5)
        c.drawString(fx + 8 * mm, fy, title)
        c.setFillColor(MUTED)
        c.setFont("Segoe", 9.5)
        c.drawString(fx + 8 * mm, fy - 5 * mm, desc)
    c.setFillColor(MUTED)
    c.setFont("Segoe", 10)
    c.drawString(MARGIN, 22 * mm, "Phần mềm Desktop Windows — nhập nhiều video 9:16, tự cắt cảnh có nghĩa, xáo trộn,")
    c.drawString(MARGIN, 17 * mm, "ghép âm thanh hoặc giọng AI, xuất 1 hoặc N video chuẩn 9:16 từ 1080p đến 4K.")
    c.restoreState()


def draw_page(c, doc):
    c.saveState()
    c.setStrokeColor(LINE)
    c.setLineWidth(0.6)
    c.line(MARGIN, 13 * mm, PAGE_W - MARGIN, 13 * mm)
    c.setFont("Segoe", 8.5)
    c.setFillColor(MUTED)
    c.drawString(MARGIN, 8.5 * mm, f"ClipForge 9:16 — Hướng dẫn sử dụng (v{VERSION})")
    c.drawRightString(PAGE_W - MARGIN, 8.5 * mm, f"Trang {doc.page}")
    c.restoreState()


class Doc(BaseDocTemplate):
    def __init__(self, path):
        super().__init__(str(path), pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN, topMargin=16 * mm,
                         bottomMargin=18 * mm, title="Hướng dẫn sử dụng ClipForge 9:16", author="ClipForge",
                         subject="Hướng dẫn sử dụng phần mềm ClipForge 9:16")
        frame = Frame(MARGIN, 18 * mm, FRAME_W, PAGE_H - 34 * mm, id="f", leftPadding=0, rightPadding=0)
        self.addPageTemplates([PageTemplate("cover", frames=[frame], onPage=draw_cover),
                               PageTemplate("normal", frames=[frame], onPage=draw_page)])
        self._n = 0

    def beforeDocument(self):  # multiBuild dựng nhiều lượt: reset để mục lục ổn định
        self._n = 0

    def afterFlowable(self, flowable):
        if isinstance(flowable, H1):
            self._n += 1
            key = f"h{self._n}"
            self.canv.bookmarkPage(key)
            self.canv.addOutlineEntry(flowable.toc_text, key, level=0)
            self.notify("TOCEntry", (0, flowable.toc_text, self.page, key))


# ---------- nội dung ----------
story = [NextPageTemplate("normal"), PageBreak()]

toc = TableOfContents()
toc.levelStyles = [S["toc0"]]
toc.dotsMinLevel = 0
story += [P("Mục lục", "h1"), toc, PageBreak()]

story += [H1("1. Giới thiệu"),
          P("<b>ClipForge 9:16</b> giúp bạn làm hàng loạt video dọc (TikTok, Reels, Shorts) từ những video có sẵn. "
            "Bạn chỉ cần đưa vào vài video 9:16 và một âm thanh (hoặc một kịch bản để AI đọc), app sẽ:"),
          *bullets(["Tự tìm điểm chuyển cảnh thật, <b>bỏ cảnh đen, cảnh mờ và cảnh đứng yên</b>.",
                    "Chia cảnh theo độ dài bạn muốn, rồi <b>xáo trộn</b> để mỗi video có thứ tự khác nhau, "
                    "trong một video không lặp cảnh.",
                    "Tự cắt cho <b>tổng độ dài hình khớp đúng độ dài âm thanh</b>.",
                    "Lồng <b>giọng AI tiếng Việt</b> (ElevenLabs), có thể để AI nhấn nhá cảm xúc và "
                    "<b>viết lại kịch bản khác nhau cho từng video</b>.",
                    "Tạo <b>phụ đề tiếng Việt tự động</b> (chạy offline) và in lên video.",
                    "Xuất chuẩn <b>9:16</b> ở 1080p, 2K hoặc 4K, dùng GPU NVIDIA nếu có để xuất nhanh.",
                    "<b>Mới ở bản 1.1:</b> chọn thời lượng clip để AI viết kịch bản vừa khít, thiếu hình thì tự lặp "
                    "cảnh, danh mục sản phẩm, biểu cảm giọng Adam + từ đệm, nhận diện video do app làm và "
                    "<b>làm thêm clip tương tự</b> từ một video cũ.",
                    "<b>Mới ở bản 1.2:</b> Giọng AI <b>theo cảnh</b> — AI xem từng cảnh rồi viết mỗi cảnh 1 câu lầy, "
                    "đúng thứ đang hiện; 20 phong cách (bán hàng + nuôi kênh), thẻ sản phẩm theo danh mục, tốc độ đọc "
                    "0,7–2,0, chữ hook, phụ đề kiểu TikTok, nhạc nền tự vặn nhỏ, hàng đợi nhiều danh mục."]),
          H2("Yêu cầu máy"),
          *table(["Thành phần", "Tối thiểu", "Khuyên dùng"], [
              ["Hệ điều hành", "Windows 10 64-bit", "Windows 10/11 64-bit"],
              ["RAM", "8 GB", "16 GB (nếu xuất 4K)"],
              ["Card đồ hoạ", "Không bắt buộc (dùng CPU)", "NVIDIA có driver mới — xuất nhanh hơn nhiều"],
              ["Ổ cứng", "~1,2 GB cho app + chỗ trống cho video xuất", "SSD"],
              ["Internet", "Chỉ cần khi dùng giọng AI / LLM", "—"]], [0.24, 0.38, 0.38]),
          *box("Chạy offline", "Cắt cảnh, xáo trộn, render video và tạo phụ đề đều chạy <b>hoàn toàn trên máy</b>. "
               "Chỉ phần giọng đọc AI (ElevenLabs) và nhấn nhá/biến tấu kịch bản (Gemini/OpenAI) mới cần mạng.", "ok"),
          PageBreak()]

story += [H1("2. Cài đặt và gỡ cài đặt"),
          H2("Cài đặt"),
          *steps(["Nhấp đúp file <b>Setup_ClipForge_9x16.exe</b>.",
                  "Nếu Windows hiện màn hình xanh <i>“Windows protected your PC”</i>: bấm <b>More info</b> → "
                  "<b>Run anyway</b>. (Do file cài đặt chưa có chữ ký số, không phải virus.)",
                  "Chọn <b>Install for me only</b> (không cần quyền Admin) hoặc <b>Install for all users</b>.",
                  "Giữ thư mục cài mặc định rồi bấm <b>Next</b>.",
                  "Tick <b>Tạo biểu tượng ngoài Desktop</b> → <b>Next</b> → <b>Install</b>.",
                  "Bấm <b>Finish</b>. App tự mở. Lần sau mở bằng biểu tượng <b>ClipForge 9x16</b> ngoài Desktop "
                  "hoặc trong Start Menu."]),
          *box("Lưu ý", "Khung cài đặt hiển thị tiếng Anh (Inno Setup chưa có sẵn tiếng Việt), nhưng các tuỳ chọn riêng "
               "của ClipForge hiển thị tiếng Việt.", "tip"),
          H2("Cập nhật lên bản mới"),
          P("Đóng ClipForge rồi chạy file Setup mới. Cài đè lên bản cũ, <b>API key và cài đặt vẫn được giữ</b>."),
          H2("Gỡ cài đặt"),
          *steps(["Mở <b>Settings → Apps</b> (Cài đặt → Ứng dụng).",
                  "Tìm <b>ClipForge 9:16</b> → <b>Uninstall</b>.",
                  "Cài đặt, API key và bộ nhớ đệm nằm ở <font face='Mono'>%LOCALAPPDATA%\\ClipForge916</font> và "
                  "<b>không bị xoá</b> khi gỡ. Muốn xoá sạch thì xoá thư mục này bằng tay."]),
          PageBreak()]

story += [H1("3. Làm quen giao diện"),
          P("Giao diện chia thành <b>4 bước</b> trên thanh bên trái, làm lần lượt từ trên xuống, cộng trang "
            "<b>Làm clip tương tự</b>. Mục <b>API &amp; Cài đặt</b> nằm riêng ở dưới, chỉ cần thiết lập một lần."),
          *figure("01_tong_quan", "Hình 1 — Màn hình chính của ClipForge 9:16"),
          H2("Danh mục sản phẩm"),
          *figure("16_danh_muc", "Hình 1b — Chọn, thêm, đổi tên, xóa danh mục", max_h=80 * mm),
          *bullets(["Mỗi danh mục có <b>danh sách video nguồn riêng</b> (tự lưu) và video xuất ra nằm trong thư mục "
                    "<font face='Mono'>&lt;Thư mục lưu&gt;\\&lt;tên danh mục&gt;</font>.",
                    "Một video nguồn có thể nằm trong nhiều danh mục.",
                    "Tên danh mục hiện trên tiêu đề cửa sổ và nút Bắt đầu để tránh làm nhầm sản phẩm."]),
          *box("Mẹo", "Không cần nhớ thứ tự. Khi bấm <b>Bắt đầu xuất video</b> mà còn thiếu gì (chưa có video, chưa chọn "
               "âm thanh, chưa nhập key…), app sẽ <b>tự chuyển tới đúng trang</b> và báo cần bổ sung gì.", "tip"),
          PageBreak()]

story += [H1("4. Thiết lập API lần đầu"),
          P("Chỉ cần làm bước này nếu bạn dùng <b>giọng đọc AI</b>. Nếu chỉ ghép nhạc/âm thanh có sẵn thì có thể bỏ qua."),
          *table(["Dịch vụ", "Dùng để làm gì", "Lấy key ở đâu"], [
              ["ElevenLabs", "Đọc kịch bản thành giọng nói tiếng Việt", "elevenlabs.io/app/settings/api-keys"],
              ["Gemini (Google)", "Nhấn nhá cảm xúc, biến tấu kịch bản", "aistudio.google.com/apikey"],
              ["OpenAI (tuỳ chọn)", "Thay cho Gemini nếu muốn", "platform.openai.com/api-keys"]], [0.2, 0.42, 0.38]),
          H2("4.1. ElevenLabs — giọng đọc"),
          *figure("11_elevenlabs", "Hình 2 — Nhập key ElevenLabs và chọn giọng"),
          *steps(["Đăng nhập elevenlabs.io → <b>API Keys</b> → <b>Create API Key</b>. Nếu được hỏi quyền, bật "
                  "<b>Text to Speech</b> và <b>Voices (đọc)</b>. Copy key.",
                  "Dán vào ô <b>API key</b> (1), bấm <b>Kiểm tra key &amp; tải giọng</b> (3).",
                  "Thấy dòng <b>“Key hợp lệ — tải được … giọng”</b> (7) là được. Chọn giọng ở (4).",
                  "Chọn model (6): <b>eleven_v3</b> nhiều cảm xúc; <b>eleven_flash_v2_5</b> nhanh và tốn nửa credit."]),
          H2("4.2. Giọng đọc & từ đệm"),
          *figure("11b_giong_doc", "Hình 2b — Tốc độ đọc, từ đệm và bước duyệt", max_h=85 * mm),
          *bullets(["<b>Tốc độ đọc</b> (1): 0,70–2,00. Model flash/turbo v2.5: ElevenLabs đọc trực tiếp tới 1,2, phần "
                    "vượt app tăng bằng FFmpeg. Model <b>eleven_v3</b>: app chỉnh hoàn toàn bằng FFmpeg (giữ nguyên cao "
                    "độ giọng). Trên 1,6 tiếng Việt bắt đầu khó nghe.",
                    "<b>Từ đệm</b> (2, 3): AI chỉ chèn từ trong danh sách của bạn (mặc định: đèo mẹ, đéo má, đẹo móe, "
                    "trời quơi), không chèn ở 2 câu liền nhau. Nếu AI không chèn, app tự chèn theo luật (sau câu mở "
                    "đầu). Lưu ý: nền tảng có thể hạn chế video có từ thô tục.",
                    "<b>Duyệt trước khi đọc</b> (4): mặc định <b>tắt</b> — app làm thẳng từ đầu tới cuối. Tick nếu muốn "
                    "xem / sửa lời từng clip (mỗi dòng = 1 cảnh) trước khi tốn credit đọc."]),
          *box("Chi phí ElevenLabs", "Gói miễn phí khoảng 10.000 ký tự/tháng (≈ 10 phút đọc) và <b>không được dùng thương "
               "mại</b>. Một kịch bản 1 phút khoảng 800–1.000 ký tự. Đăng video kiếm tiền nên dùng gói trả phí.", "warn"),
          H2("4.3. LLM — viết kịch bản, nhấn nhá và biến tấu"),
          *figure("12_llm", "Hình 3 — Cấu hình Gemini (hoặc dịch vụ tương thích OpenAI)"),
          *steps(["Vào aistudio.google.com/apikey → <b>Create API key</b> → copy, dán vào ô (2).",
                  "Bấm <b>Tải danh sách model</b> (4) rồi chọn model trong ô (3). Khuyên dùng "
                  "<b>gemini-3.6-flash</b>.",
                  "Ô <b>Model dự phòng</b> (5): để gemini-3.5-flash. Khi model chính quá tải, app tự thử lại "
                  "khoảng 1 phút rồi chuyển sang model này (ghi vào Nhật ký).",
                  "Bấm <b>Kiểm tra kết nối LLM</b> (8). Thấy dấu tích xanh ở (9) là xong."]),
          *box("Gemini hay báo quá tải?", "Gói miễn phí của Gemini thường báo <b>503 – high demand</b> vào giờ cao điểm. "
               "Gói Google AI Pro/Ultra mua cho app chat <b>không tự áp vào API</b>. Muốn ổn định, vào AI Studio bấm "
               "<b>Set up billing</b> cho project của key (nạp tối thiểu $5); credit hằng tháng của gói Pro/Ultra sẽ "
               "được trừ vào đó. App đã tự thử lại và có model dự phòng nên ít khi phải dừng.", "warn"),
          *box("Dùng OpenAI thay Gemini", "Chọn Nhà cung cấp <b>openai</b>: app tự đặt model <b>gpt-4o-mini</b> và dự phòng "
               "<b>gpt-4.1-mini</b>. Dán key bắt đầu bằng <font face='Mono'>sk-</font>, bấm Kiểm tra kết nối rồi Lưu. "
               "Danh sách model chỉ hiện model viết chữ (đã bỏ whisper, realtime, kiểm duyệt…). Tài khoản OpenAI cần "
               "có tiền trong Billing.", "tip"),
          H2("4.4. Hệ thống và lưu cài đặt"),
          *figure("13_he_thong", "Hình 4 — Chọn GPU/CPU và lưu cài đặt", max_h=70 * mm),
          *box("Đừng quên", "Bấm <b>Lưu cài đặt</b> (4) sau khi nhập key. Key chỉ lưu trên máy bạn, trong "
               "<font face='Mono'>%LOCALAPPDATA%\\ClipForge916\\settings.json</font>. Không gửi file này cho người khác.",
               "tip"),
          PageBreak()]

story += [H1("5. Bước 1 — Video nguồn"),
          *figure("02_video_nguon", "Hình 5 — Thêm video nguồn (kéo thả hoặc bấm Thêm video)", max_h=80 * mm),
          *bullets(["Hỗ trợ <b>.mp4, .mov, .mkv, .avi, .webm</b>. Nên dùng video dọc 9:16; video lệch tỷ lệ sẽ được "
                    "cắt giữa cho đúng 9:16.",
                    "Càng nhiều video nguồn, các video xuất ra càng khác nhau."]),
          H2("Cắt & lọc cảnh"),
          *figure("03_cat_canh", "Hình 6 — Thông số cắt cảnh", max_h=85 * mm),
          *table(["Thông số", "Ý nghĩa", "Gợi ý"], [
              ["Tối thiểu (min_sec)", "Cảnh ngắn hơn bị loại", "1,5–3 giây"],
              ["Tối đa (max_sec)", "Cảnh dài hơn được chia đều, không cắt vụn", "4–8 giây"],
              ["Độ nhạy chuyển cảnh", "Thấp = tìm được nhiều điểm cắt hơn", "27 (mặc định); 20 nếu bỏ sót"],
              ["Lọc cảnh đứng yên", "Cao = loại mạnh cảnh ít chuyển động", "1,0 (mặc định)"]], [0.27, 0.45, 0.28]),
          *box("Lần sau nhanh hơn", "Kết quả phân tích cảnh được lưu lại. Dùng lại cùng video với cùng thông số thì app "
               "<b>không phân tích lại</b>, chỉ xáo trộn và xuất.", "ok"),
          PageBreak()]

story += [H1("6. Bước 2 — Âm thanh & Giọng AI"),
          *figure("04_am_thanh", "Hình 7 — Ba cách chọn âm thanh"),
          *table(["Chế độ", "Khi nào dùng", "Cần gì"], [
              ["Âm thanh có sẵn", "Đã có nhạc nền hoặc giọng thu sẵn", "File .mp3 / .wav / .m4a"],
              ["Tách tiếng từ video", "Muốn dùng lại âm thanh gốc của một video", "1 video có tiếng"],
              ["Giọng AI theo cảnh", "Muốn AI xem hình, tự viết lời lầy và đọc", "Key ElevenLabs + key LLM (OpenAI / Gemini)"]],
                [0.25, 0.43, 0.32]),
          P("<b>Độ dài video xuất = độ dài âm thanh.</b> App tự chọn và cắt cảnh cho vừa khít. Thiếu hình thì app "
            "<b>lặp lại cảnh</b> (không đặt 2 lần liền nhau, lần lặp đổi lật/zoom/màu) để luôn xuất đủ giọng."),
          H2("Giọng AI theo cảnh"),
          *steps(["App <b>dựng thứ tự cảnh trước</b> (theo thời lượng bạn chọn).",
                  "<b>AI xem 1 khung hình</b> của mỗi cảnh để biết cảnh đó quay gì (đầu xe, đuôi xe, tay mở nắp…). "
                  "Cảnh đã xem được nhớ lại, lần sau không tốn tiền.",
                  "AI viết <b>mỗi cảnh đúng 1 câu ngắn</b> nói về thứ đang hiện, theo phong cách đã chọn, kèm hook đầu và "
                  "lời kêu gọi cuối.",
                  "ElevenLabs đọc từng câu; <b>cảnh dài đúng bằng câu đọc</b>. Câu dài hơn cảnh quá nhiều thì AI rút gọn "
                  "rồi đọc lại; còn dư chút thì app ghép thêm cảnh phụ."]),
          *figure("05_kich_ban", "Hình 8 — Thẻ sản phẩm, phong cách và tuỳ chọn Giọng AI", max_h=150 * mm),
          *bullets(["<b>Thẻ sản phẩm</b> (2–4) lưu theo danh mục: đổi danh mục là đổi thẻ. AI chỉ dùng thông tin ở đây, "
                    "không bịa giá hay công dụng.",
                    "<b>Phong cách</b> (5): 20 kiểu cho cả bán hàng lẫn nuôi kênh (Chồng – vợ lầy, Bạn thân tao – mày, "
                    "Mấy bà ơi, POV kể chuyện, Hóng biến, Bạn có biết, Gen Z, Miền Tây…). Tick nhiều kiểu thì mỗi clip "
                    "một kiểu. Thêm kiểu riêng ở (6), mỗi dòng <font face='Mono'>Tên: mô tả</font>.",
                    "<b>Kịch bản gốc</b> (7) không bắt buộc — có thì AI lấy ý.",
                    "<b>Biểu cảm giọng Adam</b> (8): AI gắn tag như [amazed] WAOOOO, [chuckles] hé hé và từ đệm.",
                    "<b>Chữ hook</b> (9): câu hook to trên đầu video 2–3 giây đầu."]),
          PageBreak()]

story += [H1("7. Bước 3 — Xuất video"),
          *figure("06_so_luong", "Hình 9 — Số lượng video và cách dùng âm thanh", max_h=70 * mm),
          *table(["Kiểu", "Kết quả"], [
              ["Dùng chung âm thanh", "N video cùng một âm thanh/kịch bản; thứ tự và lựa chọn cảnh khác nhau."],
              ["Giọng AI theo cảnh", "Mỗi clip tự có lời riêng theo cảnh của nó, khác phong cách nếu tick nhiều "
               "kiểu, và được kiểm tra để không giống clip trước quá ngưỡng."]], [0.27, 0.73]),
          *figure("07_do_phan_giai", "Hình 10 — Độ phân giải (luôn khoá 9:16)", max_h=40 * mm),
          *figure("08_phu_de", "Hình 11 — Phụ đề tự động", max_h=70 * mm),
          *bullets(["Giọng AI: phụ đề lấy <b>đúng chữ trong kịch bản</b>, không sai chính tả. Âm thanh có sẵn: nhận "
                    "dạng <b>offline</b> bằng Whisper (đôi khi sai vài chữ).",
                    "<b>Kiểu TikTok</b>: chữ to đậm viết hoa, chữ đang đọc tô vàng. Luôn lưu kèm file <b>.srt</b>."]),
          *figure("09_thu_muc", "Hình 12 — Thư mục lưu video", max_h=35 * mm),
          H2("Nhạc nền"),
          *figure("09b_nhac_nen", "Hình 12b — Nhạc nền tự vặn nhỏ khi có giọng", max_h=45 * mm),
          H2("Hàng đợi nhiều danh mục"),
          *figure("09c_hang_doi", "Hình 12c — Xếp nhiều cấu hình rồi chạy một lần", max_h=70 * mm),
          *steps(["Chọn danh mục, chỉnh video / thẻ sản phẩm / phong cách như bình thường, bấm <b>Thêm cấu hình</b> (2).",
                  "Đổi danh mục khác, chỉnh tiếp, bấm Thêm. Lặp lại tuỳ ý.",
                  "Bấm <b>Chạy hàng đợi</b> (4). Mục nào lỗi được ghi lại, app vẫn chạy mục sau; cuối cùng hiện bảng "
                  "tổng kết."]),
          PageBreak()]

story += [H1("8. Bước 4 — Chống trùng lặp"),
          P("Giúp các video xuất ra <b>khác nhau về hình ảnh</b>, hạn chế bị nền tảng coi là nội dung trùng lặp. "
            "Mỗi video lấy <b>một giá trị ngẫu nhiên</b> trong khoảng Từ → Đến của mục được bật."),
          *figure("10_chong_trung", "Hình 13 — Các biến đổi nhẹ"),
          *table(["Biến đổi", "Khoảng gợi ý", "Ghi chú"], [
              ["Tốc độ", "1,01 → 1,05", "Chỉ đổi tốc độ hình, âm thanh giữ nguyên"],
              ["Độ sáng", "−0,03 → 0,03", "0 = giữ nguyên"],
              ["Tương phản", "0,97 → 1,06", "1,00 = giữ nguyên"],
              ["Độ bão hoà màu", "0,95 → 1,12", "1,00 = giữ nguyên"],
              ["Phóng to nhẹ", "1,00 → 1,06", "Cắt bớt mép, vẫn giữ 9:16"],
              ["Lật ngang", "Bật/tắt", "Không bật nếu video có chữ — chữ sẽ bị ngược"]], [0.25, 0.25, 0.5]),
          H2("Thứ tự các đoạn cắt"),
          *figure("10b_thu_tu_canh", "Hình 13b — Xáo trộn thứ tự cảnh", max_h=70 * mm),
          *bullets(["<b>Độ khác nhau</b> tính theo số cảnh trùng và số cặp cảnh liền kề trùng giữa 2 clip. Mặc định "
                    "60%; không đạt thì app ghi cảnh báo và dùng bản khác nhiều nhất.",
                    "Tắt xáo trộn khi muốn giữ đúng mạch thời gian của video nguồn."]),
          PageBreak()]

story += [H1("9. Bắt đầu xuất và theo dõi"),
          *steps(["Bấm <b>Bắt đầu xuất video</b>.",
                  "Theo dõi thanh tiến trình: <b>phân tích cảnh</b> → <b>chuẩn bị âm thanh</b> (đọc giọng AI, phụ đề) "
                  "→ <b>render từng video</b>.",
                  "Xong sẽ có thông báo danh sách file. Bấm <b>Thư mục xuất</b> để mở."]),
          *figure("14_dang_chay", "Hình 14 — Đang xuất video, nhật ký chi tiết đang mở"),
          *bullets(["Bấm <b>Hủy</b> để dừng sau bước đang chạy.",
                    "Khi có lỗi, nhật ký tự mở, dòng đỏ là lỗi. Thư mục tạm của lần chạy lỗi được giữ trong "
                    "<font face='Mono'>%LOCALAPPDATA%\\ClipForge916\\tmp</font> để kiểm tra; có thể xoá bất cứ lúc nào.",
                    "Mọi video xuất ra đều được app tự kiểm tra lại đúng 9:16 và đúng độ phân giải trước khi báo xong."]),
          PageBreak()]

story += [H1("10. Làm clip tương tự"),
          P("Có một video đã chạy tốt? Đưa nó vào, app làm thêm các clip <b>giống theo mức bạn chọn</b>."),
          *figure("15_clip_tuong_tu", "Hình 15 — Làm thêm clip từ một video đã xuất"),
          *steps(["Kéo thả video vào ô (1) rồi bấm <b>Phân tích</b> (2).",
                  "Xem kết quả (3): app nhận ra video của mình bằng <b>thông tin nhúng trong file</b>; nếu file đã bị "
                  "tải lại/nén lại thì nhận bằng <b>vân tay hình</b>.",
                  "Chọn độ giống hình (4), độ giống kịch bản (5) và số clip (6), bấm <b>Làm clip tương tự</b> (7)."]),
          *box("Video không do app làm?", "App báo rõ. Có thể bấm <b>Tái tạo kịch bản bằng Whisper</b> để lấy lời thoại "
               "đưa vào mục Giọng AI, cảnh lấy từ danh mục đang chọn. Nếu video nguồn của video gốc đã bị xóa, app "
               "báo tên file thiếu, không tự bịa cảnh.", "tip"),
          PageBreak()]

story += [H1("11. Quy trình mẫu"),
          H2("A. Một video từ nhạc có sẵn (không cần API)"),
          *steps(["Bước 1: kéo 2–3 video 9:16 vào danh sách.",
                  "Bước 2: chọn <b>Âm thanh có sẵn</b> → Chọn file nhạc .mp3.",
                  "Bước 3: N = 1, chọn <b>1080p</b>.",
                  "Bấm <b>Bắt đầu xuất video</b>."]),
          H2("B. Năm video giọng AI lầy theo cảnh"),
          *steps(["Thiết lập key ElevenLabs và OpenAI (hoặc Gemini) ở mục 4, bấm Lưu.",
                  "Chọn / tạo danh mục sản phẩm, Bước 1: thêm nhiều video nguồn (càng nhiều cảnh càng tốt).",
                  "Bước 2: chọn <b>Giọng AI</b>, thời lượng 20–30 giây, điền thẻ sản phẩm, tick 2–3 phong cách, bật "
                  "biểu cảm và chữ hook.",
                  "Bước 3: N = 5, bật phụ đề kiểu TikTok, chọn nhạc nền nếu muốn.",
                  "Bấm Bắt đầu. App xem cảnh, viết 5 lời khác nhau, đọc và xuất 5 video — không cần duyệt."]),
          H2("C. Dùng lại tiếng của video gốc, 3 phiên bản"),
          *steps(["Bước 1: thêm các video cảnh quay.",
                  "Bước 2: chọn <b>Tách tiếng từ video</b> → chọn video có lời thoại.",
                  "Bước 3: N = 3, <b>Dùng chung âm thanh</b>.",
                  "Bước 4: bật Tốc độ, Phóng to nhẹ (không lật nếu có chữ).",
                  "Bấm Bắt đầu."]),
          *box("Đủ cảnh chưa?", "Nên có <b>tổng thời lượng cảnh hợp lệ ≥ độ dài âm thanh</b>. Nếu thiếu, app vẫn xuất "
               "bằng cách lặp cảnh và ghi cảnh báo — thêm video nguồn để clip đa dạng hơn.", "tip"),
          PageBreak()]

story += [H1("12. Xử lý lỗi thường gặp"),
          *table(["Thông báo / hiện tượng", "Nguyên nhân", "Cách xử lý"], [
              ["Gemini: HTTP 404 … <i>no longer available</i>", "Model đã bị Google ngừng cấp",
               "Bấm <b>Tải danh sách model</b>, chọn gemini-3.6-flash, Lưu."],
              ["Gemini: HTTP 503 … <i>high demand</i>, hoặc chờ rất lâu", "Máy chủ Gemini quá tải (hay gặp ở gói free)",
               "App tự thử lại ~1 phút rồi dùng Model dự phòng. Vẫn lỗi: thử lại sau hoặc bật billing."],
              ["HTTP 429 … <i>quota</i>", "Hết hạn mức miễn phí", "Chờ qua ngày, bật billing / nâng gói, hoặc chuyển sang OpenAI."],
              ["Model “gemini-…” là model Gemini nhưng nhà cung cấp đang là openai", "Còn sót tên model của nhà cung cấp cũ",
               "Chọn lại nhà cung cấp (app tự đặt model đúng) rồi Lưu."],
              ["Biến tấu clip N: sau 5 lần vẫn chưa đạt…", "Kịch bản ngắn nên các bản khó khác nhau",
               "Không phải lỗi: app dùng bản khác nhiều nhất. Muốn khác hơn: viết kịch bản dài hơn."],
              ["ElevenLabs: HTTP 401", "Key sai hoặc đã bị xoá", "Tạo key mới, dán lại, bấm Kiểm tra key."],
              ["ElevenLabs: quota / 429", "Hết credit trong tháng", "Nâng gói, chờ reset, hoặc dùng eleven_flash_v2_5."],
              ["Cảnh báo: thiếu …s hình → đã lặp … cảnh", "Ít cảnh hơn độ dài giọng",
               "Không phải lỗi. Thêm video nguồn hoặc giảm Tối thiểu để clip đa dạng hơn."],
              ["Không có cảnh nào đạt yêu cầu", "Mọi cảnh đều đen/mờ/tĩnh/quá ngắn", "Đổi video, giảm Tối thiểu / Lọc tĩnh."],
              ["LLM đã làm mất/đổi … từ / chèn thêm … từ", "LLM tự sửa chữ khi thêm biểu cảm",
               "Bấm Bắt đầu lại, hoặc tắt AI thêm biểu cảm."],
              ["Đã hủy ở bước duyệt kịch bản", "Bạn bấm Hủy trong hộp duyệt", "Bấm Bắt đầu lại khi sẵn sàng."],
              ["Không đủ credit ElevenLabs: còn X, cần Y", "Tài khoản ElevenLabs sắp / đã hết credit tháng. App kiểm "
               "trước khi gọi AI và trước khi đọc nên chưa tốn tiền", "Nạp gói ElevenLabs hoặc dán key tài khoản khác; "
               "hoặc giảm số video / thời lượng."],
              ["Giọng AI cần thông tin sản phẩm / chủ đề", "Thẻ sản phẩm và kịch bản gốc đều trống",
               "Điền ít nhất Chủ đề / sản phẩm ở Bước 2."],
              ["Chọn ít nhất 1 phong cách kịch bản", "Chưa tick phong cách nào", "Tick 1 hoặc nhiều phong cách ở Bước 2."],
              ["AI xem hình / viết lời trả sai số lượng", "Model trả kết quả thiếu (hay gặp ở model rẻ)",
               "Bấm Bắt đầu lại; hoặc chọn model mạnh hơn (gpt-4.1-mini)."],
              ["Cảnh báo: câu dài hơn cảnh → rút gọn / ghép cảnh phụ", "Lời hơi dài so với cảnh",
               "Không phải lỗi. Giảm tốc độ thì ngược lại, tăng tốc độ đọc để câu gọn hơn."],
              ["Không tạo được biến tấu cho clip N đủ khác biệt", "Kịch bản quá ngắn hoặc ngưỡng quá chặt",
               "Tăng “Độ giống tối đa” lên 0,7; viết kịch bản dài hơn; thử lại."],
              ["Đã chọn GPU (h264_nvenc) nhưng không encode được", "Không có NVIDIA hoặc driver cũ",
               "Chọn <b>auto</b> hoặc libx264; cập nhật driver NVIDIA."],
              ["Không tìm thấy ffmpeg.exe", "Bản cài bị thiếu file (antivirus xoá…)", "Cài lại bằng file Setup."],
              ["Windows chặn khi cài", "File cài đặt chưa có chữ ký số", "More info → Run anyway."],
              ["Phụ đề sai vài chữ", "Model nhận dạng nhỏ, chạy offline", "Sửa file .srt cạnh video."],
              ["Chữ trong video bị ngược", "Đang bật Lật ngang", "Tắt Lật ngang ở Bước 4."]], [0.34, 0.27, 0.39]),
          *box("Cần hỗ trợ?", "Mở <b>Nhật ký</b>, copy các dòng màu đỏ và gửi kèm khi hỏi — trong đó có nguyên nhân "
               "chính xác.", "tip"),
          PageBreak()]

story += [H1("13. Câu hỏi thường gặp"),
          *table(["Câu hỏi", "Trả lời"], [
              ["Có cần mạng không?", "Chỉ khi dùng giọng AI và nhấn nhá/biến tấu. Phần còn lại chạy offline."],
              ["Video xuất dài bao nhiêu?", "Bằng đúng độ dài âm thanh (hoặc giọng AI) của video đó."],
              ["Có lặp cảnh không?", "Đủ hình thì không. Thiếu hình thì có lặp nhưng không liền nhau và đổi biến đổi. "
               "Giữa các video, app ưu tiên cảnh khác nhau và thứ tự khác nhau ≥ mức bạn đặt."],
              ["Làm sao biết video nào do app làm?", "Mỗi file mang thông tin nhúng ClipForge916 và được ghi vào sổ trên "
               "máy (mã file + vân tay hình). Trang Làm clip tương tự đọc lại được."],
              ["Máy không có card NVIDIA?", "Vẫn chạy bình thường bằng CPU, chỉ chậm hơn. Để Bộ mã hoá là auto."],
              ["API key lưu ở đâu?", "Chỉ trên máy bạn: %LOCALAPPDATA%\\ClipForge916\\settings.json."],
              ["Tên file xuất?", "ClipForge_&lt;ngày&gt;_&lt;giờ&gt;_01.mp4, _02.mp4… kèm .srt nếu bật phụ đề."],
              ["Kiểm tra app còn chạy tốt?", "Mở PowerShell và chạy lệnh tự kiểm tra bên dưới (kết quả trong "
               "selftest.json, mã thoát 0 = đạt)."]], [0.3, 0.7]),
          P("&quot;%LOCALAPPDATA%\\Programs\\ClipForge916\\ClipForge916.exe&quot; --selftest &quot;%TEMP%\\cf_selftest&quot;",
            "code"),
          Spacer(1, 10),
          *box("Chúc bạn làm video vui vẻ!", "ClipForge 9:16 — cắt cảnh, xáo trộn, lồng tiếng AI tiếng Việt, xuất 9:16 "
               "chuẩn nền tảng.", "ok")]


def build():
    doc = Doc(OUT)
    doc.multiBuild(story)
    print(OUT)


if __name__ == "__main__":
    build()
