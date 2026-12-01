# ClipForge 9:16

Nhập nhiều video 9:16 → tự cắt cảnh có nghĩa → xáo trộn → ghép âm thanh / giọng AI tiếng Việt → xuất 1 hoặc N video 9:16 (1080p / 2K / 4K).

> Tổng hợp cho người hỗ trợ ý tưởng: [docs/TONG_HOP_DU_AN.md](docs/TONG_HOP_DU_AN.md)

## Cấu trúc

| File | Vai trò |
|---|---|
| `clipforge/paths.py` | Tách file đóng gói (`_MEIPASS`) và dữ liệu ghi (`%LOCALAPPDATA%\ClipForge916`), tìm ffmpeg |
| `clipforge/settings.py` | Cài đặt (JSON) |
| `clipforge/db.py` | SQLite (WAL, NORMAL, INCREMENTAL, tự dọn): cache cảnh, log, danh mục sản phẩm, sổ video đã xuất |
| `clipforge/scenes.py` | PySceneDetect + lọc đen/mờ/tĩnh (OpenCV), chia min/max |
| `clipforge/shuffle.py` | Xáo trộn N video khớp độ dài audio; thiếu hình → lặp cảnh không liền nhau; độ khác nhau thứ tự; clip tương tự |
| `clipforge/ffmpeg_cmd.py` | Lệnh FFmpeg 9:16, NVENC/x264, biến đổi chống trùng, ffprobe |
| `clipforge/llm.py`, `textsim.py` | Gemini / OpenAI-compatible: viết theo thời lượng, nhấn nhá theo thư viện giọng, từ đệm, biến tấu |
| `clipforge/voice_tags.json` | Thư viện tag + câu mẫu giọng Adam (sửa được) |
| `clipforge/ident.py` | Nhận diện video do app làm: metadata MP4 → sha1 → vân tay hình (dHash) |
| `clipforge/tts.py` | `TTSProvider` + ElevenLabs (httpx), parser nhấn nhá |
| `clipforge/subtitles.py` | faster-whisper offline → .srt/.ass |
| `clipforge/pipeline.py` | Điều phối job |
| `clipforge/ui.py` | Giao diện PySide6 |

## Tính năng v1.2.1

- Kiểm credit ElevenLabs (`/v1/user/subscription`) trước khi AI xem hình (ước lượng) và trước khi đọc (chính xác);
  không đủ → dừng, chưa tốn tiền. Lỗi hết credit báo đúng “hết credit/quota”, không còn báo nhầm “API key sai”.
- Lời kêu gọi người dùng nhập: AI phải chép nguyên văn vào câu cuối; không đủ → app thay câu cuối bằng nguyên văn
  (giữ tag), không nối thêm; câu cuối không bị rút gọn.

## Tính năng v1.2

- **Giọng AI theo cảnh** (`pipeline.scene_mode`, `scenescript.py`): dựng thứ tự cảnh trước → AI xem 1 khung hình mỗi cảnh
  (OpenAI/Gemini vision, cache mô tả trong SQLite) → mỗi cảnh 1 câu ngắn theo phong cách → ElevenLabs đọc từng câu →
  cảnh dài đúng bằng câu (câu quá dài thì AI rút gọn, dư ít thì ghép cảnh phụ).
- `script_styles.json`: 20 phong cách (bán hàng + nuôi kênh) + phong cách tự thêm; tick nhiều → xoay vòng giữa các clip.
- Thẻ sản phẩm / chủ đề lưu theo danh mục (cột `categories.info`); lời kêu gọi luôn có ở câu cuối.
- Tốc độ đọc 0.7–2.0 (ElevenLabs phần ≤1.2 với v2.5, phần còn lại FFmpeg atempo), duyệt kịch bản mặc định tắt.
- Chữ hook đầu video, phụ đề kiểu TikTok (lấy chữ từ kịch bản), nhạc nền sidechain ducking, hàng đợi nhiều danh mục.
- OpenAI: chỉ liệt kê model chat, tự bỏ `temperature` cho model đời mới; đổi nhà cung cấp thì đổi model theo.

## Tính năng v1.1

- **Thời lượng clip** (Giọng AI): chọn 5–180 giây, AI viết lại kịch bản cho vừa; giọng lệch > ±10% thì chỉnh 1 vòng và đọc lại.
- **Thiếu hình**: lặp cảnh (không liền nhau, lần lặp đổi lật/zoom/màu), luôn xuất đủ giọng, ghi cảnh báo.
- **Thứ tự đoạn cắt**: bật/tắt xáo trộn, độ khác nhau tối thiểu giữa các clip (mặc định 60%), không để 2 cảnh cùng nguồn liền nhau.
- **Giọng đọc**: tốc độ 0.7–1.2, tag biểu cảm chỉ lấy từ thư viện giọng Adam, từ đệm (Tắt/Ít/Vừa/Nhiều), hộp duyệt kịch bản trước khi đọc.
- **Danh mục sản phẩm**: danh sách video riêng từng danh mục (1 video có thể ở nhiều danh mục), xuất vào `<thư mục xuất>/<danh mục>`.
- **Nhận diện video**: mỗi MP4 mang tag `comment=ClipForge916:<job>:<clip>` + manifest JSON; sổ SQLite lưu sha1 + vân tay hình.
- **Làm clip tương tự**: đưa video đã làm vào, chọn % giống hình / kịch bản, số clip.

## Dev

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe main.py
```

## Build file cài đặt

Cần `vendor\ffmpeg\ffmpeg.exe`, `vendor\ffmpeg\ffprobe.exe`, `vendor\whisper-small\` và Inno Setup 6.

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

Kết quả: `dist\Setup_ClipForge_9x16.exe`.

## Vì sao dùng FFmpeg 7.1.1 (không dùng bản mới nhất)

FFmpeg 9.x đòi NVENC API 13.1, tức driver NVIDIA ≥ 610. Trên máy driver cũ hơn (ví dụ 581.80), `h264_nvenc` không chạy được.
Bản 7.1.1 (GyanD/codexffmpeg, SHA256 `04861d33…a2d4`) chạy NVENC với driver cũ hơn. Máy không có NVIDIA thì tự chuyển sang `libx264`.

## Kiểm tra bản đã cài

```powershell
& "$env:LOCALAPPDATA\Programs\ClipForge916\ClipForge916.exe" --selftest "$env:TEMP\cf_selftest"
```
Kết quả nằm trong `selftest.json` (mã thoát 0 = đạt).

## Model ElevenLabs cho tiếng Việt

- `eleven_v3` (mặc định): hỗ trợ tiếng Việt và audio tag cảm xúc `[excited]`…; ngắt nghỉ chuyển thành `…`.
- `eleven_flash_v2_5` / `eleven_turbo_v2_5`: gửi `language_code=vi`, ngắt nghỉ dùng `<break time="…s" />`, bỏ tag cảm xúc.
- `eleven_multilingual_v2` **không** có tiếng Việt.
