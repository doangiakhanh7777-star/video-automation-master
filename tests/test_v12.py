"""v1.2: Giọng AI theo cảnh (AI xem hình → mỗi cảnh 1 câu → cảnh dài đúng bằng câu), tốc độ 0.7–2.0,
hook, phụ đề TikTok, nhạc nền, phong cách, thẻ sản phẩm, hàng đợi."""
import json
import random
import shutil
from pathlib import Path

import httpx
import pytest

from clipforge import ffmpeg_cmd as fc
from clipforge import pipeline, scenescript
from clipforge.db import Cache
from clipforge.ident import identify
from clipforge.llm import LLMConfig, LLMError
from clipforge.paths import tool
from clipforge.pipeline import Job
from clipforge.scenes import Scene, SceneParams
from clipforge.scenescript import (Shot, custom_styles, describe_frames, insert_fillers_lines, shorten_lines, styles,
                                   word_budget, write_scene_script)
from clipforge.settings import Settings
from clipforge.shuffle import Clip
from clipforge.subtitles import cues_from_lines, write_ass

from .conftest import ffmpeg
from .test_e2e import check, go

FP, FF = tool("ffprobe"), tool("ffmpeg")
OAI = LLMConfig("openai", "sk-x", "gpt-4o-mini", "https://api.openai.com/v1")
GEM = LLMConfig("gemini", "g", "gemini-3.6-flash")


def client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def oai_reply(obj):
    return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(obj, ensure_ascii=False)}}]})


# ---------- phụ đề / hook ----------
def test_cues_from_lines_timing():
    cues = cues_from_lines(["Một hai ba.", "Bốn năm sáu bảy tám chín mười mười một."], [1.0, 2.0])
    assert cues[0].start == 0 and cues[0].end == pytest.approx(1.0)
    assert cues[-1].end == pytest.approx(3.0)
    words = [w for c in cues for w in c.words]
    assert all(a[1] == pytest.approx(b[0]) for a, b in zip(words, words[1:]))  # liền mạch, không chồng
    assert [w[2] for w in words][:3] == ["Một", "hai", "ba."]


def test_tiktok_ass_and_hook(tmp_path):
    cues = cues_from_lines(["xin chào cả nhà"], [2.0])
    p = write_ass(cues, tmp_path / "a.ass", 1080, 1920, tiktok=True, hook="Dừng lướt ngay!")
    t = p.read_text(encoding="utf-8-sig")
    assert t.count("Dialogue: 0") == 4 and "{\\c&H00F0FF&}XIN{\\c&HFFFFFF&} CHÀO" in t
    assert "Hook,,0,0,0,,DỪNG LƯỚT NGAY!" in t and "0:00:02.50" in t
    plain = write_ass(cues, tmp_path / "b.ass", 1080, 1920).read_text(encoding="utf-8-sig")
    assert "\\c&H" not in plain and "Hook,," not in plain.split("[Events]")[1]


# ---------- nhạc nền ----------
def test_final_cmd_music_and_metadata_index(tmp_path):
    cmd = fc.final_cmd(FF, tmp_path / "l.txt", tmp_path / "v.wav", tmp_path / "o.mp4", "libx264",
                       metadata=tmp_path / "m.txt", music=tmp_path / "bg.mp3", music_volume=0.2)
    fcx = cmd[cmd.index("-filter_complex") + 1]
    assert "sidechaincompress" in fcx and "volume=0.2" in fcx and "duration=first" in fcx
    assert cmd[cmd.index("-map_metadata") + 1] == "3" and cmd[cmd.index("-stream_loop") + 1] == "-1"
    with pytest.raises(ValueError):
        fc.final_cmd(FF, tmp_path / "l", tmp_path / "v", tmp_path / "o", "libx264", music=tmp_path / "x", music_volume=0)


def test_music_mix_renders_voice_length(tmp_path):
    vid, voice, music = tmp_path / "v.mp4", tmp_path / "voice.wav", tmp_path / "bg.mp3"
    ffmpeg("-f", "lavfi", "-i", "testsrc2=s=1080x1920:r=30:d=6", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(vid))
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=300:duration=4", str(voice))
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=700:duration=1.5", str(music))  # ngắn hơn → phải lặp
    (tmp_path / "l.txt").write_text(f"file '{vid.as_posix()}'\n", encoding="utf-8")
    out = tmp_path / "o.mp4"
    fc.run(fc.final_cmd(FF, tmp_path / "l.txt", voice, out, "libx264", music=music, music_volume=0.3))
    assert fc.duration(FP, out) == pytest.approx(4.0, abs=0.15)


