import json
import random

import httpx
import pytest

from clipforge.llm import (LLMConfig, LLMError, chat, check_kept, count_fillers, emphasize, fit_length, insert_fillers,
                           list_models, make_variants, sentences)
from clipforge.textsim import similarity
from clipforge.tts import ElevenLabsTTS, TTSError, chunk_text, list_voices, plain_text, to_provider_markup

MARKED = "[excited] Xin chào các bạn! [pause:0.5] Hôm nay [curious] mình kể chuyện này. [pause:1.2] Nghe nhé."


def client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


# ---------- parser nhấn nhá ----------
def test_plain_text_strips_markup():
    assert plain_text(MARKED) == "Xin chào các bạn! Hôm nay mình kể chuyện này. Nghe nhé."


def test_markup_v3_keeps_tags_and_uses_ellipsis():
    out = to_provider_markup(MARKED, "eleven_v3")
    assert "[excited]" in out and "[curious]" in out
    assert "<break" not in out and "pause:" not in out
    assert "… …" in out  # pause ≥ 1s


def test_markup_v25_uses_break_and_drops_tags():
    out = to_provider_markup(MARKED + " [pause:5]", "eleven_flash_v2_5")
    assert '<break time="0.5s" />' in out and '<break time="1.2s" />' in out
    assert '<break time="3.0s" />' in out  # kẹp tối đa 3s
    assert "[excited]" not in out and "[" not in out


def test_tag_with_dot_is_normalized():
    """File giọng Adam có tag "[smile.]" — trước đây không nhận ra, ElevenLabs sẽ đọc thành chữ."""
    out = to_provider_markup("[smile.] hí hí [ Excited ] nè", "eleven_v3")
    assert out == "[smile] hí hí [excited] nè"
    assert plain_text("[smile.] hí hí") == "hí hí"


def test_chunk_text():
    text = "Câu một dài vừa phải. " * 300
    chunks = chunk_text(text, 500)
    assert all(len(c) <= 500 for c in chunks)
    assert "".join(chunks).replace(" ", "") == text.replace(" ", "")
    with pytest.raises(TTSError):
        chunk_text("a" * 600, 500)


# ---------- ElevenLabs ----------
def test_elevenlabs_success(tmp_path):
    seen = {}

    def handler(req: httpx.Request):
        seen["url"], seen["key"], seen["body"] = str(req.url), req.headers["xi-api-key"], json.loads(req.content)
        return httpx.Response(200, content=b"ID3fake-mp3", headers={"content-type": "audio/mpeg"})

    tts = ElevenLabsTTS("k123", "voiceX", "eleven_flash_v2_5", client=client(handler))
    out = tts.synthesize("Xin chào", tmp_path / "a.mp3")
    assert out.read_bytes() == b"ID3fake-mp3"
    assert "/text-to-speech/voiceX" in seen["url"] and seen["key"] == "k123"
    assert seen["body"] == {"text": "Xin chào", "model_id": "eleven_flash_v2_5", "language_code": "vi"}


def test_elevenlabs_v3_no_language_code(tmp_path):
    bodies = []

    def handler(req):
        bodies.append(json.loads(req.content))
        return httpx.Response(200, content=b"x", headers={"content-type": "audio/mpeg"})

    ElevenLabsTTS("k", "v", "eleven_v3", client=client(handler)).synthesize("hi", tmp_path / "a.mp3")
    assert "language_code" not in bodies[0]


def test_elevenlabs_401(tmp_path):
    h = lambda req: httpx.Response(401, json={"detail": {"message": "Invalid API key"}})  # noqa: E731
    with pytest.raises(TTSError, match="401.*Invalid API key"):
        ElevenLabsTTS("bad", "v", client=client(h)).synthesize("x", tmp_path / "a.mp3")


def test_elevenlabs_retries_429_then_ok(tmp_path):
    calls = []

    def handler(req):
        calls.append(1)
        if len(calls) < 3:
            return httpx.Response(429, json={"detail": {"message": "busy"}})
        return httpx.Response(200, content=b"ok", headers={"content-type": "audio/mpeg"})

    ElevenLabsTTS("k", "v", client=client(handler)).synthesize("x", tmp_path / "a.mp3")
    assert len(calls) == 3


def test_elevenlabs_429_exhausted(tmp_path):
    h = lambda req: httpx.Response(429, json={"detail": {"message": "quota"}})  # noqa: E731
    with pytest.raises(TTSError, match="quota"):
        ElevenLabsTTS("k", "v", client=client(h)).synthesize("x", tmp_path / "a.mp3")


