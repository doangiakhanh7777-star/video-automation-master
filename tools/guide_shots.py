"""Chụp ảnh giao diện thật + đánh số chú thích → docs/guide/img/*.png và legends.json (cho make_guide.py).
Dùng thư mục dữ liệu tạm nên không lộ API key thật của người dùng."""
import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["CLIPFORGE_DATA_DIR"] = tempfile.mkdtemp(prefix="cf_guide_")
os.environ.setdefault("QT_SCALE_FACTOR", "2")  # ảnh nét khi in

from PySide6.QtCore import QPoint, QRect, QRectF, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFont, QPainter, QPen  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel, QWidget  # noqa: E402

from clipforge.ui import MainWindow, apply_theme  # noqa: E402

OUT = ROOT / "docs" / "guide" / "img"
OUT.mkdir(parents=True, exist_ok=True)
RED = QColor("#e11d48")
legends: dict[str, list[list[str]]] = {}

app = QApplication([])
apply_theme(app)
w = MainWindow()
w.resize(1260, 900)
w.show()
app.processEvents()


def settle():
    for _ in range(5):
        app.processEvents()


def shot(name: str, base: QWidget, marks: list[tuple[QWidget, str, str]], rect: QRect | None = None):
    """marks: (widget, tiêu đề, mô tả). Vẽ khung + số tròn lên ảnh chụp `base`."""
    settle()
    pix = base.grab(rect) if rect else base.grab()
    origin = rect.topLeft() if rect else QPoint(0, 0)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setFont(QFont("Segoe UI", 11, QFont.Bold))
    W, H = pix.width() / pix.devicePixelRatio(), pix.height() / pix.devicePixelRatio()
    rects = [QRect(wid.mapTo(base, QPoint(0, 0)) - origin, wid.size()).adjusted(-4, -4, 4, 4) for wid, _, _ in marks]
    p.setPen(QPen(RED, 2.6))
    p.setBrush(Qt.NoBrush)
    for r in rects:  # vẽ hết khung trước để không đè lên số tròn
        p.drawRoundedRect(QRectF(r), 10, 10)
    for i, r in enumerate(rects, 1):
        cx = min(max(r.left(), 15), W - 15)
        cy = min(max(r.top(), 15), H - 15)
        p.setPen(QPen(QColor("white"), 2.2))
        p.setBrush(RED)
        p.drawEllipse(QRectF(cx - 14, cy - 14, 28, 28))
        p.drawText(QRectF(cx - 14, cy - 14, 28, 28), Qt.AlignCenter, str(i))
    p.end()
    pix.save(str(OUT / f"{name}.png"))
    legends[name] = [[t, d] for _, t, d in marks]
    print("✓", name)


def card_of(widget: QWidget) -> QWidget:
    while widget.objectName() != "card":
        widget = widget.parentWidget()
    return widget


# ---------- Dữ liệu minh hoạ ----------
w.db.ensure_category("Bình giữ nhiệt Fanhouse")
w._load_categories("Bình giữ nhiệt Fanhouse")
w.video_list.add_paths([r"C:\Video\review_san_pham_01.mp4", r"C:\Video\review_san_pham_02.mp4",
                        r"C:\Video\canh_quay_them_9x16.mov"])
w.audio_path.setText(r"C:\Audio\nhac_nen_60s.mp3")
w.gpu_chip.setText("⚡ GPU NVIDIA sẵn sàng (NVENC)")