# ---------- tốc độ đọc 0.7–2.0 ----------
@pytest.mark.parametrize("model,speed,api,extra", [("eleven_flash_v2_5", 1.5, 1.2, 1.25),
                                                   ("eleven_flash_v2_5", 1.1, 1.1, None),
                                                   ("eleven_flash_v2_5", 2.0, 1.2, 1.6667),
                                                   ("eleven_v3", 1.5, 1.0, 1.5),
                                                   ("eleven_v3", 0.7, 1.0, 0.7)])
def test_speaker_speed_split(monkeypatch, tmp_path, model, speed, api, extra):
    seen = {}
    ffmpeg("-f", "lavfi", "-i", "sine=duration=6", "-c:a", "libmp3lame", str(tmp_path / "src.mp3"))

    def synth(self, text, out):
        seen["api"] = self.speed
        shutil.copy(tmp_path / "src.mp3", out)
        return out

    monkeypatch.setattr(pipeline.ElevenLabsTTS, "synthesize", synth)
    st = Settings(elevenlabs_key="k", elevenlabs_voice_id="v", elevenlabs_model=model)
    speak = pipeline.make_speaker(st, speed, FF, FP, tmp_path, lambda: None, lambda m: None)
    out, dur = speak("xin chào", "a")
    assert seen["api"] == pytest.approx(api)
    assert dur == pytest.approx(6 / (extra or 1), abs=0.12)


# ---------- phong cách ----------
def test_styles_library():
    names = [s["name"] for s in styles()]
    assert len(names) >= 20 and len(set(names)) == len(names) and "Chồng – vợ lầy" in names
    assert {s["group"] for s in styles()} == {"Bán hàng", "Nuôi kênh"}
    assert custom_styles(["Bựa Hà Nội: nói giọng Hà Nội lầy", "thiếu dấu hai chấm", " : rỗng"]) == \
        [{"name": "Bựa Hà Nội", "group": "Tự thêm", "guide": "nói giọng Hà Nội lầy"}]


# ---------- AI xem hình ----------
def test_describe_frames_openai_images_and_batches():
    bodies = []

    def h(req):
        b = json.loads(req.content)
        bodies.append(b)
        n = sum(1 for part in b["messages"][1]["content"] if part["type"] == "image_url")
        return oai_reply({"scenes": [f"cảnh {i}" for i in range(n)]})

    out = describe_frames(OAI, [b"\xff\xd8jpg"] * 12, client=client(h))
    assert len(out) == 12 and len(bodies) == 2  # 10 + 2 ảnh
    img = bodies[0]["messages"][1]["content"][1]["image_url"]
    assert img["url"].startswith("data:image/jpeg;base64,") and img["detail"] == "low"
    assert bodies[0]["response_format"] == {"type": "json_object"}


def test_describe_frames_gemini_inline_and_retry_then_error():
    calls = []

    def h(req):
        b = json.loads(req.content)
        calls.append(b)
        assert b["contents"][0]["parts"][1]["inline_data"]["mime_type"] == "image/jpeg"
        assert b["generationConfig"]["responseMimeType"] == "application/json"
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": '{"scenes": ["chỉ 1"]}'}]}}]})

    with pytest.raises(LLMError, match="sai số lượng"):
        describe_frames(GEM, [b"a", b"b"], client=client(h))
    assert len(calls) == 2


# ---------- viết lời theo cảnh ----------
SHOTS = [Shot(2.0, "cận cảnh đầu xe màu đỏ"), Shot(3.0, "đuôi xe có đèn LED"), Shot(2.5, "người lái cười")]
INFO = {"topic": "Xe máy X", "facts": "Giá 30 triệu\nĐèn LED", "cta": "bấm giỏ hàng"}
STYLE = {"name": "Chồng – vợ lầy", "group": "Bán hàng", "guide": "Xưng chồng gọi vợ."}


