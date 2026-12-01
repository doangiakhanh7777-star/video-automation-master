# PROMPT giao Claude Code: ClipForge 9:16 v1.1

## Cách làm (bắt buộc)
- **Tiết kiệm token:**
  - Grep trước, chỉ Read đúng đoạn cần sửa (dùng offset/limit). Không đọc lại file vừa sửa.
  - Không giải thích dài, không chép lại spec.
  - Báo cáo 1–2 dòng sau mỗi mục.
- **Code:** Python 3.12 hiện đại, ngắn gọn, phẳng (dataclass, pathlib, match, type hint). Không thêm lớp trừu tượng. Không thêm thư viện mới nếu không bắt buộc.
- **Không bỏ qua lỗi:**
  - Không `except: pass`, không nuốt Exception, không skip/xfail test.
  - Không tự cắt tính năng, không tự đổi công cụ.
  - Gặp lỗi môi trường/thư viện/build/API → DỪNG, báo nguyên nhân gốc, hỏi user.
  - Mọi xử lý tự động (lặp cảnh, chỉnh kịch bản, chuyển model…) phải ghi INFO/WARN vào Nhật ký.
- **Nhịp làm:** mỗi mục làm theo vòng code → test của mục đó → mục sau. Cuối cùng: full pytest → build → cài → selftest.
- **Khi chạy Python/build:** luôn đặt `PYTHONIOENCODING=utf-8`, vì đường dẫn dự án có dấu (PHẦN MỀM). Gọi build bằng `powershell -NoProfile -ExecutionPolicy Bypass -File build.ps1`.

## Bối cảnh (đừng khám phá lại)
- Dự án `D:\PHẦN MỀM VIDEO`, venv `.venv`. Cấu trúc xem `README.md`. Hiện có 89 test pass.
- v1.0.0 đã cài ở `%LOCALAPPDATA%\Programs\ClipForge916`. Dữ liệu ở `%LOCALAPPDATA%\ClipForge916` (`settings.json`, `cache.db`).
- Các file và hàm chính:
  - `shuffle.py`: `plan_videos`, `NotEnoughScenes`
  - `pipeline.py`: `Job`, `run_job`, `prepare_audio`
  - `llm.py`: `chat` (đã có retry + `fallback_model`), `emphasize`, `make_variants`
  - `tts.py`: `TAG_RE`, `has_markup`, `to_provider_markup`, `ElevenLabsTTS`
  - `ffmpeg_cmd.py`: `segment_cmd`, `final_cmd`, `verify_output`
  - `db.py`: `Cache`
  - `settings.py`: `Settings` (key lạ bị bỏ qua, field mới tự lấy mặc định)
  - `ui.py`: `MainWindow`, các trang `PAGES`, `Task` (QThread), `Worker`
- Test đã cô lập data dir qua `CLIPFORGE_DATA_DIR` (conftest). Test **tuyệt đối không** được đụng data dir thật.
- Không nâng FFmpeg vendor 7.1.1 (driver NVIDIA 581 không chạy NVENC của bản mới). Whisper nhận audio đã giải mã bằng ffmpeg vì PyAV 19 lỗi.
- Chi tiết bổ sung ở `docs/NOTE_thieu_thoi_luong.md`. Chỉ đọc mục được dẫn. Chỗ nào note khác prompt này thì **theo prompt này**.

## Việc cần làm (theo thứ tự)

### 1. Chọn thời lượng clip, kịch bản tự viết theo thời lượng (chế độ Giọng AI)
- Trang Âm thanh: khi chọn Giọng AI, hiện ô **Thời lượng clip (giây)**: 5–180, mặc định 30.
- LLM viết lại **mọi** kịch bản cho vừa thời lượng: cả clip 1 lẫn các bản biến tấu.
  - Số từ mục tiêu = giây × `words_per_sec` × 0.87 (chừa chỗ cho tag/từ đệm ở mục 4).
  - `words_per_sec` mặc định 2.8. Sau mỗi lần đọc, đo lại từ file mp3 và lưu vào Settings.
  - Giữ ý chính, không bịa thông tin.
- Sau khi đọc giọng (TTS), đo độ dài:
  - Lệch quá ±10% → 1 vòng nhờ LLM chỉnh số từ rồi đọc lại.
  - Vẫn lệch → chấp nhận, ghi WARN. Độ dài video theo độ dài giọng.
- Chế độ file âm thanh / tách tiếng từ video: giữ nguyên như cũ.
- Test (mock LLM + TTS):
  - Prompt gửi LLM có số từ mục tiêu.
  - Lệch 20% → đọc lại đúng 1 lần.
  - Lệch 5% → không đọc lại.

