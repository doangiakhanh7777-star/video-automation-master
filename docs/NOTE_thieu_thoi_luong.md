# NOTE yêu cầu mới (CHƯA CODE)

> User đã chốt các câu hỏi bên dưới. Bản giao việc cuối cùng nằm ở `docs/PROMPT_ClipForge_v1.1.md`. Chỗ nào note này khác prompt thì làm theo prompt.

Mục lục:
- A–D: Thiếu thời lượng hình → vẫn phải ra clip
- E: Xáo trộn thứ tự đoạn cắt
- F: Lỗi Gemini 503
- G: Tốc độ đọc + thư viện biểu cảm giọng Adam + từ cảm thán/thô tục
- H: Phân tích video đã làm → tạo thêm clip tương tự
- I: Danh mục sản phẩm
- J: Nhận diện video do app làm ra + logo

---

# Thiếu thời lượng hình → vẫn phải ra clip

Ghi ngày 2026-11-30.

## Trường hợp gặp

- Chế độ Giọng AI, 2 clip biến tấu. Hai giọng đọc dài 25.7s và 30.4s.
- 8 cảnh hợp lệ chỉ có tổng 28.1s hình.
- `plan_videos` (`clipforge/shuffle.py:50`) ném `NotEnoughScenes` nên cả job dừng ở 25%. Clip 1 cũng không ra dù đủ hình.

## Nguyên nhân gốc

1. **Sai thứ tự:** `run_job` (`clipforge/pipeline.py:90-96`) tạo giọng TTS xong mới biết có bao nhiêu hình. LLM viết biến tấu không biết giới hạn độ dài, nên bản biến tấu dài hơn bản gốc (30.4s so với 25.7s).
2. **Luật quá cứng:** thiếu hình là ném lỗi luôn, không có đường lùi nào.

## Yêu cầu mới (user)

- Thiếu thời lượng **vẫn phải xuất được clip**, không báo lỗi rồi dừng.
- **Kịch bản giọng đọc phải tự co lại cho vừa với lượng hình đang có.**

## Hướng xử lý đề xuất

### A. Biết quỹ hình trước khi viết kịch bản

Chỉ áp dụng cho chế độ TTS.

- Đưa bước phân tích cảnh lên trước bước chuẩn bị âm thanh (thứ tự hiện tại đã đúng).
- Tính `quy_hinh = tổng thời lượng cảnh / speed_max`. Lấy speed_max để chắc chắn đủ hình với mọi mức tốc độ ngẫu nhiên.
- Đổi giây ra số từ để làm giới hạn: đọc clip 1 trước, đo tốc độ thật `từ/giây = số từ / thời lượng mp3`. Nếu chưa có thì tạm lấy ~2.8 từ/s cho tiếng Việt.
- Đưa giới hạn "tối đa N từ" vào prompt của `make_variants` và `emphasize` (`clipforge/llm.py`).

### B. Đọc xong vẫn dài hơn quỹ hình

Thử theo thứ tự sau:

1. Nhờ LLM **rút gọn** kịch bản theo số từ mục tiêu rồi đọc lại. Tối đa 2 vòng, phải giữ độ giống nội dung theo ngưỡng đã có.
2. Nếu còn dư ít (≤ 10%): tăng tốc giọng.
   - ElevenLabs có `voice_settings.speed` (0.7–1.2). Cần kiểm tra model eleven_v3 có hỗ trợ không.
   - Hoặc dùng ffmpeg `atempo` ≤ 1.1, nghe vẫn tự nhiên.
3. Mỗi lần chỉnh đều ghi `WARN` vào Nhật ký: độ dài trước/sau và cách đã dùng. Không xử lý âm thầm.

### C. Đường lùi về hình

Dùng khi không sửa được âm thanh: chế độ file có sẵn, tách từ video, hoặc B vẫn chưa đủ.

1. **Giãn hình:** hạ tốc độ cảnh xuống tới 0.90x. Hiện speed chỉ chạy 1.01–1.05.
2. **Lặp cảnh có kiểm soát:**
   - Cho dùng lại cảnh, nhưng không đặt hai lần liền nhau.
   - Lần lặp đổi biến đổi: lật ngược hướng, zoom hoặc màu khác.
   - Nếu cảnh dài hơn phần đã dùng thì lấy đoạn khác của cảnh đó.