def test_scene_script_prompt_and_result():
    seen = {}

    def h(req):
        b = json.loads(req.content)
        seen["sys"], seen["user"] = b["messages"][0]["content"], b["messages"][1]["content"]
        return oai_reply({"hook_text": "Vợ ơi nhìn nè!", "lines": ["[excited] Đầu xe đỏ chót!", "[curious] Đuôi LED sáng.",
                                                                     "Chồng cười tít mắt, bấm giỏ hàng nha vợ!"]})

    hook, lines = write_scene_script(OAI, SHOTS, INFO, "kịch bản cũ", STYLE, ["trời quơi"], "Ít", 2.8,
                                     avoid=["câu cũ"], client=client(h))
    assert hook == "Vợ ơi nhìn nè!" and len(lines) == 3
    assert lines[0] == "[excited] Đầu xe đỏ chót!" and lines[1] == "Đuôi LED sáng."  # [curious] ngoài thư viện → bỏ
    assert "Xưng chồng gọi vợ." in seen["sys"] and "ĐÚNG 3 câu" in seen["sys"] and "bấm giỏ hàng" in seen["sys"]
    assert "[baby voice]" in seen["sys"] and "trời quơi" in seen["sys"]
    assert f"(2.0s, tối đa {word_budget(2.0, 2.8)} từ) cận cảnh đầu xe màu đỏ" in seen["user"]
    assert "Giá 30 triệu" in seen["user"] and "kịch bản cũ" in seen["user"] and "câu cũ" in seen["user"]


def test_scene_script_wrong_count_retries_then_fails_and_no_tags_mode():
    calls = []

    def h(req):
        calls.append(json.loads(req.content)["messages"][0]["content"])
        return oai_reply({"hook_text": "", "lines": ["một", "hai"]})

    with pytest.raises(LLMError, match="cần 3"):
        write_scene_script(OAI, SHOTS, INFO, "", STYLE, [], "Tắt", 2.8, client=client(h), tags=False)
    assert len(calls) == 2 and "KHÔNG dùng tag" in calls[0] and "Không chèn từ đệm" in calls[0]


def test_shorten_lines_and_fillers_fallback():
    h = lambda r: oai_reply({"lines": ["[excited] Ngắn nè!"]})  # noqa: E731
    assert shorten_lines(OAI, ["[excited] Câu rất rất dài dòng"], [3], client=client(h)) == ["[excited] Ngắn nè!"]
    lines = ["Hook nè.", "[excited] Câu hai.", "Câu ba.", "Câu bốn."]
    out, n = insert_fillers_lines(lines, ["đèo mẹ", "trời quơi"], "Vừa", random.Random(0))
    assert n == 2 and out[0] == "Hook nè." and out[1].startswith("[excited] ")
    assert insert_fillers_lines(["Trời quơi, có rồi."], ["trời quơi"], "Nhiều", random.Random(0)) == (["Trời quơi, có rồi."], 0)


# ---------- khớp cảnh theo câu ----------
def test_allocate_extends_long_lines_with_other_scenes():
    sc = [Scene(Path(f"v{i}.mp4"), 0.0, 3.0) for i in range(4)]
    plan = [Clip(sc[0], 0.0, 3.0, 3.0), Clip(sc[1], 0.0, 3.0, 3.0)]
    clips, extra = pipeline.allocate(plan, [2.0, 7.5], sc, 1.0, random.Random(0))
    assert sum(c.out_dur for c in clips) == pytest.approx(9.5) and extra == 2
    assert clips[0].out_dur == pytest.approx(2.0) and clips[1].scene == sc[1]
    assert all(a.scene != b.scene for a, b in zip(clips, clips[1:]))


