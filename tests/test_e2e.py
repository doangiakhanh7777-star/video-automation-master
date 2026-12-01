"""Render thật bằng FFmpeg, kiểm chứng bằng ffprobe (9:16, ≥1080p, đúng thời lượng)."""
import shutil
import subprocess
from pathlib import Path

import pytest

from clipforge import ffmpeg_cmd as fc
from clipforge import pipeline
from clipforge.paths import bundled_whisper_model, tool
from clipforge.pipeline import Job, run_job
from clipforge.scenes import SceneParams
from clipforge.settings import Settings
from clipforge.shuffle import NotEnoughScenes
from clipforge.subtitles import transcribe

from .conftest import ffmpeg

TF = fc.TransformRanges(flip=True, speed=(1.01, 1.05), brightness=(-0.03, 0.03), contrast=(0.97, 1.06),
                        saturation=(0.95, 1.12), zoom=(1.0, 1.06))


def go(job: Job, st: Settings) -> tuple[list[Path], list[str]]:
    logs = []
    outs = run_job(job, st, lambda p, m: None, lambda lvl, m: logs.append(f"{lvl} {m}"))
    return outs, logs


def check(out: Path, w: int, h: int, dur: float):
    info = fc.probe(tool("ffprobe"), out)
    v = next(s for s in info["streams"] if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == (w, h)
    assert v["width"] * 16 == v["height"] * 9 and v["width"] >= 1080
    assert any(s["codec_type"] == "audio" for s in info["streams"])
    assert float(info["format"]["duration"]) == pytest.approx(dur, abs=0.2)


@pytest.mark.parametrize("encoder,res", [("libx264", (1080, 1920)), ("h264_nvenc", (1080, 1920)),
                                         ("libx264", (1440, 2560)), ("h264_nvenc", (2160, 3840))])
def test_render_file_audio(synthetic_video, tone_audio, tmp_path, encoder, res):
    st = Settings(encoder=encoder, output_dir=str(tmp_path / "out"))
    job = Job(videos=[synthetic_video], count=2, audio_mode="file", audio_path=tone_audio, resolution=res,
              scene=SceneParams(min_sec=2, max_sec=5), transforms=TF, seed=7)
    outs, logs = go(job, st)
    assert len(outs) == 2
    assert any(f"Encoder: {encoder}" in line for line in logs)
    for o in outs:
        check(o, *res, 9.0)


def test_auto_encoder_and_audio_from_video(synthetic_video, tmp_path):
    talk = tmp_path / "talk.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=gray:s=540x960:d=6", "-f", "lavfi", "-i", "sine=frequency=300:duration=6",
           "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(talk))
    st = Settings(encoder="auto", output_dir=str(tmp_path / "out"))
    job = Job(videos=[synthetic_video], audio_mode="video", audio_path=talk, scene=SceneParams(min_sec=2, max_sec=5))
    outs, logs = go(job, st)
    check(outs[0], 1080, 1920, 6.0)
    assert any("Encoder: h264_nvenc" in line for line in logs)  # máy này có GTX 1650


def test_burn_subtitles(synthetic_video, tone_audio, tmp_path, monkeypatch):
    from clipforge.subtitles import Cue

    monkeypatch.setattr(pipeline, "transcribe",
                        lambda a, m, log: [Cue(0.2, 3.0, "Xin chào các bạn"), Cue(3.2, 8.5, "Tiếng Việt có dấu đầy đủ")])
    st = Settings(encoder="libx264", output_dir=str(tmp_path / "out"))
    job = Job(videos=[synthetic_video], audio_mode="file", audio_path=tone_audio, subtitles=True,
              scene=SceneParams(min_sec=2, max_sec=5))
    outs, _ = go(job, st)
    check(outs[0], 1080, 1920, 9.0)
    assert "Tiếng Việt có dấu" in outs[0].with_suffix(".srt").read_text(encoding="utf-8")


def test_tagged_script_skips_ai_emphasis(tone_audio, tmp_path, monkeypatch):
    """Kịch bản người dùng đã tự gắn tag → không gọi Gemini nhấn nhá (tránh lỗi 503 vô ích), đọc đúng tag đã chuẩn hóa."""
    def no_llm(*a, **k):
        raise AssertionError("không được gọi LLM nhấn nhá")

    monkeypatch.setattr(pipeline, "emphasize", no_llm)
    spoken = []

    def fake_synth(self, text, out):
        spoken.append(text)
        shutil.copy(tone_audio, out)
        return out

    monkeypatch.setattr(pipeline.ElevenLabsTTS, "synthesize", fake_synth)
    st = Settings(elevenlabs_key="k", elevenlabs_voice_id="v", llm_key="x", filler_level="Tắt")
    job = Job(videos=[tone_audio], audio_mode="tts", script="[smile.] hí hí [amazed] WAOOOO nhìn nè!", emphasize=True)
    logs = []
    pipeline.prepare_audio(job, st, None, tool("ffprobe"), tmp_path, logs.append, lambda: None, lambda lv, m: None)
    assert spoken == ["[smile] hí hí [amazed] WAOOOO nhìn nè!"]
    assert any("bỏ qua bước AI nhấn nhá" in m for m in logs)


def test_missing_footage_repeats_scenes_and_renders_full_audio(synthetic_video, tmp_path):
    """60s giọng nhưng chỉ ~16s hình → vẫn xuất đủ 60s, lặp cảnh không liền nhau, có cảnh báo."""
    long_audio = tmp_path / "long.wav"
    ffmpeg("-f", "lavfi", "-i", "sine=duration=60", str(long_audio))
    st = Settings(encoder="auto", output_dir=str(tmp_path / "out"))
    job = Job(videos=[synthetic_video], audio_mode="file", audio_path=long_audio, scene=SceneParams(min_sec=2, max_sec=5))
    outs, logs = go(job, st)
    check(outs[0], 1080, 1920, 60.0)
    assert any(m.startswith("WARN") and "đã lặp" in m for m in logs)


def test_no_valid_scene_still_raises(tmp_path, tone_audio):
    black = tmp_path / "black.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=black:s=540x960:r=30:d=6", "-c:v", "libx264", str(black))
    job = Job(videos=[black], audio_mode="file", audio_path=tone_audio)
    with pytest.raises(NotEnoughScenes, match="Không có cảnh nào"):
        go(job, Settings(encoder="libx264", output_dir=str(tmp_path / "out")))


def test_whisper_offline_model_runs(tmp_path):
    """Model 'small' đóng gói kèm chạy được offline. Giọng mẫu tạo bằng Windows SAPI (không có giọng Việt sẵn)."""
    wav = tmp_path / "speech.wav"
    ps = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
          f"$s.SetOutputToWaveFile('{wav}'); $s.Speak('Hello, this is a subtitle test for ClipForge.'); $s.Dispose()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True)
    cues = transcribe(wav, bundled_whisper_model(), log=lambda m: None)
    assert cues and all(c.end > c.start for c in cues)