3. Nếu đã thử hết mà vẫn thiếu (ví dụ 5s hình cho 60s giọng): ghi WARN rõ ràng và vẫn xuất. Cần chốt cách xuất ở câu hỏi 3.
4. `plan_videos` không ném lỗi nữa mà trả kèm danh sách cảnh báo. Chỉ ném lỗi khi **không có cảnh nào** hợp lệ.

### D. Không để một clip kéo cả job dừng

- Mỗi clip được lập kế hoạch và xử lý độc lập. Clip nào đủ hình thì xuất bình thường.
- Cuối job hiện tóm tắt: clip nào đã phải co kịch bản, giãn hình hay lặp cảnh.

## E. Chống trùng lặp: thêm xáo trộn thứ tự đoạn cắt (user bổ sung)

Trang "4. Chống trùng lặp" hiện chỉ có biến đổi cấu hình video: lật, tốc độ, màu/sáng/tương phản/bão hòa, zoom. User muốn trang này còn chỉnh được **thứ tự các đoạn cắt**, không chỉ cấu hình video.

**Hiện trạng code:**
- `plan_videos` có xếp cảnh theo `(số lần đã dùng, random)` và chặn hai clip trùng y hệt chuỗi cảnh (`signatures`).
- Nhưng việc này chạy ngầm. Không có tùy chọn nào trên giao diện, và cũng không đo hai clip giống nhau tới đâu về thứ tự. Hai clip có thể chỉ khác nhau 1 cảnh mà vẫn lọt qua.

**Đề xuất:**
- Thêm thẻ "Xáo trộn thứ tự đoạn cắt" vào trang 4, gồm:
  - Checkbox **Xáo trộn thứ tự cảnh**, mặc định bật. Nếu tắt thì giữ thứ tự gốc theo dòng thời gian của video nguồn.
  - Thanh **Độ khác nhau tối thiểu giữa các clip (%)**, đo trên chuỗi cảnh. Cách đo: tỉ lệ cặp cảnh liền kề không trùng nhau, cộng với tỉ lệ cảnh khác nhau. Tạo ra mà dưới ngưỡng thì xáo lại, tối đa ~30 lần như hiện nay. Vẫn không đạt thì ghi WARN rõ ràng, không âm thầm bỏ qua.
  - Tùy chọn **Không để 2 cảnh cùng video nguồn đứng liền nhau** (nếu đủ cảnh).
- Ghi độ khác nhau về thứ tự của từng clip vào Nhật ký, giống cách đang ghi độ giống kịch bản.
- Thứ tự cảnh và đường lùi "lặp cảnh" ở mục C phải dùng chung luật: cảnh lặp lại không được đứng liền nhau.

**File liên quan thêm:**
- `clipforge/shuffle.py`: hàm đo độ khác nhau về thứ tự, tham số `shuffle` / `min_diff` / `no_same_source_adjacent`.
- `clipforge/pipeline.py`: thêm trường tương ứng trong `Job`.
- `clipforge/ui.py`: thẻ mới ở trang 4.
- `clipforge/settings.py`: lưu lựa chọn.
- Tests cho các trường hợp: tắt xáo trộn thì giữ đúng thứ tự gốc, đặt ngưỡng thì clip nào cũng đạt ngưỡng, không có hai cảnh cùng nguồn liền nhau.

## F. Lỗi Gemini 503 "This model is currently experiencing high demand" — ✅ ĐÃ SỬA 30/11/2026 (đủ 4 hướng dưới, 89 test pass, đã cài đè)

**Bối cảnh:** chế độ TTS, kịch bản có sẵn tag `[amazed] [speaking fast] [chuckles]…`, có tick "Để AI tự nhấn nhá". Model đang dùng: `gemini-3.6-flash`.

**Đường lỗi:** `ui.py:142` → `pipeline.py:90 run_job` → `pipeline.py:178 prepare_audio` → `llm.py:99 emphasize` → `llm.py:83 chat`.

