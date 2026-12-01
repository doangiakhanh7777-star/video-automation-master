"""v1.1: kịch bản theo thời lượng, duyệt trước khi đọc, nhận diện video, làm clip tương tự."""
import shutil
from pathlib import Path

import pytest

from clipforge import ffmpeg_cmd as fc
from clipforge import pipeline
from clipforge.db import Cache
from clipforge.ident import identify, sha1_file
from clipforge.paths import tool
from clipforge.pipeline import Job, similar_job
from clipforge.scenes import SceneParams
from clipforge.settings import Settings

from .conftest import ffmpeg
from .test_e2e import check, go

FP = tool("ffprobe")


@pytest.fixture(scope="module")
def tones(tmp_path_factory):
    d = tmp_path_factory.mktemp("tones")
    out = {}
    for sec in (8.0, 9.0, 9.4, 12.0):
        out[sec] = d / f"t{sec}.mp3"
        ffmpeg("-f", "lavfi", "-i", f"sine=frequency=500:duration={sec}", "-c:a", "libmp3lame", str(out[sec]))
    return out


def tts_job(**kw) -> Job:
    return Job(videos=[Path("x.mp4")], audio_mode="tts", script="Câu một. Câu hai. Câu ba.", emphasize=False, **kw)


def run_prepare(job, st, tmp_path, review=None):
    logs = []
    files, scripts = pipeline.prepare_audio(job, st, None, FP, tmp_path, logs.append, lambda: None,
                                            lambda lv, m: logs.append(f"{lv} {m}"), review)
    return files, scripts, logs


@pytest.fixture
def fake_tts(monkeypatch, tones):
    """Mỗi lần đọc trả về tone có độ dài theo hàng đợi `durs`; ghi lại văn bản đã gửi."""
    state = {"durs": [], "spoken": []}

    def synth(self, text, out):
        state["spoken"].append(text)
        shutil.copy(tones[state["durs"].pop(0)], out)
        return out

    monkeypatch.setattr(pipeline.ElevenLabsTTS, "synthesize", synth)
    return state


ST = dict(elevenlabs_key="k", elevenlabs_voice_id="v", llm_key="x", filler_level="Tắt", words_per_sec=2.0)


def test_script_fitted_to_duration_and_corrected_once(monkeypatch, fake_tts, tmp_path):
    calls = []

    def fit(cfg, text, sec, n, log=None):
        calls.append((sec, n))
        return f"bản {len(calls)} " + "từ " * n

    monkeypatch.setattr(pipeline, "fit_length", fit)
    fake_tts["durs"] = [12.0, 9.0]  # lần đầu lệch +33% → chỉnh 1 vòng, lần sau khớp
    st = Settings(**ST)
    files, scripts, logs = run_prepare(tts_job(target_sec=9.0), st, tmp_path)
    assert calls[0] == (9.0, round(9 * 2.0 * 0.87)) and len(calls) == 2 and len(fake_tts["spoken"]) == 2
    assert scripts[0].startswith("bản 2") and any("lệch +3" in m for m in logs)
    assert Settings.load().words_per_sec == st.words_per_sec != 2.0  # đã đo lại và lưu


def test_small_deviation_no_reread(monkeypatch, fake_tts, tmp_path):
    monkeypatch.setattr(pipeline, "fit_length", lambda cfg, t, sec, n, log=None: t)
    fake_tts["durs"] = [9.4]  # +4%
    run_prepare(tts_job(target_sec=9.0), Settings(**ST), tmp_path)
    assert len(fake_tts["spoken"]) == 1


def test_review_edits_reach_tts(fake_tts, tmp_path):
    fake_tts["durs"] = [8.0]
    files, scripts, _ = run_prepare(tts_job(), Settings(**ST, review_scripts=True), tmp_path,
                                    review=lambda s: [x + " Đã sửa." for x in s])
    assert fake_tts["spoken"] == ["Câu một. Câu hai. Câu ba. Đã sửa."] and scripts[0].endswith("Đã sửa.")


def test_skip_review_setting(fake_tts, tmp_path):
    fake_tts["durs"] = [8.0]

    def boom(s):
        raise AssertionError("không được mở bước duyệt")

    run_prepare(tts_job(), Settings(**ST), tmp_path, review=boom)  # mặc định không duyệt


def test_review_cancel_stops(fake_tts, tmp_path):
    def cancel(s):
        raise pipeline.Cancelled("Đã hủy ở bước duyệt kịch bản.")

    with pytest.raises(pipeline.Cancelled):
        run_prepare(tts_job(), Settings(**ST, review_scripts=True), tmp_path, review=cancel)
    assert not fake_tts["spoken"]


def test_fillers_rule_inserted_when_no_emphasis(fake_tts, tmp_path):
    fake_tts["durs"] = [8.0]
    st = Settings(**{**ST, "filler_level": "Nhiều"}, filler_words=["trời quơi"])
    _, scripts, logs = run_prepare(tts_job(), st, tmp_path)
    assert scripts[0].lower().count("trời quơi") == 2 and any("theo luật" in m for m in logs)


def test_speed_sent_to_elevenlabs(tmp_path):
    import json

    import httpx

    from clipforge.tts import ElevenLabsTTS, TTSError
    bodies = []
    c = httpx.Client(transport=httpx.MockTransport(
        lambda r: bodies.append(json.loads(r.content)) or httpx.Response(200, content=b"x",
                                                                         headers={"content-type": "audio/mpeg"})))
    ElevenLabsTTS("k", "v", "eleven_flash_v2_5", client=c, speed=1.1).synthesize("hi", tmp_path / "a.mp3")
    ElevenLabsTTS("k", "v", "eleven_flash_v2_5", client=c).synthesize("hi", tmp_path / "b.mp3")
    ElevenLabsTTS("k", "v", "eleven_v3", client=c, speed=1.1).synthesize("hi", tmp_path / "c.mp3")
    assert bodies[0]["voice_settings"] == {"speed": 1.1} and "voice_settings" not in bodies[1]
    assert "voice_settings" not in bodies[2]  # v3 bỏ qua speed → app dùng atempo
    with pytest.raises(TTSError, match="0.7–1.2"):
        ElevenLabsTTS("k", "v", speed=1.5)