# 01 — Tổng quan
w.go(0)
shot("01_tong_quan", w, [
    (w.cat_box, "Danh mục sản phẩm", "Mỗi danh mục có danh sách video và thư mục xuất riêng, chống nhầm lẫn."),
    (w.nav.button(0).parentWidget(), "Thanh điều hướng",
     "Đi qua 4 bước theo thứ tự 1 → 4. Mục API & Cài đặt nằm riêng ở dưới."),
    (w.page_title, "Tên trang hiện tại", "Kèm một dòng giải thích ngắn bên dưới."),
    (w.stack, "Nội dung của bước", "Các ô nhập nền tím nhạt; bấm vào ô thì viền sáng lên."),
    (w.btn_start, "Bắt đầu xuất video", "Bấm sau khi đã chuẩn bị xong. App tự kiểm tra còn thiếu gì."),
    (w.progress, "Thanh tiến trình", "Hiện % hoàn thành và bước đang chạy ngay bên dưới."),
    (w.log_toggle, "Nhật ký", "Bật/tắt bảng ghi chi tiết. Tự mở khi có lỗi."),
    (w.btn_open, "Thư mục xuất", "Mở thư mục chứa video đã xuất."),
    (w.gpu_chip, "Trạng thái GPU", "Cho biết máy có dùng được GPU NVIDIA (nhanh hơn) hay sẽ dùng CPU."),
])

sidebar = w.cat_box.parentWidget()
cat_btns = {b.toolTip(): b for b in sidebar.findChildren(type(w.btn_start)) if b.toolTip()}
top = sidebar.rect()
top.setBottom(w.nav.button(5).geometry().bottom() + 12)
shot("16_danh_muc", sidebar, [
    (w.cat_box, "Chọn danh mục", "Đổi danh mục thì danh sách video ở Bước 1 đổi theo."),
    (cat_btns["Thêm danh mục"], "Thêm danh mục", "Đặt tên theo sản phẩm, ví dụ “Bình giữ nhiệt Fanhouse”."),
    (cat_btns["Đổi tên danh mục"], "Đổi tên", "Đổi tên danh mục đang chọn."),
    (cat_btns["Xóa danh mục (không xóa file video)"], "Xóa danh mục", "Chỉ xóa danh sách trong app, không xóa file video."),
], rect=top)

# 02, 03 — Video nguồn
shot("02_video_nguon", card_of(w.video_list), [
    (w.video_list, "Khu vực danh sách", "Kéo & thả file video từ Explorer vào đây. Mỗi dòng là 1 video."),
    (w.video_count.parentWidget().findChildren(type(w.btn_start))[0], "Thêm video", "Mở hộp thoại chọn nhiều file cùng lúc."),
    (w.video_count.parentWidget().findChildren(type(w.btn_start))[1], "Xóa mục chọn",
     "Chọn dòng (giữ Ctrl để chọn nhiều) rồi bấm để bỏ khỏi danh sách."),
    (w.video_count.parentWidget().findChildren(type(w.btn_start))[2], "Xóa hết", "Làm trống danh sách."),
    (w.video_count, "Số video", "Tổng số video đang có trong danh sách."),
])
shot("03_cat_canh", card_of(w.min_sec), [
    (w.min_sec, "Tối thiểu (giây)", "Cảnh ngắn hơn bị bỏ. Gợi ý 1.5–3 giây."),
    (w.max_sec, "Tối đa (giây)", "Cảnh dài hơn được chia đều. Gợi ý 4–8 giây."),
    (w.cut_thr, "Độ nhạy chuyển cảnh", "Giảm (vd 20) nếu app bỏ sót điểm chuyển cảnh; tăng nếu cắt vụn."),
    (w.static_thr, "Lọc cảnh đứng yên", "Tăng để loại mạnh cảnh ít chuyển động; giảm nếu bị loại quá nhiều."),
])

