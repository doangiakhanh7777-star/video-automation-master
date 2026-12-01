# Note cho bản sau (v1.2.2) — CHƯA CODE

## 1. Trang 3 "Xuất video": 2 ô xám khi dùng Giọng AI trông như lỗi

**Hiện trạng (v1.2.1):** đã bật Giọng AI ở trang 2 thì ô "Dùng chung âm thanh" và "Biến tấu kịch bản" ở trang 3 bị khóa xám.
Người dùng tưởng app không cho chọn giọng AI.
- `ui.py` `_sync`: `rb_shared.setEnabled(not tts)`, `rb_variant.setEnabled(False)` (luôn khóa).
- Ô "Biến tấu kịch bản" từ v1.2 không bao giờ bấm được nữa. Giọng AI theo cảnh đã thay nó: mỗi clip có lời riêng.

**Cần làm:**
- Giọng AI: **ẩn hẳn** 2 ô, thay bằng dòng "Giọng AI: N video, mỗi video tự có lời riêng theo cảnh" (N cập nhật theo ô số video).
- **Bỏ ô "Biến tấu kịch bản"** (`rb_variant`) và nhánh `script_mode="variants"` khi tạo Job từ UI. Trước khi bỏ, kiểm tra
  `prepare_audio` còn cần `variants` cho chế độ "Làm clip tương tự" hay không.
- Âm thanh có sẵn / tách từ video: chỉ còn N video dùng chung 1 âm thanh. Cân nhắc bỏ luôn ô "Dùng chung", chỉ để dòng giải thích.
- Sửa ảnh `06_so_luong` trong `tools/guide_shots.py` và phần mô tả trong `tools/make_guide.py` cho khớp.
- Test UI: bật TTS → 2 ô ẩn, dòng N video hiện đúng số; tắt TTS → hiện lại.

## Đang chờ người dùng báo (không tự làm)
- Logo góc phải dưới video: "tạm thời chưa cần, nào cần tao báo làm sau".
