import random
from pathlib import Path

import pytest

from clipforge import ffmpeg_cmd as fc
from clipforge.settings import RESOLUTIONS

FF = Path("ffmpeg.exe")


@pytest.mark.parametrize("w,h", list(RESOLUTIONS.values()))
@pytest.mark.parametrize("encoder", ["h264_nvenc", "libx264"])
def test_segment_cmd_9x16(w, h, encoder):
    cmd = fc.segment_cmd(FF, Path("in.mp4"), 1.5, 3.15, 3.0, Path("o.mp4"), w, h, fc.Transform(), encoder)
    vf = cmd[cmd.index("-vf") + 1]
    assert f"crop={w}:{h}" in vf and "fps=30" in vf and "format=yuv420p" in vf
    assert cmd[cmd.index("-c:v") + 1] == encoder
    assert w * 16 == h * 9 and w >= 1080


def test_rejects_below_1080_or_wrong_ratio():
    with pytest.raises(ValueError, match="1080p"):
        fc.video_filter(720, 1280, fc.Transform())
    with pytest.raises(ValueError, match="9:16"):
        fc.video_filter(1920, 1080, fc.Transform())


def test_transform_filters():
    vf = fc.video_filter(1080, 1920, fc.Transform(flip=True, speed=1.03, brightness=0.02, contrast=1.05,
                                                  saturation=1.1, zoom=1.05))
    assert "setpts=PTS/1.03" in vf and "hflip" in vf
    assert "eq=brightness=0.02:contrast=1.05:saturation=1.1" in vf
    assert "scale=1134:2016" in vf and "crop=1080:1920" in vf


def test_neutral_transform_has_no_extras():
    vf = fc.video_filter(1080, 1920, fc.Transform())
    assert "hflip" not in vf and "eq=" not in vf and "setpts" not in vf


def test_ranges_sample_within_bounds():
    r = fc.TransformRanges(flip=True, speed=(1.01, 1.05), zoom=(1.0, 1.08), saturation=(0.9, 1.1))
    for i in range(50):
        t = r.sample(random.Random(i))
        assert t.flip and 1.01 <= t.speed <= 1.05 and 1.0 <= t.zoom <= 1.08 and 0.9 <= t.saturation <= 1.1
        assert t.brightness == 0.0 and t.contrast == 1.0


def test_encoder_args():
    assert fc.encoder_args("h264_nvenc")[:2] == ["-c:v", "h264_nvenc"]
    assert "-cq" in fc.encoder_args("h264_nvenc")
    assert fc.encoder_args("libx264", final=True)[fc.encoder_args("libx264", final=True).index("-preset") + 1] == "medium"
    with pytest.raises(ValueError):
        fc.encoder_args("hevc_amf")


def test_final_cmd_copy_vs_subtitles():
    plain = fc.final_cmd(FF, Path("l.txt"), Path("a.mp3"), Path("o.mp4"), "libx264")
    assert plain[plain.index("-c:v") + 1] == "copy" and "-shortest" in plain
    subbed = fc.final_cmd(FF, Path("l.txt"), Path("a.mp3"), Path("o.mp4"), "h264_nvenc", "subs.ass")
    assert "subtitles=subs.ass" in subbed and "h264_nvenc" in subbed


def test_resolve_encoder(monkeypatch):
    monkeypatch.setattr(fc, "nvenc_available", lambda ff: False)
    assert fc.resolve_encoder("auto", FF) == "libx264"
    assert fc.resolve_encoder("libx264", FF) == "libx264"
    with pytest.raises(fc.FFmpegError, match="NVENC"):
        fc.resolve_encoder("h264_nvenc", FF)
    monkeypatch.setattr(fc, "nvenc_available", lambda ff: True)
    assert fc.resolve_encoder("auto", FF) == "h264_nvenc"
    assert fc.resolve_encoder("libx264", FF) == "libx264"
