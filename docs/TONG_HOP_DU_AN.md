# ClipForge 9:16: tổng hợp dự án (cho người hỗ trợ ý tưởng)

> Cập nhật 01/12/2026. Bản đang dùng: **v1.2.1**. Code: Python 3.12 + PySide6 + FFmpeg 7.1.1 + faster-whisper + ElevenLabs + LLM (OpenAI / Gemini).

## 1. App làm gì

App desktop Windows cho người làm video ngắn **TikTok / Reels / Shorts dọc 9:16**: bán hàng (affiliate, shop, dịch vụ) và nuôi kênh.

**Đầu vào:** vài video quay sẵn của sản phẩm (ví dụ quay xe, quay bình giữ nhiệt…).

**Đầu ra:** N video 9:16 khác nhau, mỗi video gồm:
- cảnh cắt từ video nguồn, xáo thứ tự;
- giọng đọc AI tiếng Việt lầy, bắt trend (giọng "Adam" của ElevenLabs);
- phụ đề kiểu TikTok, chữ hook đầu video, nhạc nền;
- biến đổi hình nhẹ để các video không bị nền tảng coi là trùng nhau.

## 2. Luồng chính hiện tại (Giọng AI theo cảnh, v1.2)

```
Video nguồn ─► cắt cảnh (PySceneDetect + lọc đen/mờ/tĩnh)
           ─► dựng thứ tự cảnh cho từng video (xáo, khác nhau ≥ 60%, thiếu hình thì lặp cảnh không liền nhau)
           ─► AI xem 1 khung hình mỗi cảnh (vision, mô tả cache trong SQLite)
           ─► AI viết mỗi cảnh 1 câu ngắn theo phong cách đã chọn (hook đầu, lời kêu gọi nguyên văn cuối)
           ─► kiểm credit ElevenLabs ─► đọc từng câu (tốc độ 0.7–2.0)
           ─► cảnh dài đúng bằng câu (câu quá dài thì AI rút gọn, dư ít thì ghép cảnh phụ)
           ─► FFmpeg render: 1080p/2K/4K, NVENC hoặc x264, phụ đề ASS, hook, nhạc nền tự vặn nhỏ khi có giọng
           ─► gắn metadata nhận diện + lưu sổ SQLite (biết video nào do app làm)
```

Ngoài giọng AI, app còn dùng được **âm thanh có sẵn** (file nhạc hoặc tiếng tách từ video). Khi đó phụ đề lấy bằng Whisper offline.

## 3. Tính năng theo phiên bản

### v1.0
- Nhập nhiều video, tự cắt cảnh có nghĩa, xáo trộn, ghép âm thanh, xuất N video 9:16.
- Chống trùng lặp: lật, zoom, chỉnh màu, tốc độ, bão hòa.
- Phụ đề Whisper offline, GPU NVENC (tự chuyển x264 nếu máy không có NVIDIA).

### v1.1
- **Thời lượng clip:** chọn 5–180 giây, AI viết lại kịch bản cho vừa. Thiếu hình vẫn xuất đủ (lặp cảnh), không báo lỗi rồi dừng.
- **Thứ tự đoạn cắt:** độ khác nhau tối thiểu giữa các clip, không để 2 cảnh cùng nguồn đứng liền nhau.
- **Giọng đọc:** tag biểu cảm lấy từ thư viện giọng Adam (`clipforge/voice_tags.json`), từ đệm lầy (đèo mẹ, trời quơi…) ở các mức Tắt / Ít / Vừa / Nhiều.
- **Danh mục sản phẩm:** mỗi danh mục có danh sách video riêng, 1 video có thể nằm ở nhiều danh mục.
- **Nhận diện video do app làm:** metadata MP4, sau đó sha1, sau đó vân tay hình (dHash).
- **Làm clip tương tự:** đưa video cũ vào, chọn % giống hình / kịch bản.
- LLM chịu lỗi tốt hơn: thử lại khi 429/503, có model dự phòng; chỉ liệt kê model chat của OpenAI.