# ---------- chạy thật (mock AI + ElevenLabs, render FFmpeg thật) ----------
@pytest.fixture
def fake_ai(monkeypatch, tmp_path_factory):
    d = tmp_path_factory.mktemp("lines")
    state = {"describe": 0, "write": [], "shorten": 0, "spoken": []}
    tones = {}
    for sec in (1.2, 1.8, 2.4, 9.0):
        tones[sec] = d / f"t{sec}.mp3"
        ffmpeg("-f", "lavfi", "-i", f"sine=frequency=450:duration={sec}", "-c:a", "libmp3lame", str(tones[sec]))

    def describe(cfg, images, client=None, log=None):
        state["describe"] += len(images)
        return [f"mô tả cảnh {i}" for i in range(len(images))]

    def write(cfg, shots, info, original, style, fillers, level, wps, avoid=(), client=None, log=None, attempts=2,
              tags=True):
        state["write"].append((style["name"], len(shots), list(avoid)))
        n = len(state["write"])
        return f"Hook {n}", [f"[excited] Clip {n} câu {k} nè." if k else f"DÀI {n}" for k in range(len(shots))]

    def shorten(cfg, lines, limits, client=None, log=None):
        state["shorten"] += 1
        return [f"ngắn {i}" for i in range(len(lines))]

    def synth(self, text, out):
        state["spoken"].append(text)
        sec = 9.0 if text.startswith("DÀI") else 1.2 if "ngắn" in text else 1.8 if "câu 1" in text else 2.4
        shutil.copy(tones[sec], out)
        return out

    monkeypatch.setattr(pipeline, "describe_frames", describe)
    monkeypatch.setattr(pipeline, "write_scene_script", write)
    monkeypatch.setattr(pipeline, "shorten_lines", shorten)
    monkeypatch.setattr(pipeline.ElevenLabsTTS, "synthesize", synth)
    return state


def scene_job(video, **kw):
    return Job(videos=[video], count=2, audio_mode="tts", target_sec=10.0, info=INFO, category="Xe máy",
               styles=[STYLE, {"name": "Bạn thân tao – mày", "group": "Bán hàng", "guide": "tao mày"}],
               scene=SceneParams(min_sec=2, max_sec=4), subtitles=True, tiktok_subs=True, hook=True, **kw)


def test_scene_mode_end_to_end(fake_ai, synthetic_video, tmp_path):
    st = Settings(encoder="auto", output_dir=str(tmp_path / "out"), elevenlabs_key="k", elevenlabs_voice_id="v",
                  llm_key="x", filler_level="Tắt", similarity_threshold=0.99)
    music = tmp_path / "bg.mp3"
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=800:duration=3", str(music))
    outs, logs = go(scene_job(synthetic_video, music=music), st)
    assert len(outs) == 2
    # câu đầu mỗi clip dài 9s > cảnh (≤4s) → AI rút gọn rồi đọc lại bằng câu 1.2s
    assert fake_ai["shorten"] == 2 and any("rút gọn" in m for m in logs)
    assert [w[0] for w in fake_ai["write"]] == ["Chồng – vợ lầy", "Bạn thân tao – mày"]  # xoay vòng phong cách
    assert fake_ai["write"][1][2] and "Clip 1" in fake_ai["write"][1][2][0]  # clip 2 được dặn tránh lời clip 1
    for o in outs:
        m, _ = identify(o, Cache(), FP)
        lines = m["script"].split("\n")
        expect = 1.2 + sum(1.8 if "câu 1" in x else 2.4 for x in lines[1:])  # video dài đúng bằng tổng câu
        check(o, 1080, 1920, expect)
        assert lines[0] == "ngắn 0" and m["category"] == "Xe máy"
        srt = o.with_suffix(".srt").read_text(encoding="utf-8")
        assert "câu" in srt and "[excited]" not in srt  # phụ đề lấy chữ kịch bản, không lộ tag
    n_desc = fake_ai["describe"]
    assert n_desc >= 1
    go(scene_job(synthetic_video), st)  # chạy lại: cảnh đã xem có trong cache → không gọi AI xem hình nữa
    assert fake_ai["describe"] == n_desc


def test_scene_mode_requires_style_and_info(synthetic_video):
    with pytest.raises(ValueError, match="thời lượng"):
        Job(videos=[synthetic_video], audio_mode="tts", info=INFO).validate()
    with pytest.raises(ValueError, match="thông tin sản phẩm"):
        Job(videos=[synthetic_video], audio_mode="tts", target_sec=10).validate()


def test_review_lines_must_keep_count(fake_ai, synthetic_video, tmp_path):
    st = Settings(encoder="auto", output_dir=str(tmp_path / "out"), elevenlabs_key="k", elevenlabs_voice_id="v",
                  llm_key="x", filler_level="Tắt", review_scripts=True)
    job = scene_job(synthetic_video)
    with pytest.raises(ValueError, match="giữ đúng"):
        pipeline.run_job(job, st, lambda p, m: None, lambda lv, m: None, review=lambda texts: ["chỉ 1 dòng"] * len(texts))