def test_elevenlabs_timeout(tmp_path):
    def handler(req):
        raise httpx.ReadTimeout("slow", request=req)

    with pytest.raises(TTSError, match="hết thời gian"):
        ElevenLabsTTS("k", "v", client=client(handler)).synthesize("x", tmp_path / "a.mp3")


def test_list_voices():
    def handler(req):
        assert req.method == "GET" and req.headers["xi-api-key"] == "k" and str(req.url).endswith("/v1/voices")
        return httpx.Response(200, json={"voices": [{"name": "Linh", "voice_id": "v1"}, {"name": "Minh", "voice_id": "v2"}]})

    assert list_voices("k", client=client(handler)) == [("Linh", "v1"), ("Minh", "v2")]


def test_list_voices_errors():
    with pytest.raises(TTSError, match="API key"):
        list_voices("")
    h = lambda req: httpx.Response(401, json={"detail": {"message": "invalid_api_key"}})  # noqa: E731
    with pytest.raises(TTSError, match="401.*invalid_api_key"):
        list_voices("bad", client=client(h))


def test_elevenlabs_missing_config():
    with pytest.raises(TTSError, match="API key"):
        ElevenLabsTTS("", "v")
    with pytest.raises(TTSError, match="Voice ID"):
        ElevenLabsTTS("k", "")


# ---------- LLM ----------
GEM = LLMConfig("gemini", "gk", "gemini-2.5-flash")
OAI = LLMConfig("openai", "ok", "gpt-4o-mini", "https://example.test/v1")


def gemini_reply(text):
    return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}}]})


def openai_reply(text):
    return httpx.Response(200, json={"choices": [{"message": {"content": text}}]})


def test_chat_gemini():
    def handler(req):
        assert req.headers["x-goog-api-key"] == "gk" and "gemini-2.5-flash:generateContent" in str(req.url)
        body = json.loads(req.content)
        assert body["systemInstruction"]["parts"][0]["text"] == "sys"
        return gemini_reply("```\nKết quả\n```")

    assert chat(GEM, "sys", "u", client=client(handler)) == "Kết quả"


def test_chat_openai():
    def handler(req):
        assert str(req.url) == "https://example.test/v1/chat/completions"
        assert req.headers["authorization"] == "Bearer ok"
        return openai_reply("Xin chào")

    assert chat(OAI, "s", "u", client=client(handler)) == "Xin chào"


def test_chat_errors():
    with pytest.raises(LLMError, match="API key"):
        chat(LLMConfig("gemini", "", "m"), "s", "u")
    h = lambda req: httpx.Response(400, json={"error": {"message": "model not found"}})  # noqa: E731
    with pytest.raises(LLMError, match="model not found"):
        chat(GEM, "s", "u", client=client(h))
    h2 = lambda req: httpx.Response(200, json={"candidates": []})  # noqa: E731
    with pytest.raises(LLMError, match="không có nội dung"):
        chat(GEM, "s", "u", client=client(h2))