# 04, 05 — Âm thanh
w.go(1)
w.rb_file.setChecked(True)
shot("04_am_thanh", w, [
    (w.rb_file, "Âm thanh có sẵn", "Dùng file .mp3 / .wav / .m4a (nhạc, giọng thu sẵn…)."),
    (w.rb_video, "Tách tiếng từ video", "Lấy âm thanh gốc của 1 video có tiếng."),
    (w.rb_tts, "Giọng AI tiếng Việt", "ElevenLabs đọc kịch bản bạn nhập (cần API key)."),
    (w.audio_path.parentWidget(), "Chọn file", "Bấm “Chọn file…” để chọn file âm thanh hoặc video có tiếng."),
])
w.rb_tts.setChecked(True)
w.info_topic.setText("Bình giữ nhiệt Fanhouse 700ml")
w.info_facts.setPlainText("Inox 316L phủ sứ\nGiữ nóng lạnh cả ngày\nCó ống hút, quai xách")
w.info_cta.setText("bấm giỏ hàng góc trái")
w.script.setPlainText("Đừng mua cái bình này nếu các bác không mê đồ dễ thương nha!")
open_api_btn = [b for b in card_of(w.script).findChildren(type(w.btn_start)) if "API" in b.text()][0]
shot("05_kich_ban", card_of(w.script), [
    (w.clip_sec, "Thời lượng clip", "Độ dài dự kiến. Video thực tế dài đúng bằng giọng đọc."),
    (w.info_topic, "Chủ đề / sản phẩm", "Lưu riêng theo danh mục đang chọn."),
    (w.info_facts, "Thông tin chính", "Điểm nổi bật, giá, khuyến mãi. AI chỉ dùng thông tin ở đây."),
    (w.info_cta, "Kêu gọi cuối video", "Câu cuối luôn đọc nguyên văn câu này (AI không chép đúng thì app thay)."),
    (w.style_list, "Phong cách", "Tick nhiều kiểu → mỗi clip một kiểu (xoay vòng). Rê chuột để xem mô tả."),
    (w.custom_style_box, "Phong cách tự thêm", "Mỗi dòng “Tên: mô tả”, hiện ngay trong danh sách."),
    (w.script, "Kịch bản gốc", "Không bắt buộc. AI lấy ý rồi viết lại theo từng cảnh."),
    (w.chk_emph, "Biểu cảm giọng Adam", "AI gắn tag cảm xúc + từ đệm vào từng câu."),
    (w.chk_hook, "Chữ hook", "Câu hook to trên đầu video 2–3 giây đầu."),
    (open_api_btn, "Mở API & Cài đặt", "Đi nhanh tới trang nhập key và chọn giọng."),
])
w.rb_file.setChecked(True)

# 06–09 — Xuất video
w.go(2)
w.count.setValue(3)
shot("06_so_luong", card_of(w.count), [
    (w.count, "Số video (N)", "Muốn xuất bao nhiêu video khác nhau từ cùng nguồn."),
    (w.rb_shared, "Dùng chung âm thanh", "Âm thanh có sẵn: cả N video dùng 1 âm thanh, thứ tự cảnh khác nhau."),
    (w.variant_hint, "Giọng AI", "Mỗi clip tự có lời riêng theo cảnh của nó, không cần chọn ở đây."),
])
shot("07_do_phan_giai", card_of(w.res_buttons[0]), [
    (w.res_buttons[0], "1080p", "1080×1920 — chuẩn TikTok/Reels/Shorts, xuất nhanh nhất."),
    (w.res_buttons[1], "2K", "1440×2560 — nét hơn, file lớn hơn."),
    (w.res_buttons[2], "4K", "2160×3840 — nét nhất, lâu nhất; nên có GPU."),
])
w.chk_subs.setChecked(True)
shot("08_phu_de", card_of(w.chk_subs), [
    (w.chk_subs, "Bật phụ đề", "Giọng AI: lấy đúng chữ kịch bản. Âm thanh có sẵn: nhận dạng offline."),
    (w.chk_tiktok, "Kiểu TikTok", "Chữ to đậm, viết hoa, tô vàng từng chữ đang đọc."),
    (w.sub_font, "Cỡ chữ", "Tính theo khung 1080p; app tự phóng to theo độ phân giải."),
    (w.sub_pos, "Vị trí", "bottom = dưới, middle = giữa, top = trên."),
])
w.out_dir.setText(r"C:\Users\Ban\Videos\ClipForge")
shot("09_thu_muc", card_of(w.out_dir), [
    (w.out_dir.parentWidget(), "Thư mục lưu", "Video lưu vào <thư mục>\\<danh mục>\\ClipForge_<ngày giờ>_01.mp4…"),
])
w.music_path.setText(r"C:\Nhac\nhac_nen_vui.mp3")
shot("09b_nhac_nen", card_of(w.music_path), [
    (w.music_path, "File nhạc nền", "Nhạc tự lặp cho đủ độ dài video."),
    (w.music_vol, "Âm lượng nhạc", "So với giọng; nhạc tự vặn nhỏ khi có giọng đọc. Gợi ý 15–25%."),
])
for lb in ("Bình giữ nhiệt Fanhouse · 5 video · Giọng AI", "Xe máy X · 3 video · Giọng AI",
           "Mẹo nấu ăn · 4 video · âm thanh có sẵn"):
    w.queue_list.addItem(f"{w.queue_list.count() + 1}. {lb}")
