import subprocess
from pathlib import Path

import pytest

from clipforge.paths import tool


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("CLIPFORGE_DATA_DIR", str(tmp_path / "appdata"))


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    monkeypatch.setattr("clipforge.net.time.sleep", lambda s: None)


@pytest.fixture(autouse=True)
def plenty_credits(monkeypatch):
    """Không gọi ElevenLabs thật để hỏi credit; test riêng tự đặt lại."""
    monkeypatch.setattr("clipforge.pipeline.credits_left", lambda key: 10**9)


def ffmpeg(*args: str) -> None:
    subprocess.run([str(tool("ffmpeg")), "-y", "-hide_banner", "-loglevel", "error", *args], check=True)


@pytest.fixture(scope="session")
def synthetic_video(tmp_path_factory) -> Path:
    """Video 9:16 gồm: cảnh tốt 4s | đen 3s | mờ 3s | tĩnh 3s | cảnh tốt dài 12s | cảnh tốt ngắn 1s."""
    out = tmp_path_factory.mktemp("media") / "source_9x16.mp4"
    size = "540x960"
    parts = [
        (f"testsrc2=s={size}:r=30", 4),
        (f"color=black:s={size}:r=30", 3),
        (f"testsrc2=s={size}:r=30,boxblur=25:5", 3),
        (f"smptebars=s={size}:r=30", 3),
        (f"cellauto=s={size}:r=30:rule=110", 12),
        (f"testsrc2=s={size}:r=30,hue=h=180", 1),
    ]
    args = []
    for p, d in parts:
        args += ["-f", "lavfi", "-t", str(d), "-i", p]
    chain = "".join(f"[{i}:v]format=yuv420p,setsar=1[v{i}];" for i in range(len(parts)))
    chain += "".join(f"[v{i}]" for i in range(len(parts))) + f"concat=n={len(parts)}:v=1:a=0[out]"
    ffmpeg(*args, "-filter_complex", chain, "-map", "[out]", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "18",
           str(out))
    return out


@pytest.fixture(scope="session")
def tone_audio(tmp_path_factory) -> Path:
    out = tmp_path_factory.mktemp("audio") / "tone.mp3"
    ffmpeg("-f", "lavfi", "-i", "sine=frequency=440:duration=9", "-c:a", "libmp3lame", "-b:a", "128k", str(out))
    return out