# ---------- dữ liệu: thẻ sản phẩm, mô tả cảnh ----------
def test_category_info_and_scene_desc(tmp_path):
    import sqlite3
    db = tmp_path / "old.db"
    old = sqlite3.connect(db)
    old.executescript("CREATE TABLE categories(id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL, created REAL NOT NULL);"
                      "INSERT INTO categories(name, created) VALUES('Cũ', 1);")
    old.commit()
    old.close()
    c = Cache(db)  # v1.1 → v1.2: tự thêm cột info, không mất danh mục cũ
    assert c.categories() == ["Cũ"] and c.category_info("Cũ") == {}
    c.set_category_info("Cũ", {"topic": "Bình", "facts": "700ml"})
    assert c.category_info("Cũ") == {"topic": "Bình", "facts": "700ml"}
    assert c.get_desc("k") is None
    c.put_desc("k", "đầu xe")
    assert c.get_desc("k") == "đầu xe"
    c.close()


def test_cta_replaces_last_line_verbatim_never_doubled():
    seen, logs = {}, []

    def h(req):
        seen["sys"] = json.loads(req.content)["messages"][0]["content"]
        return oai_reply({"hook_text": "", "lines": ["Một.", "Hai.", "[excited] Ba nè, mua liền đi vợ!"]})

    _, lines = write_scene_script(OAI, SHOTS, INFO, "", STYLE, [], "Tắt", 2.8, client=client(h), log=logs.append)
    assert "NGUYÊN VĂN" in seen["sys"] and "“bấm giỏ hàng”" in seen["sys"]
    assert lines[-1] == "[excited] bấm giỏ hàng!" and "nguyên văn" in logs[0]  # thay, giữ tag, không nối thêm
    h2 = lambda r: oai_reply({"hook_text": "", "lines": ["Một.", "Hai.", "Vợ bấm giỏ hàng liền đi!"]})  # noqa: E731
    _, lines = write_scene_script(OAI, SHOTS, INFO, "", STYLE, [], "Tắt", 2.8, client=client(h2))
    assert lines[-1] == "Vợ bấm giỏ hàng liền đi!"  # AI đã chép đủ → giữ câu của AI
    # lời kêu gọi dài, AI diễn ý (thiếu nhiều chữ) → thay bằng nguyên văn, chỉ 1 lần
    cta = ("Bác nào đang chạy xe SUV, muốn xế yêu đẹp hơn, chất hơn và khác biệt hơn thì liên hệ ngay "
           "Cửa hàng ABC để được tư vấn và lắp đặt nha!")
    h3 = lambda r: oai_reply({"hook_text": "", "lines": ["Một.", "Hai.",  # noqa: E731
                                                          "[excited] Các bác chạy xe SUV ghé Cửa hàng ABC nha!"]})
    _, lines = write_scene_script(OAI, SHOTS, {**INFO, "cta": cta}, "", STYLE, [], "Tắt", 2.8, client=client(h3))
    assert lines[-1] == f"[excited] {cta}" and lines[-1].count("Cửa hàng ABC") == 1
    # không nhập lời kêu gọi → AI tự kêu gọi, không ép
    h4 = lambda r: oai_reply({"hook_text": "", "lines": ["Một.", "Hai.", "Follow nha!"]})  # noqa: E731
    _, lines = write_scene_script(OAI, SHOTS, {"topic": "X"}, "", STYLE, [], "Tắt", 2.8, client=client(h4))
    assert lines[-1] == "Follow nha!"


def test_cta_last_line_not_shortened(fake_ai, synthetic_video, tmp_path, monkeypatch):
    def write(cfg, shots, info, original, style, fillers, level, wps, avoid=(), client=None, log=None, attempts=2,
              tags=True):
        return "Hook", [f"câu {k} nè" for k in range(len(shots) - 1)] + ["DÀI kêu gọi bấm giỏ hàng"]

    monkeypatch.setattr(pipeline, "write_scene_script", write)
    st = Settings(encoder="auto", output_dir=str(tmp_path / "out"), elevenlabs_key="k", elevenlabs_voice_id="v",
                  llm_key="x", filler_level="Tắt", similarity_threshold=0.99)
    outs, _ = go(Job(videos=[synthetic_video], count=1, audio_mode="tts", target_sec=10.0, info=INFO, styles=[STYLE],
                     scene=SceneParams(min_sec=2, max_sec=4)), st)
    assert fake_ai["shorten"] == 0  # câu cuối 9s dài hơn cảnh nhưng chứa lời kêu gọi → giữ nguyên, ghép cảnh phụ
    m, _ = identify(outs[0], Cache(), FP)
    assert m["script"].splitlines()[-1] == "DÀI kêu gọi bấm giỏ hàng"