q_btns = {b.text().strip(): b for b in card_of(w.queue_list).findChildren(type(w.btn_start))}
shot("09c_hang_doi", card_of(w.queue_list), [
    (w.queue_list, "Danh sách chờ", "Mỗi dòng là 1 cấu hình (danh mục, số video, kiểu âm thanh)."),
    (next(b for t, b in q_btns.items() if "Thêm" in t), "Thêm cấu hình", "Chỉnh xong 1 danh mục thì bấm để xếp hàng."),
    (next(b for t, b in q_btns.items() if "Xóa" in t), "Xóa mục chọn", "Bỏ cấu hình đã xếp nhầm."),
    (w.btn_queue_run, "Chạy hàng đợi", "Xuất lần lượt; mục lỗi được ghi lại, app chạy tiếp mục sau."),
])
w.queue_list.clear()

# 10 — Chống trùng lặp
w.go(3)
w.flip.setChecked(False)
cb_speed, s1, s2 = w.tf["speed"]
shot("10_chong_trung", card_of(w.flip), [
    (w.flip, "Lật ngang", "Lật gương toàn bộ hình. Không nên bật nếu video có chữ (chữ sẽ bị ngược)."),
    (cb_speed, "Bật/tắt từng biến đổi", "Tick để dùng; bỏ tick thì giữ nguyên."),
    (s1, "Giá trị “Từ”", "Mức thấp nhất của khoảng ngẫu nhiên."),
    (s2, "Giá trị “Đến”", "Mức cao nhất. Mỗi video lấy 1 giá trị ngẫu nhiên giữa Từ và Đến."),
])

shot("10b_thu_tu_canh", card_of(w.chk_shuffle), [
    (w.chk_shuffle, "Xáo trộn thứ tự cảnh", "Tắt thì giữ thứ tự thời gian như video nguồn."),
    (w.min_diff, "Độ khác nhau tối thiểu", "Các clip phải khác nhau ít nhất mức này (mặc định 60%)."),
    (w.chk_spread, "Không để 2 cảnh cùng nguồn liền nhau", "Xen kẽ cảnh từ nhiều video nguồn khi đủ cảnh."),
])

# 15 — Làm clip tương tự
w.go(4)
w.sim_path.setText(r"C:\Users\Ban\Videos\ClipForge\Bình giữ nhiệt Fanhouse\ClipForge_20261130_101522_01.mp4")
w.sim_info.setText("✅ Video do ClipForge làm (nhận ra qua thông tin nhúng). Danh mục: Bình giữ nhiệt Fanhouse · "
                   "9 cảnh · 30.2s · âm thanh: Giọng AI\nKịch bản: Trời ơi nhìn mấy bé mèo này nè! Bình Fanhouse "
                   "700ml, inox 316L, giữ nóng giữ lạnh cả ngày…")