### 2. Thiếu hình → lặp cảnh, luôn xuất đủ giọng (kịch bản KHÔNG co lại)
- `plan_videos` không raise khi thiếu hình. Chỉ raise khi không có cảnh hợp lệ nào.
- Thiếu thì dùng lại cảnh:
  - Không đặt hai lần liền nhau.
  - Ưu tiên cảnh ít dùng.
  - Lần lặp phải khác đi: ngược trạng thái lật, zoom khác hoặc màu khác. `Clip` mang biến đổi riêng để `segment_cmd` áp dụng.
- Trả kèm cảnh báo → WARN `Video N: thiếu Xs hình, đã lặp K cảnh`.
- Mỗi clip xử lý độc lập. Xong job, popup tóm tắt các clip đã phải lặp cảnh.
- Sửa test cũ đang kỳ vọng `NotEnoughScenes`. Riêng `test_not_enough_scenes_is_reported` đổi thành: audio 60s + ít cảnh → xuất đủ ~60s, ffprobe đúng độ dài, không có hai cảnh lặp liền nhau.

### 3. Xáo trộn thứ tự cảnh (trang "4. Chống trùng lặp")
- Thêm thẻ mới với 3 tùy chọn:
  - ☑ **Xáo trộn thứ tự cảnh**: mặc định bật. Tắt = giữ thứ tự thời gian của video nguồn.
  - **Độ khác nhau tối thiểu giữa các clip**: mặc định **60%**, chỉnh trong 30–95%.
  - ☑ **Không để 2 cảnh cùng video nguồn đứng liền nhau**: mặc định bật, chỉ áp dụng khi đủ cảnh.
- Công thức: độ khác nhau = 1 − (0.5 × tỉ lệ cảnh trùng + 0.5 × tỉ lệ cặp liền kề trùng).
  - Xáo 30 lần vẫn không đạt → WARN, xuất bản có độ khác nhau cao nhất.
  - Ghi Nhật ký độ khác nhau của từng clip.
- Lưu cả 3 tùy chọn vào Settings. Dùng chung luật "không liền nhau" với mục 2.
- Test:
  - Tắt xáo → giữ đúng thứ tự gốc.
  - Có ngưỡng → mọi cặp clip đều đạt ngưỡng.
  - Không có hai cảnh cùng nguồn liền nhau.

### 4. Giọng đọc
- **a. Tốc độ đọc:**
  - Thanh 0.7–1.2, mặc định 1.0, đặt ở trang API & Cài đặt. Truyền vào ElevenLabs `voice_settings.speed`.
  - Kiểm tra bằng 1 request thật ≤ 20 ký tự xem eleven_v3 có nhận tham số này không. Không nhận → dùng ffmpeg `atempo` sau khi đọc, và ghi chú cạnh thanh trượt.
- **b. Thư viện biểu cảm giọng Adam:**
  - Tạo `clipforge/voice_tags.json` từ bảng ở NOTE mục G2, dạng nhóm → danh sách `[tag, câu mẫu]`. Nhớ đóng gói file này vào `clipforge.spec`.
  - Viết lại `EMPHASIS_SYSTEM`:
    - Chỉ dùng tag có trong thư viện.
    - Được chèn câu cảm thán mẫu ở chỗ hợp ngữ cảnh (ví dụ mở đầu dùng nhóm "Mở đầu").
  - Đổi cách kiểm tra (bỏ ngưỡng similarity ≥ 0.85): mọi từ của kịch bản gốc còn nguyên và đúng thứ tự (kiểm tra subsequence); phần thêm vào ≤ 15% số từ.
  - Thứ tự xử lý: viết cho vừa thời lượng (mục 1) → nhấn nhá → chèn từ đệm.
  - Kịch bản user tự gắn tag → giữ nguyên (đã có, đừng phá).
- **c. Từ đệm / thô tục:**
  - Danh sách sửa được trong app. Mặc định: `đèo mẹ, đéo má, đẹo móe, trời quơi`.
  - Mức chèn: Tắt / **Ít (mặc định)** ≈ 1 từ mỗi 4 câu / Vừa ≈ 1 từ mỗi 2 câu / Nhiều ≈ mỗi câu 1 từ.
  - LLM chỉ được chèn từ trong danh sách, không chèn hai lần liền nhau.
  - LLM từ chối hoặc không chèn → chèn theo luật cố định (sau câu mở đầu, trước câu chốt). Ghi Nhật ký số từ đã chèn.
- **d. Màn hình duyệt trước khi đọc:**
  - Hộp thoại liệt kê kịch bản từng clip: sửa được, hiện số giây ước tính. Hai nút: "Đọc giọng" / "Hủy".
  - Ô tick **Bỏ qua bước duyệt** ở trang API & Cài đặt, mặc định tắt.
  - `Worker` chạy trong QThread → chờ UI bằng signal + `threading.Event`. Bấm "Hủy" → job dừng sạch (kiểu `Cancelled`).