def test_list_models_gemini_filters_non_text():
    def handler(req):
        assert req.method == "GET" and req.headers["x-goog-api-key"] == "gk"
        return httpx.Response(200, json={"models": [
            {"name": "models/gemini-3.6-flash", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/gemini-3.8-flash", "supportedGenerationMethods": ["generateContent", "countTokens"]},
            {"name": "models/gemini-3-pro-image-preview", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/text-embedding-004", "supportedGenerationMethods": ["embedContent"]},
            {"name": "models/gemini-2.5-flash-preview-tts", "supportedGenerationMethods": ["generateContent"]},
        ]})

    assert list_models(GEM, client=client(handler)) == ["gemini-3.8-flash", "gemini-3.6-flash"]


def test_list_models_openai_and_errors():
    h = lambda req: httpx.Response(200, json={"data": [{"id": "gpt-4o-mini"}, {"id": "tts-1"}]})  # noqa: E731
    assert list_models(OAI, client=client(h)) == ["gpt-4o-mini"]
    with pytest.raises(LLMError, match="API key"):
        list_models(LLMConfig("gemini", "", "m"))
    h401 = lambda req: httpx.Response(400, json={"error": {"message": "API key not valid"}})  # noqa: E731
    with pytest.raises(LLMError, match="API key not valid"):
        list_models(GEM, client=client(h401))


def test_chat_404_deprecated_model_message():
    msg = "This model models/gemini-2.5-flash is no longer available to new users."
    h = lambda req: httpx.Response(404, json={"error": {"message": msg}})  # noqa: E731
    with pytest.raises(LLMError, match="404.*no longer available"):
        chat(GEM, "s", "u", client=client(h))


SCRIPT = "Bạn có biết uống nước buổi sáng giúp cơ thể tỉnh táo hơn không? Hãy thử một ly nước ấm mỗi ngày."
V1 = "Mỗi sáng thức dậy, một cốc nước ấm chính là cách đánh thức cơ thể nhẹ nhàng nhất. Thử ngay từ mai nhé."
V2 = "Muốn tràn đầy năng lượng từ sớm? Bí quyết đơn giản là nạp nước ngay khi vừa ngủ dậy, đều đặn hằng ngày."


def test_similarity_basic():
    assert similarity(SCRIPT, SCRIPT) == 1.0
    assert similarity(SCRIPT, V1) < 0.6 and similarity(V1, V2) < 0.6


def test_make_variants_distinct():
    replies = iter([V1, V2])
    out = make_variants(GEM, SCRIPT, 2, client=client(lambda r: gemini_reply(next(replies))), log=lambda m: None)
    assert out == [V1, V2]


def test_make_variants_retries_duplicate_then_accepts():
    replies = iter([SCRIPT, V1 + " ", V1, V2])  # bản 1: trùng gốc → thử lại; bản 2: trùng V1 → thử lại
    out = make_variants(GEM, SCRIPT, 2, client=client(lambda r: gemini_reply(next(replies))), log=lambda m: None)
    assert out == [V1, V2]


def test_make_variants_keeps_best_with_warning_after_attempts():
    """Thử 5 lần vẫn quá giống → không dừng job: dùng bản khác nhiều nhất + cảnh báo."""
    near = SCRIPT.replace("mỗi ngày", "mỗi buổi sáng")
    replies = iter([SCRIPT, near, SCRIPT, SCRIPT, SCRIPT])
    calls, warns = [], []

    def h(r):
        calls.append(1)
        return gemini_reply(next(replies))

    out = make_variants(GEM, SCRIPT, 1, client=client(h), log=lambda m: None, llm_log=warns.append)
    assert out == [near] and len(calls) == 5
    assert "sau 5 lần vẫn chưa đạt" in warns[0] and "gần yêu cầu nhất" in warns[0]


def test_make_variants_same_opening_retried_then_warned():
    same_open = "Bạn có biết uống nước lúc nào? Thật ra cốc nước ấm mỗi bình minh cực tốt cho sức khỏe đó."
    warns = []
    out = make_variants(GEM, SCRIPT, 1, client=client(lambda r: gemini_reply(same_open)), log=lambda m: None,
                        llm_log=warns.append)
    assert out == [same_open] and "trùng câu mở đầu" in warns[0]


# ---------- thử lại khi quá tải + model dự phòng (lỗi Gemini 503) ----------
OVERLOAD = {"error": {"message": "This model is currently experiencing high demand."}}


@pytest.fixture
def sleeps(monkeypatch):
    waits = []
    monkeypatch.setattr("clipforge.net.time.sleep", waits.append)
    return waits


def test_503_retries_with_growing_delays_and_logs(sleeps):
    calls, logs = [], []

    def handler(req):
        calls.append(1)
        return httpx.Response(503, json=OVERLOAD) if len(calls) < 4 else gemini_reply("OK")

    assert chat(GEM, "s", "u", client=client(handler), log=logs.append) == "OK"
    assert sleeps == [2, 4, 8] and len(calls) == 4
    assert len(logs) == 3 and "503" in logs[0] and "thử lại lần 1/5" in logs[0]


def test_retry_after_header_is_respected(sleeps):
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(429, json=OVERLOAD, headers={"Retry-After": "7"}) if len(calls) == 1 else gemini_reply("OK")

    chat(GEM, "s", "u", client=client(handler))
    assert sleeps == [7]


def test_503_exhausted_without_fallback(sleeps):
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(503, json=OVERLOAD)

    with pytest.raises(LLMError, match="503.*đã thử 6 lần.*high demand"):
        chat(GEM, "s", "u", client=client(handler))
    assert len(calls) == 6 and sum(sleeps) == 60


def test_fallback_model_used_after_overload(sleeps):
    urls, logs = [], []

    def handler(req):
        urls.append(str(req.url))
        return httpx.Response(503, json=OVERLOAD) if "gemini-main" in str(req.url) else gemini_reply("dự phòng OK")

    cfg = LLMConfig("gemini", "gk", "gemini-main", fallback_model="gemini-backup")
    assert chat(cfg, "s", "u", client=client(handler), log=logs.append) == "dự phòng OK"
    assert sum("gemini-main" in u for u in urls) == 6 and "gemini-backup" in urls[-1]
    assert any("model dự phòng gemini-backup" in m for m in logs)


def test_fallback_not_used_for_non_overload_errors(sleeps):
    urls = []

    def handler(req):
        urls.append(str(req.url))
        return httpx.Response(400, json={"error": {"message": "bad request"}})

    cfg = LLMConfig("gemini", "gk", "gemini-main", fallback_model="gemini-backup")
    with pytest.raises(LLMError, match="400.*bad request"):
        chat(cfg, "s", "u", client=client(handler))
    assert len(urls) == 1 and not sleeps


def test_fallback_also_failing_reports_both(sleeps):
    h = lambda req: httpx.Response(503, json=OVERLOAD)  # noqa: E731
    cfg = LLMConfig("gemini", "gk", "gemini-main", fallback_model="gemini-backup")
    with pytest.raises(LLMError, match="gemini-main.*gemini-backup.*đều lỗi"):
        chat(cfg, "s", "u", client=client(h))


def test_emphasize_ok_and_rejects_changed_content():
    script = plain_text(MARKED)
    lib_marked = MARKED.replace("[curious]", "[questioning]")
    assert emphasize(GEM, script, client=client(lambda r: gemini_reply(lib_marked))) == lib_marked
    changed = "[excited] Một nội dung hoàn toàn khác không liên quan gì cả."
    with pytest.raises(LLMError, match="mất/đổi"):
        emphasize(GEM, script, client=client(lambda r: gemini_reply(changed)))


def test_emphasize_strips_tags_outside_library_and_logs():
    script = plain_text(MARKED)
    logs = []
    out = emphasize(GEM, script, client=client(lambda r: gemini_reply(MARKED)), log=logs.append)
    assert "[curious]" not in out and "[excited]" in out and "curious" in logs[0]


def test_emphasize_prompt_has_library_and_fillers():
    seen = {}

    def handler(req):
        seen["sys"] = json.loads(req.content)["systemInstruction"]["parts"][0]["text"]
        return gemini_reply("[amazed] WAOOOO! " + SCRIPT_4)

    emphasize(GEM, SCRIPT_4, ["đèo mẹ", "trời quơi"], "Ít", client=client(handler))
    assert "[baby voice]" in seen["sys"] and "u là trờiiiii" in seen["sys"]
    assert "đèo mẹ, trời quơi" in seen["sys"] and "khoảng 1 từ đệm" in seen["sys"]


def test_emphasize_allows_exclamation_but_limits_extra():
    long_add = "[amazed] WAOOOO trời ơi trời ơi quá trời quá đất luôn nha mọi người ơi! " + SCRIPT_4
    with pytest.raises(LLMError, match="chèn thêm"):
        emphasize(GEM, SCRIPT_4, client=client(lambda r: gemini_reply(long_add)))


SCRIPT_4 = ("Bình giữ nhiệt này giữ lạnh cả ngày. Inox ba một sáu an toàn. "
            "Có ống hút và quai xách tiện lợi. Bấm giỏ hàng ngay nhé.")


def test_check_kept_subsequence():
    check_kept("a b c d", "[excited] a x b c d")
    with pytest.raises(LLMError, match="1 từ"):
        check_kept("a b c d", "a c d")
    with pytest.raises(LLMError):
        check_kept("a b c d", "d c b a")


@pytest.mark.parametrize("level,n", [("Tắt", 0), ("Ít", 1), ("Vừa", 2), ("Nhiều", 3)])
def test_filler_levels(level, n):
    text, k = insert_fillers(SCRIPT_4, ["đèo mẹ", "trời quơi"], level, random.Random(0))
    assert k == n == count_fillers(text, ["đèo mẹ", "trời quơi"])
    if n:
        check_kept(SCRIPT_4, text, allowance=2 * n)
        assert not text.lower().startswith(("đèo", "trời"))  # câu mở đầu giữ nguyên


def test_fillers_not_repeated_back_to_back_and_after_tag():
    text = "Câu một. [excited] Câu hai. Câu ba. Câu bốn."
    out, k = insert_fillers(text, ["đèo mẹ", "trời quơi"], "Nhiều", random.Random(1))
    parts = sentences(out)
    assert parts[1].startswith("[excited] ") and k == 3
    used = [next(f for f in ("đèo mẹ", "trời quơi") if f in p.lower()) for p in parts[1:]]
    assert all(a != b for a, b in zip(used, used[1:]))


def test_fit_length_prompt():
    seen = {}

    def handler(req):
        seen["sys"] = json.loads(req.content)["systemInstruction"]["parts"][0]["text"]
        return gemini_reply("ngắn gọn")

    assert fit_length(GEM, SCRIPT_4, 30, 73, client=client(handler)) == "ngắn gọn"
    assert "30 giây" in seen["sys"] and "73 từ" in seen["sys"]


def test_make_variants_band_for_similar_clips():
    near = SCRIPT.replace("mỗi ngày", "mỗi sáng sớm")  # giống ~90%
    replies = iter([V1, near])  # V1 khác quá (< low) → thử lại
    logs = []
    out = make_variants(GEM, SCRIPT, 1, threshold=0.99, low=0.7, client=client(lambda r: gemini_reply(next(replies))),
                        log=logs.append)
    assert out == [near] and "lần thử 2" in logs[0]



# ---------- OpenAI: lọc model, bỏ temperature (v1.1.1) ----------
def test_openai_list_only_chat_models():
    ids = ["whisper-1", "omni-moderation-latest", "gpt-realtime-mini", "gpt-transcribe", "gpt-4o-mini", "gpt-4.1-mini",
           "o3", "gpt-5.5-pro", "dall-e-3", "tts-1", "text-embedding-3-small", "gpt-5.3-codex", "gpt-4o-mini-search-preview"]
    h = lambda r: httpx.Response(200, json={"data": [{"id": i} for i in ids]})  # noqa: E731
    cfg = LLMConfig("openai", "sk-x", "m", "https://api.openai.com/v1")
    assert list_models(cfg, client=client(h)) == ["o3", "gpt-4o-mini", "gpt-4.1-mini"]
    other = LLMConfig("openai", "k", "m", "https://example.test/v1")  # dịch vụ tương thích: không ép tiền tố gpt-
    h2 = lambda r: httpx.Response(200, json={"data": [{"id": "deepseek-chat"}, {"id": "whisper-large"}]})  # noqa: E731
    assert list_models(other, client=client(h2)) == ["deepseek-chat"]


def test_openai_temperature_unsupported_is_resent_without_it():
    bodies, logs = [], []

    def h(req):
        b = json.loads(req.content)
        bodies.append(b)
        if "temperature" in b:
            return httpx.Response(400, json={"error": {"message": "Unsupported value: 'temperature' does not support "
                                                                  "0.7 with this model."}})
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    cfg = LLMConfig("openai", "sk-x", "gpt-5-mini", "https://api.openai.com/v1")
    assert chat(cfg, "s", "u", client=client(h), log=logs.append) == "OK"
    assert "temperature" in bodies[0] and "temperature" not in bodies[1] and "temperature" in logs[0]


def test_openai_other_400_not_retried():
    calls = []

    def h(req):
        calls.append(1)
        return httpx.Response(400, json={"error": {"message": "bad model"}})

    with pytest.raises(LLMError, match="bad model"):
        chat(LLMConfig("openai", "sk-x", "zz"), "s", "u", client=client(h))
    assert len(calls) == 1


def test_library_samples_not_counted_as_extra():
    """Câu mẫu thư viện Adam chèn nguyên văn (10 từ) không bị tính vào giới hạn 15% (lỗi thấy khi chạy gpt-4o-mini thật)."""
    marked = ("[excited] Êeeee tao mới tìm được cái này hay lắm nèeee " + SCRIPT_4.replace("Bấm", "[excited] Ôi khônggg, bấm"))
    assert emphasize(GEM, SCRIPT_4, client=client(lambda r: gemini_reply(marked))) == marked
    free = "[excited] Trời ơi trời ơi các bạn ơi xem cái này đi nè hay cực luôn " + SCRIPT_4
    with pytest.raises(LLMError, match="chèn thêm"):
        emphasize(GEM, SCRIPT_4, client=client(lambda r: gemini_reply(free)))