**Nguyên nhân gốc:**
1. **Máy chủ Google quá tải tạm thời ở model này** (HTTP 503 do Google trả về). Key và code gọi API đều đúng; cùng key này hôm trước gọi được.
2. **App thử lại quá ít:** `net.request` mặc định `retries=2`, `backoff=1.5`. Tức là gọi 3 lần, tổng chờ chỉ ~4.5 giây (1.5s + 3s). Đợt quá tải của Google thường kéo dài vài chục giây.
3. **Bước nhấn nhá là bước phụ mà làm chết cả job.** Lần này kịch bản đã có tag cảm xúc do user tự viết, nên gọi Gemini để nhấn nhá thêm là không cần thiết.
4. Phụ: tag `[smile.]` trong file giọng Adam có dấu chấm, không khớp `TAG_RE` (`tts.py:11`). Tag này sẽ bị ElevenLabs đọc thành chữ, và `plain_text` cũng không lọc được nó.

**Hướng sửa (chờ user đồng ý):**
- Thử lại lâu hơn khi gặp 429/503: 5 lần, chờ tăng dần 2 → 4 → 8 → 16 → 30s (~1 phút). Có header `Retry-After` thì theo header. Mỗi lần thử ghi Nhật ký "Gemini quá tải, thử lại lần X sau Ys".
- Thêm ô **Model dự phòng** trong API & Cài đặt (ví dụ `gemini-3.5-flash`). Model chính vẫn 503 thì chuyển sang model dự phòng và ghi WARN. Không tự đổi khi user chưa điền ô này.
- Kịch bản đã có tag cảm xúc thì bỏ qua bước nhấn nhá, hoặc chỉ thêm `[pause]`, và ghi Nhật ký.
- Cho phép dấu chấm hoặc khoảng trắng cuối tag, chuẩn hóa `[smile.]` thành `[smile]`.

## G. Giọng đọc: tốc độ, thư viện biểu cảm, từ cảm thán / thô tục

Nguồn: user gửi file `D:\GIỌNG ADAM.docx`.

### G1. Chỉnh tốc độ đọc

- Thêm thanh **Tốc độ đọc** (0.7x–1.2x) trong trang Âm thanh hoặc API & Cài đặt.
- ElevenLabs có `voice_settings.speed`. Cần kiểm tra eleven_v3 có nhận tham số này không. Nếu không nhận: dùng ffmpeg `atempo` sau khi đọc xong, và báo rõ trên UI là đang dùng cách này.
- Tốc độ đọc ảnh hưởng thời lượng giọng, nên phải tính trước quỹ hình (mục A).

### G2. Thư viện biểu cảm giọng Adam (lấy từ docx)

Lưu thành file dữ liệu `clipforge/voice_tags.json`, user sửa được. Các nhóm:

| Nhóm | Tag → câu mẫu |
|---|---|
| Mở đầu | `[shouting]` GOOOO · `[cheering]` ZÔooo, Yeahhhh · `[amazed]` WAOOOO · `[realization]` Ồoooo · `[exclaims]` thôi chết rồiiii · `[surprised]` u là trờiiiii · `[excited gasp]` ôi khônggg · `[screams]` áaaaaa · `[yelling]` Êeeeee |
| Cười | `[chuckles]` hé hé · `[smile]` hí hí · `[laughing]` hahaaa · `[giggles]` hahaaa · `[loudly]` hahaaa · `[awkward laugh]` hơ hơ, hê hê |
| Biểu cảm | `[crying]` hiccccc · `[sobbing]` huhuhuuu · `[sighs]` haizzz · `[sneezes]` hắt xì · `[coughs]` · `[clears throat]` e hèm · `[hmm]` hừmmm · `[smack lips]` chậc · `[whispering]` suỵtttt |
| Cảm xúc / cách nói | `[excited]` · `[amazed]` · `[speaking fast]` · `[speaking slowly]` · `[sighs]` (buồn) · `[sniffles]` · `[groan]` · `[exhausted]` · `[whispering]` · `[yelling]` · `[stuttering]` c-cái gì cơ · `[clears throat]` · `[questioning]` · `[scoff]` · `[baby voice]` |