w.sim_manifest = {}
w.btn_sim_start.setEnabled(True)
sim_inner = w.stack.currentWidget().widget()
sim_cards = [card_of(w.sim_path), card_of(w.sim_count)]
shot("15_clip_tuong_tu", sim_inner, [
    (w.sim_path, "Video đã làm", "Kéo thả hoặc bấm Chọn… một video ClipForge đã xuất."),
    (w.btn_sim_analyze, "Phân tích", "App đọc lại cảnh, kịch bản, giọng, biến đổi của video đó."),
    (w.sim_info, "Kết quả", "Cho biết có phải video do app làm không và nhận ra bằng cách nào."),
    (w.sim_visual, "Độ giống hình", "100% = giữ nguyên cảnh và thứ tự; thấp = thay nhiều cảnh mới."),
    (w.sim_script, "Độ giống kịch bản", "AI viết lại kịch bản giống bản gốc khoảng mức này (±10%)."),
    (w.sim_count, "Số clip", "Số clip tương tự cần làm thêm (1–20)."),
    (w.btn_sim_start, "Làm clip tương tự", "Bắt đầu xuất. Video lưu vào thư mục của danh mục."),
], rect=sim_cards[0].geometry().united(sim_cards[1].geometry()).adjusted(-6, -6, 6, 6))

# 11–13 — API & Cài đặt
w.go(5)
w.el_key.setText("demo-elevenlabs-key-0000000000000000")
w.voice_pick.clear()
for name, vid in [("Adam - Dominant, Firm", "pNInz6obpgDQGcFmaJgB"), ("Sarah - Mature, Reassuring", "EXAVITQu4vr4xnSDxMaL")]:
    w.voice_pick.addItem(f"{name}   ·   {vid}", vid)