### v1.2
- **Giọng AI theo cảnh** (luồng ở mục 2): sửa lỗi "video đang quay đầu xe mà giọng lại đọc về đuôi xe".
- **20 phong cách kịch bản** (`clipforge/script_styles.json`):
  - Bán hàng: Chồng – vợ lầy ("các con vợ của chồng"), Bạn thân tao – mày, Mấy bà ơi, Bác – em chốt đơn, Review thật thà, Deal sốc…
  - Nuôi kênh: POV, Hóng biến, Bạn có biết, Top 3, Truyền động lực, Tâm sự đêm khuya, Gen Z, Miền Tây, ASMR…
  - Người dùng tự thêm được phong cách riêng. Tick nhiều phong cách thì các clip lần lượt dùng từng kiểu.
- **Thẻ sản phẩm** lưu theo danh mục: chủ đề, thông tin chính, lời kêu gọi. AI chỉ dùng thông tin trong thẻ, không bịa.
- Bỏ bước duyệt kịch bản (vẫn bật lại được). Thêm **hàng đợi** nhiều danh mục.

### v1.2.1 (bản mới nhất)
- **Kiểm credit ElevenLabs 2 lần:** ước lượng trước khi AI xem hình, tính chính xác trước khi đọc. Không đủ thì dừng ngay, chưa tốn tiền.
- Hết credit báo đúng "hết credit/quota", không còn báo nhầm "API key sai".
- **Lời kêu gọi luôn được đọc nguyên văn ở câu cuối.** AI chép không đủ thì app thay cả câu cuối (giữ tag cảm xúc), không nối thêm nên không bị nói 2 lần. Câu này cũng không bị rút gọn.

## 4. Cấu trúc code

| File | Vai trò |
|---|---|
| `clipforge/ui.py` | Giao diện PySide6 (6 trang + sidebar danh mục, hàng đợi) |
| `clipforge/pipeline.py` | Điều phối job: `scene_mode` (theo cảnh), `prepare_audio` (kịch bản liền / âm thanh có sẵn), render |
| `clipforge/scenescript.py` | AI xem hình, viết lời theo cảnh, phong cách, lời kêu gọi, rút gọn câu |
| `clipforge/llm.py`, `net.py` | Gọi OpenAI / Gemini, thử lại, model dự phòng, nhấn nhá, từ đệm |
| `clipforge/tts.py` | ElevenLabs: đọc, tag biểu cảm, tính / kiểm credit |
| `clipforge/shuffle.py` | Xáo và lặp cảnh, độ khác nhau thứ tự |
| `clipforge/scenes.py` | Cắt cảnh, lọc cảnh xấu |
| `clipforge/ffmpeg_cmd.py` | Lệnh FFmpeg: render 9:16, nhạc nền ducking, atempo, metadata |
| `clipforge/subtitles.py` | Whisper, phụ đề SRT/ASS, kiểu TikTok, hook |
| `clipforge/db.py`, `ident.py` | SQLite (cache, danh mục, sổ video đã xuất), nhận diện video |
| `tests/` | 173 test pytest (có test e2e render thật bằng FFmpeg) |
| `tools/` | Chụp ảnh giao diện, dựng hướng dẫn PDF |
| `build.ps1`, `installer.iss`, `clipforge.spec` | PyInstaller + Inno Setup → `Setup_ClipForge_9x16.exe` |

Chạy dev và build: xem `README.md`. Thư mục `vendor/` (FFmpeg 7.1.1, model whisper-small) không đưa lên git vì quá nặng, phải tải riêng.

## 5. Quyết định kỹ thuật quan trọng (đừng đổi khi chưa hiểu lý do)