**Cách dùng:**
- User chỉ dán chữ thô. LLM đọc nội dung, chọn tag **chỉ từ thư viện này**, và chèn câu cảm thán mẫu ở chỗ hợp lý: mở đầu bằng nhóm Mở đầu, chỗ khoe sản phẩm dùng `[excited]`, chỗ hài dùng nhóm Cười…
- Viết lại `EMPHASIS_SYSTEM` (`llm.py:90`): đưa danh sách tag vào prompt và giới hạn chỉ dùng tag đó.
- Đổi cách kiểm tra. Hiện tại yêu cầu "độ giống ≥ 85%", không cho thêm từ. Chuyển sang: **mọi từ của kịch bản gốc phải còn nguyên và đúng thứ tự** (kiểm tra subsequence). Phần chèn thêm chỉ được là câu cảm thán hoặc từ đệm, có giới hạn số từ để không phá quỹ thời lượng (mục A).
- Trên UI: nút **Xem trước kịch bản đã nhấn nhá** để user duyệt hoặc sửa trước khi đọc (tốn credit ElevenLabs). Có ô tick "Bỏ qua bước duyệt" cho lúc chạy hàng loạt.

### G3. Tự thêm từ cảm thán / thô tục kiểu TikTok

- Ví dụ user đưa: "đèo mẹ", "đéo má", "đẹo móe", "trời quơi"…
- Thêm danh sách **Từ đệm / cảm thán** user tự quản lý (thêm/xóa trong app), cùng ô tick **Cho phép chèn từ đệm** và thanh mức độ (ít / vừa / nhiều).
- LLM chỉ được chèn từ trong danh sách này, ở chỗ hợp ngữ cảnh, không chèn liên tiếp. Đếm và ghi Nhật ký số từ đã chèn.
- **Rủi ro cần nói với user:**
  - Gemini/OpenAI có thể từ chối hoặc lọc nội dung thô tục.
  - Nếu LLM không chèn: dự phòng chèn theo luật cố định (sau câu mở đầu, trước câu chốt), không gọi LLM.
  - TikTok có thể hạn chế phân phối video có từ ngữ thô tục. Đây là quyết định của user, app chỉ cung cấp tùy chọn.

## H. Phân tích video đã làm → tạo thêm clip tương tự

**Luồng:**
1. User kéo vào một video đã xuất.
2. App đọc thông tin của video: danh sách cảnh dùng (nguồn + thời điểm), kịch bản, giọng, tốc độ, biến đổi. Nguồn thông tin xem mục J.
3. App hiện hai thanh chọn: **Độ giống clip (%)** và **Độ giống kịch bản (%)**, cùng ô **Số clip cần làm thêm**.
4. App tự tạo N clip mới:
   - Cảnh: chọn lại từ cùng kho cảnh, tỉ lệ cảnh trùng và thứ tự theo % đã chọn (dùng chung thước đo ở mục E).
   - Kịch bản: biến tấu bằng LLM sao cho độ giống nằm quanh % đã chọn. Hiện `make_variants` chỉ có ngưỡng trên, cần thêm ngưỡng dưới.

**Video không do app làm** (không có thông tin nhúng):
- Dùng Whisper lấy kịch bản và PySceneDetect lấy cấu trúc cảnh.
- Nếu video nguồn gốc không còn trong danh mục: báo rõ "chỉ tái tạo được kịch bản, cần thêm video nguồn". Không tự bịa cảnh.

## I. Danh mục sản phẩm

- Thêm khái niệm **Danh mục**, ví dụ "Bình giữ nhiệt Fanhouse". Mỗi danh mục có riêng:
  - Danh sách video nguồn và cache cảnh.
  - Kịch bản đã dùng.
  - Thư mục xuất mặc định: `output_dir/<tên danh mục>/`.
  - Lịch sử clip đã làm (để mục H và J tra cứu).
- Mở app: chọn hoặc tạo danh mục trước, ở sidebar hoặc combobox trên cùng. Video thêm vào **chỉ thuộc danh mục đang mở**.
- Chống nhầm lẫn:
  - Thêm một video đã có trong danh mục khác → hỏi lại.
  - Tiêu đề cửa sổ và nút Bắt đầu luôn hiện tên danh mục đang làm.
- Lưu trữ: SQLite, thêm bảng `categories`, `category_videos`, `outputs` (cột `category_id`). Cache cảnh hiện tại vẫn dùng chung theo file.

## J. Nhận diện video do app làm ra + logo