- Test: subsequence pass/fail, mức Ít/Vừa đúng số từ chèn, luật chèn dự phòng, bước duyệt sửa kịch bản thì TTS nhận đúng bản đã sửa.

### 5. Danh mục sản phẩm
- `db.py` thêm bảng (dùng `CREATE TABLE IF NOT EXISTS`, không xóa bảng hay cache cũ):
  - `categories(id, name UNIQUE, created)`
  - `category_videos(category_id, path, added)`: **một video được nằm ở nhiều danh mục**
  - `outputs(id, category_id, path, sha1, job_id, clip_no, manifest JSON, phash, created)`
- UI:
  - Combobox **Danh mục** ở đầu sidebar, kèm nút Thêm / Đổi tên / Xóa. Xóa phải hỏi xác nhận, và không xóa file video.
  - Trang 1 chỉ hiện video của danh mục đang chọn, tự lưu khi thêm/bỏ.
  - Thư mục xuất = `output_dir/<tên danh mục>`.
  - Tiêu đề cửa sổ và nút Bắt đầu hiện tên danh mục.
  - Lần đầu mở app tự tạo danh mục "Chung". Nhớ danh mục chọn lần cuối (Settings).
- Test: thêm/xóa danh mục, một video nằm ở 2 danh mục, chuyển danh mục thì danh sách video đổi theo, migration trên `cache.db` cũ không mất dữ liệu.

### 6. Nhận diện video do app làm ra (CHƯA làm logo, user sẽ báo sau)
- `final_cmd` ghi metadata MP4:
  - `comment=ClipForge916:<job_id>:<clip_no>`
  - `description=<manifest JSON gọn>`: danh mục, danh sách cảnh (source/start/dur/biến đổi), kịch bản, tốc độ đọc, tham số.
- Lưu vào bảng `outputs`: manifest + sha1 + phash. Phash = dHash 64-bit của 5 khung hình cách đều, tính bằng OpenCV.
- `identify(path)`: thử lần lượt metadata → sha1 → phash (Hamming trung bình ≤ 10). Trả về manifest hoặc None.
- Test:
  - Đọc lại được metadata của file vừa xuất.
  - Xóa metadata (`-map_metadata -1`) → vẫn nhận ra qua sha1.
  - Nén lại (re-encode crf 30) → vẫn nhận ra qua phash.

### 7. Trang mới "5. Làm clip tương tự" (đặt trước trang API)
- Kéo 1 video vào → chạy `identify`:
  - Có manifest → hiện danh mục, số cảnh, kịch bản, thời lượng.
  - Không có → báo "Video không do ClipForge làm". Chỉ tái tạo kịch bản bằng Whisper, cảnh lấy từ danh mục đang chọn.
- Ba thanh: **Độ giống hình (%)**, **Độ giống kịch bản (%)**, **Số clip** (1–20).
- Hình: chọn cảnh để độ giống ≈ % đã chọn, dùng thước đo của mục 3.
- Kịch bản: `make_variants` thêm ngưỡng dưới, độ giống phải nằm trong [p − 10%, p + 10%].
- Giọng, tốc độ, biến đổi giữ giống video gốc, trừ khi user đổi.
- Video nguồn trong manifest không còn → báo rõ file nào mất, không tự bịa cảnh.
- Test (mock LLM/TTS): độ giống hình nằm trong ±10% của mục tiêu; ngưỡng dưới của biến tấu hoạt động; báo đúng khi mất file nguồn.

### 8. Hoàn tất
1. Đổi version thành **1.1.0** ở `clipforge/__init__.py` và `installer.iss`. Thêm mục tính năng mới vào README (ngắn).
2. Cập nhật PDF hướng dẫn: thêm ảnh/mục cho tính năng mới vào `tools/guide_shots.py` và `tools/make_guide.py`, chạy lại cả hai, kiểm tra không có glyph lỗi.
3. Full `pytest`: phải pass hết.
4. Build Setup.
5. **Giữ thông tin API của user:**
   - Trước khi cài: chép `%LOCALAPPDATA%\ClipForge916\settings.json` thành `settings.backup.json`.
   - Không xóa, không ghi đè `settings.json` và `cache.db`.
   - Sau khi cài: so `elevenlabs_key`, `elevenlabs_voice_id`, `elevenlabs_model`, `llm_provider`, `llm_key`, `llm_model`, `llm_fallback_model` với bản cũ bằng hash. **Không in key ra.**
6. Đóng app nếu đang chạy, rồi cài đè im lặng: `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART`.
7. Chạy `ClipForge916.exe --selftest <thư mục tạm>` → phải ra `ok: true`.
8. Báo cáo cuối ≤ 15 dòng: đã làm gì, bao nhiêu test pass, phần nào chưa kiểm chứng bằng dữ liệu thật.