- **FFmpeg 7.1.1, không lên bản mới:** FFmpeg 9.x cần driver NVIDIA ≥ 610. Máy người dùng có driver cũ hơn nên NVENC sẽ chết.
- **eleven_v3 bỏ qua tham số speed** (đã thử thật): tốc độ đọc phải chỉnh bằng FFmpeg atempo (giữ cao độ giọng). Model flash/turbo v2.5 nhận speed 0.7–1.2, phần vượt ngoài khoảng đó dùng atempo.
- **Credit ElevenLabs** tính theo ký tự chữ, **tag `[..]` không tính**. Ví dụ thật: câu 49 ký tự kèm tag thì tốn đúng 49 credit. Model flash/turbo tốn 0,5 credit mỗi ký tự.
- **Nguyên tắc code:** không nuốt lỗi, không tự bỏ qua test fail, không âm thầm cắt tính năng. Lỗi phải báo rõ nguyên nhân gốc.
- **Key chỉ lưu trên máy người dùng** (`%LOCALAPPDATA%\ClipForge916\settings.json`), không bao giờ đưa lên git.

## 6. Giới hạn và vấn đề đang biết

- **Chi phí:**
  - ElevenLabs gói free có 10.000 credit/tháng, khoảng 50–60 video 20–30 giây. Gói free **không được dùng thương mại**.
  - Gói Starter $5 có 30.000 credit và được dùng thương mại.
  - Không có app hợp lệ nào cho dùng giọng Adam mà cấp credit theo ngày.
- **Model LLM rẻ** (gpt-4o-mini) hay quên lời kêu gọi, đôi khi trả sai số câu. App đã có lớp tự sửa và thử lại.
- **Chưa kiểm đủ trên video quay thật nhiều loại:** AI xem 1 khung hình mỗi cảnh, nên cảnh có chuyển động phức tạp có thể bị mô tả sai.
- **Giao diện trang 3:** 2 ô xám khi dùng Giọng AI làm người dùng tưởng app lỗi. Xem `docs/NOTE_v1.2.2.md`.

## 7. Việc đang chờ và ý tưởng cần hỗ trợ

**Đã lên kế hoạch:**
- v1.2.2: dọn giao diện trang 3, bỏ ô "Biến tấu kịch bản" (chi tiết trong `docs/NOTE_v1.2.2.md`).
- Logo góc phải dưới video: chờ chủ dự án báo mới làm.

**Ý tưởng mở (cần góp ý):**
1. **Giọng miễn phí dự phòng** (Microsoft Edge TTS, giọng NamMinh) khi hết credit ElevenLabs. Đổi lại giọng kém lầy hơn, không có tag cảm xúc.
2. **AI xem nhiều khung hình mỗi cảnh** (đầu, giữa, cuối) hoặc xem clip ngắn để hiểu chuyển động. Đổi lại tốn tiền vision hơn.
3. **Kho hook / trend cập nhật:** câu mở đầu đang hot, âm thanh trend, có thể chọn theo ngành.
4. **Đăng tự động / lên lịch** lên TikTok / Reels, kèm caption và hashtag do AI viết.
5. **Chấm điểm video trước khi xuất:** hook đủ mạnh chưa, nhịp cắt ổn chưa, lời có khớp hình không.
6. **Mẫu video theo ngành** (ô tô, mỹ phẩm, đồ gia dụng, ăn uống) với phong cách và nhịp cắt riêng.
7. **Ước tính chi phí** (credit ElevenLabs + tiền LLM) hiện ngay trên giao diện trước khi bấm Bắt đầu.

## 8. Tài liệu khác trong repo

- `docs/HuongDan_ClipForge_9x16.pdf`: hướng dẫn sử dụng 27 trang có hình.
- `docs/PROMPT_ClipForge_v1.1.md`: đặc tả yêu cầu v1.1.
- `docs/NOTE_thieu_thoi_luong.md`: note về xử lý thiếu thời lượng.
- `docs/NOTE_v1.2.2.md`: việc của bản tiếp theo.