**Ba lớp, từ chắc nhất đến dự phòng:**
1. **Metadata nhúng trong MP4:**
   - Ghi tag `comment` hoặc `description` dạng `ClipForge916:<job_id>:<clip_no>`, kèm manifest JSON gọn: danh mục, danh sách cảnh, kịch bản, tham số.
   - Đọc lại bằng ffprobe. Ưu điểm: chính xác 100%. Nhược điểm: mất khi tải lại từ TikTok hoặc qua app chỉnh sửa khác.
2. **Sổ ghi trong SQLite:** mỗi clip xuất ra lưu hash file + vân tay hình. Vân tay hình = perceptual hash vài khung hình, không mất khi bị nén lại.
   - Video bị TikTok nén lại vẫn nhận ra được bằng cách so vân tay hình.
3. **Logo hiển thị:** logo nhỏ góc **dưới bên phải**, giúp người xem và user nhận diện bằng mắt.

**Logo:**
- Thêm ô **Logo (PNG nền trong suốt)** trong Cài đặt, cùng kích thước (% chiều rộng video, mặc định ~12%), độ mờ và lề.
- User **sẽ gửi logo sau**. Trong lúc chưa có, cần chốt: chưa có logo thì bỏ qua (ghi Nhật ký) hay dùng chữ "ClipForge" tạm.
- Kỹ thuật: thêm `overlay` vào `final_cmd` (`ffmpeg_cmd.py`). Logo được overlay sau khi đã scale theo độ phân giải. Phụ đề đặt ở vị trí "dưới" phải nâng lên để không đè logo.
- Test: ffprobe vẫn ra 9:16; đọc lại metadata đúng job_id; so pixel vùng góc phải dưới thấy có logo.

## Câu hỏi cần user chốt trước khi code

1. **Clip 1 (giữ kịch bản gốc):** nếu bản gốc dài hơn quỹ hình thì có cho LLM rút gọn không? Hay giữ nguyên chữ và chỉ dùng đường lùi C về hình?
2. **Ưu tiên khi thiếu:** co kịch bản trước (A/B) rồi mới lặp cảnh (C), hay ngược lại?
3. **Thiếu quá nhiều** (hình < 50% giọng): vẫn lặp cảnh để xuất, hay cắt giọng cho bằng hình?
4. Có thêm checkbox trên giao diện kiểu "Tự co kịch bản cho vừa hình" (mặc định bật) không?
5. Ngưỡng mặc định cho "độ khác nhau thứ tự cảnh" giữa các clip là bao nhiêu (đề xuất 60%)?
6. Lỗi 503: đồng ý cả 4 hướng ở mục F không? Model dự phòng mặc định để `gemini-3.5-flash` được không?
7. Kịch bản đã nhấn nhá: luôn hiện màn hình duyệt trước khi đọc, hay chỉ khi bật?
8. Từ thô tục: mức mặc định là tắt, ít hay vừa?
9. Chưa có logo thì: bỏ qua, hay dùng chữ tạm?
10. Danh mục: video nguồn có được dùng chung giữa 2 danh mục không, hay bắt buộc tách hẳn?

## Thứ tự làm đề xuất

1. F (sửa lỗi 503): nhỏ, gỡ bí ngay.
2. J (metadata + logo).
3. I (danh mục).
4. A–E (thiếu thời lượng + xáo thứ tự).
5. G (giọng).
6. H (phân tích video). H cần J và I có trước.

## File sẽ đụng tới

- `clipforge/shuffle.py`: bỏ raise, thêm giãn tốc độ và lặp cảnh, trả về cảnh báo.
- `clipforge/pipeline.py`: tính quỹ hình, vòng rút gọn và đọc lại, xử lý từng clip độc lập.
- `clipforge/llm.py`: thêm tham số `max_words` cho `make_variants` / `emphasize`, thêm hàm `shorten()`.
- `clipforge/tts.py`: tham số speed (nếu dùng).
- `clipforge/ui.py`: checkbox (nếu có), tóm tắt cảnh báo khi xong.
- Tests:
  - Sửa `test_shuffle` / `test_e2e` ở chỗ đang kỳ vọng `NotEnoughScenes`.
  - Thêm test cho các trường hợp: thiếu hình thì lặp cảnh, kịch bản dài thì rút gọn (mock LLM), job 2 clip mà 1 clip thiếu.