# ---------- credit ElevenLabs ----------
def test_quota_error_not_reported_as_bad_key():
    from clipforge.net import APIError, request
    body = {"detail": {"status": "quota_exceeded", "message": "You have 1 credits remaining, while 49 credits are required"}}
    c = client(lambda r: httpx.Response(401, json=body))
    with pytest.raises(APIError) as e:
        request(c, "POST", "https://x", service="ElevenLabs")
    assert e.value.code == "quota_exceeded" and "hết credit" in str(e.value) and "key sai" not in str(e.value)
    c = client(lambda r: httpx.Response(401, json={"detail": {"status": "invalid_api_key", "message": "Invalid"}}))
    with pytest.raises(APIError, match="key sai"):
        request(c, "POST", "https://x", service="ElevenLabs")


def test_credit_cost_and_credits_left():
    from clipforge.tts import TTSError, credit_cost, credits_left
    assert credit_cost("[surprised] U là trờiiiii! Đây mà là Innova Cross hả các bác?", "eleven_v3") == 49  # số thật
    assert credit_cost("abc", "eleven_flash_v2_5") == 2
    ok = client(lambda r: httpx.Response(200, json={"character_count": 9000, "character_limit": 10000}))
    assert credits_left("k", ok) == 1000
    no_perm = client(lambda r: httpx.Response(401, json={"detail": {"status": "missing_permissions", "message": "x"}}))
    assert credits_left("k", no_perm) is None
    bad = client(lambda r: httpx.Response(401, json={"detail": {"status": "invalid_api_key", "message": "x"}}))
    with pytest.raises(TTSError, match="key sai"):
        credits_left("k", bad)


def test_scene_mode_stops_before_ai_when_no_credit(fake_ai, synthetic_video, tmp_path, monkeypatch):
    from clipforge.tts import TTSError
    st = Settings(encoder="auto", output_dir=str(tmp_path / "out"), elevenlabs_key="k", elevenlabs_voice_id="v",
                  llm_key="x", filler_level="Tắt")
    monkeypatch.setattr(pipeline, "credits_left", lambda key: 1)
    with pytest.raises(TTSError, match="còn 1, cần ít nhất"):
        pipeline.run_job(scene_job(synthetic_video), st, lambda p, m: None, lambda lv, m: None)
    assert fake_ai["describe"] == 0 and fake_ai["write"] == [] and fake_ai["spoken"] == []  # chưa tốn tiền gì


def test_scene_mode_exact_credit_check_before_reading(fake_ai, synthetic_video, tmp_path, monkeypatch):
    from clipforge.tts import TTSError
    st = Settings(encoder="auto", output_dir=str(tmp_path / "out"), elevenlabs_key="k", elevenlabs_voice_id="v",
                  llm_key="x", filler_level="Tắt", words_per_sec=0.1, similarity_threshold=0.99)  # ước lượng sớm nhỏ → qua bước đầu
    monkeypatch.setattr(pipeline, "credits_left", lambda key: 10)
    with pytest.raises(TTSError, match="còn 10, cần cho 2 video"):
        pipeline.run_job(scene_job(synthetic_video), st, lambda p, m: None, lambda lv, m: None)
    assert len(fake_ai["write"]) == 2 and fake_ai["spoken"] == []  # viết xong, chưa đọc câu nào


def test_credit_check_warns_when_key_cannot_read(fake_ai, synthetic_video, tmp_path, monkeypatch):
    st = Settings(encoder="auto", output_dir=str(tmp_path / "out"), elevenlabs_key="k", elevenlabs_voice_id="v",
                  llm_key="x", filler_level="Tắt", similarity_threshold=0.99)
    monkeypatch.setattr(pipeline, "credits_left", lambda key: None)
    outs, logs = go(scene_job(synthetic_video), st)
    assert len(outs) == 2 and any("Không kiểm được credit" in m for m in logs)