w.el_voice.setText("pNInz6obpgDQGcFmaJgB")
w.el_status.setText("✅ Key hợp lệ — tải được 21 giọng. Chọn giọng rồi bấm Lưu.")
eye_el = card_of(w.el_key).findChildren(type(w.btn_start), "soft")[0]
shot("11_elevenlabs", card_of(w.el_key), [
    (w.el_key, "API key ElevenLabs", "Dán key lấy tại elevenlabs.io/app/settings/api-keys."),
    (eye_el, "Hiện / ẩn key", "Bấm để xem lại key vừa dán."),
    (w.btn_voices, "Kiểm tra key & tải giọng", "Kiểm tra key và tải danh sách giọng của tài khoản."),
    (w.voice_pick, "Chọn giọng", "Chọn theo tên; Voice ID tự điền."),
    (w.el_voice, "Voice ID", "Mã giọng đang dùng (có thể dán tay)."),
    (w.el_model, "Model", "eleven_v3: giàu cảm xúc. eleven_flash_v2_5: nhanh, tốn nửa credit."),
    (w.el_status, "Kết quả kiểm tra", "Dấu tích xanh = dùng được; dấu X đỏ kèm lý do nếu lỗi."),
])
shot("11b_giong_doc", card_of(w.voice_speed), [
    (w.voice_speed, "Tốc độ đọc", "0.70 → 2.00 (1.00 = bình thường). Trên 1.6 tiếng Việt khó nghe."),
    (w.filler_level, "Mức chèn từ đệm", "Tắt / Ít (≈ 4 câu 1 từ) / Vừa (≈ 2 câu 1 từ) / Nhiều (mỗi câu)."),
    (w.filler_words, "Danh sách từ đệm", "Mỗi dòng 1 từ/cụm. AI chỉ được chèn từ trong danh sách này."),
    (w.chk_review, "Duyệt trước khi đọc", "Mặc định tắt. Tick nếu muốn xem / sửa lời trước khi tốn credit đọc."),
])
w.llm_key.setText("demo-gemini-key-000000000000000000")
w.llm_model.clear()
w.llm_model.addItems(["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash"])
w.llm_model.setCurrentText("gemini-3.6-flash")
w.llm_status.setText("✅ Kết nối được. LLM trả lời: “OK”")
shot("12_llm", card_of(w.llm_key), [
    (w.llm_provider, "Nhà cung cấp", "gemini = Google Gemini; openai = OpenAI hoặc dịch vụ tương thích."),
    (w.llm_key, "API key LLM", "Key Gemini lấy tại aistudio.google.com/apikey."),
    (w.llm_model, "Model", "Gợi ý: gemini-3.6-flash. Có thể gõ tay tên model khác."),
    (w.btn_models, "Tải danh sách model", "Lấy đúng các model key của bạn được dùng — tránh lỗi 404."),
    (w.llm_fallback, "Model dự phòng", "Model chính quá tải (503) dù đã thử lại ~1 phút thì app tự chuyển sang model này."),
    (w.llm_url, "Base URL", "Chỉ dùng khi chọn openai (dịch vụ tương thích OpenAI)."),
    (w.sim, "Độ giống tối đa", "Bản biến tấu giống bản khác hơn mức này sẽ bị AI viết lại."),
    (w.btn_llm, "Kiểm tra kết nối", "Gửi thử 1 câu để chắc key + model chạy được."),
    (w.llm_status, "Kết quả", "Dấu tích xanh, hoặc dấu X đỏ kèm lý do (404, 503, 429…)."),
])
sys_card = card_of(w.encoder)
foot = w.btn_save.parentWidget()
inner = sys_card.parentWidget()
area = sys_card.geometry().united(foot.geometry()).adjusted(-6, -6, 6, 6)
gpu_btn = [b for b in sys_card.findChildren(type(w.btn_start)) if "GPU" in b.text()][0]
shot("13_he_thong", inner, [
    (w.encoder, "Bộ mã hóa", "auto (khuyên dùng): có GPU NVIDIA thì dùng GPU, không thì CPU."),
    (gpu_btn, "Kiểm tra GPU", "Kiểm tra máy có encode được bằng GPU NVIDIA không."),
    (w.whisper, "Model phụ đề", "Để trống = dùng model có sẵn trong app."),
    (w.btn_save, "Lưu cài đặt", "Bấm sau khi nhập key/chọn giọng. Lần sau mở app vẫn còn."),
], rect=area)

# 14 — Đang chạy
w.go(0)
w._busy(True)
w.on_progress(52.4, "Render video 2/3: cảnh 14")
w.log_toggle.setChecked(True)
w.logbox.clear()
for lvl, msg in [("INFO", "Encoder: h264_nvenc | 1080x1920 | 3 video"),
                 ("INFO", "review_san_pham_01.mp4: 38 điểm cảnh → 52 đoạn → giữ 41, loại {'tĩnh': 7, 'mờ': 4}"),
                 ("INFO", "Tổng 117 cảnh hợp lệ, 486.2s"),
                 ("INFO", "Độ dài âm thanh: 58.4s, 61.0s, 57.2s"),
                 ("INFO", "✔ ClipForge_20261130_101522_01.mp4: 1080x1920, 58.4s")]:
    w.append_log(lvl, msg)
shot("14_dang_chay", w, [
    (w.btn_start, "Đang xử lý", "Nút bị khóa trong lúc chạy để tránh bấm 2 lần."),
    (w.btn_cancel, "Hủy", "Dừng sau bước hiện tại."),
    (w.progress, "Tiến trình", "Phân tích cảnh → âm thanh → render từng video."),
    (w.status, "Bước hiện tại", "Cho biết đang làm gì (vd render video 2/3)."),
    (w.logbox, "Nhật ký chi tiết", "Dòng đỏ = lỗi, vàng = cảnh báo. Gửi nội dung này khi cần hỗ trợ."),
])
w._busy(False)

(OUT.parent / "legends.json").write_text(json.dumps(legends, ensure_ascii=False, indent=1), encoding="utf-8")
print("Xong:", OUT)