# ---------- nhận diện + clip tương tự (render thật) ----------
@pytest.fixture
def rendered(synthetic_video, tone_audio, tmp_path):
    st = Settings(encoder="auto", output_dir=str(tmp_path / "out"))
    job = Job(videos=[synthetic_video], audio_mode="file", audio_path=tone_audio, category="Bình giữ nhiệt",
              scene=SceneParams(min_sec=2, max_sec=4))
    outs, logs = go(job, st)
    return outs[0], st


def test_output_in_category_folder_and_identified(rendered, tmp_path):
    out, st = rendered
    assert out.parent == tmp_path / "out" / "Bình giữ nhiệt"
    cache = Cache()
    m, how = identify(out, cache, FP)
    assert how == "metadata" and m["category"] == "Bình giữ nhiệt" and m["scenes"] and m["audio_mode"] == "file"

    stripped = tmp_path / "stripped.mp4"
    ffmpeg("-i", str(out), "-map_metadata", "-1", "-c", "copy", str(stripped))
    assert fc.format_tags(FP, stripped).get("comment") is None
    assert identify(stripped, cache, FP)[1] == "phash"

    reenc = tmp_path / "reenc.mp4"
    ffmpeg("-i", str(out), "-map_metadata", "-1", "-c:v", "libx264", "-crf", "30", "-c:a", "copy", str(reenc))
    assert identify(reenc, cache, FP)[1] == "phash"

    cache.add_output("", stripped, sha1_file(stripped), "j", 1, {"x": 1}, "0,0,0,0,0")
    assert identify(stripped, cache, FP) == ({"x": 1}, "sha1")

    other = tmp_path / "other.mp4"
    ffmpeg("-f", "lavfi", "-i", "mandelbrot=s=540x960:r=30", "-t", "3", "-c:v", "libx264", str(other))
    assert identify(other, cache, FP) is None
    cache.close()


def test_similar_clips_from_manifest(rendered, tmp_path):
    out, st = rendered
    m, _ = identify(out, Cache(), FP)
    job = similar_job(m, 2, 0.6, 0.7, "Bình giữ nhiệt")
    assert job.fixed_transform == fc.Transform(**m["transform"]) and job.audio_mode == "file"
    outs, logs = go(job, st)
    assert len(outs) == 2
    for o in outs:
        check(o, 1080, 1920, 9.0)
    assert sum("giống hình video gốc" in x for x in logs) == 2


def test_similar_job_reports_missing_source(rendered):
    out, _ = rendered
    m, _ = identify(out, Cache(), FP)
    m = {**m, "videos": [str(Path(m["videos"][0]).with_name("da_xoa.mp4"))]}
    with pytest.raises(FileNotFoundError, match="da_xoa.mp4"):
        similar_job(m, 1, 0.7, 0.7, "")


def test_plan_similar_hits_target():
    import random

    from clipforge.scenes import Scene
    from clipforge.shuffle import order_diff, plan_similar
    pool = [Scene(Path(f"v{i % 2}.mp4"), i * 10.0, i * 10.0 + 3) for i in range(20)]
    ref = pool[:6]
    for sim in (0.3, 0.6, 0.9):
        plans = plan_similar(pool, ref, [18.0] * 2, [1.0] * 2, 2.0, sim, random.Random(1))
        for p in plans:
            got = 1 - order_diff([c.scene for c in p.clips], ref)
            assert abs(got - sim) <= 0.1 and p.similarity == pytest.approx(got) and not p.warnings


def test_v3_speed_applied_with_atempo(fake_tts, tmp_path):
    fake_tts["durs"] = [12.0]
    st = Settings(**ST, voice_speed=1.2, elevenlabs_model="eleven_v3")
    logs = []
    files, _ = pipeline.prepare_audio(tts_job(), st, tool("ffmpeg"), FP, tmp_path, logs.append, lambda: None,
                                      lambda lv, m: None)
    assert fc.duration(FP, files[0]) == pytest.approx(10.0, abs=0.15) and "_x1.2" in files[0].name
    assert any("atempo" in m for m in logs)


def test_flash_speed_not_double_applied(fake_tts, tmp_path):
    fake_tts["durs"] = [12.0]
    st = Settings(**ST, voice_speed=1.2, elevenlabs_model="eleven_flash_v2_5")
    files, _ = pipeline.prepare_audio(tts_job(), st, tool("ffmpeg"), FP, tmp_path, lambda m: None, lambda: None,
                                      lambda lv, m: None)
    assert fc.duration(FP, files[0]) == pytest.approx(12.0, abs=0.15)


def test_pause_only_script_still_emphasized(monkeypatch, fake_tts, tmp_path):
    called = []
    monkeypatch.setattr(pipeline, "emphasize", lambda cfg, t, f, lv, log=None: called.append(t) or "[excited] " + t)
    fake_tts["durs"] = [8.0]
    job = Job(videos=[Path("x.mp4")], audio_mode="tts", script="Câu một. [pause:2]", emphasize=True)
    run_prepare(job, Settings(**ST), tmp_path)
    assert called and fake_tts["spoken"][0].startswith("[excited]")
