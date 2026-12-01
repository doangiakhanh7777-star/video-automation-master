"""`ClipForge916.exe --selftest <thư_mục> [speech.wav]`: kiểm tra bản đã đóng gói (ffmpeg kèm, encoder,
cắt cảnh, render 9:16, Whisper offline). Ghi kết quả vào <thư_mục>/selftest.json, mã thoát 0 = đạt."""
import json
import traceback
from pathlib import Path

from . import ffmpeg_cmd as fc
from .paths import BUNDLE_DIR, bundled_whisper_model, tool


def run(out_dir: Path, speech: Path | None) -> int:
    from .pipeline import Job, run_job
    from .scenes import SceneParams
    from .settings import Settings
    from .subtitles import transcribe

    out_dir.mkdir(parents=True, exist_ok=True)
    report: dict = {"bundle_dir": str(BUNDLE_DIR)}
    try:
        ffmpeg, ffprobe = tool("ffmpeg"), tool("ffprobe")
        report["ffmpeg"] = str(ffmpeg)
        report["nvenc"] = fc.nvenc_available(ffmpeg)
        src, audio = out_dir / "src.mp4", out_dir / "tone.wav"
        parts = [("testsrc2=s=540x960:r=30", 5), ("color=black:s=540x960:r=30", 2),
                 ("cellauto=s=540x960:r=30:rule=110", 9)]
        args = [a for p, d in parts for a in ("-f", "lavfi", "-t", str(d), "-i", p)]
        chain = "".join(f"[{i}:v]format=yuv420p[v{i}];" for i in range(3)) + "[v0][v1][v2]concat=n=3:v=1:a=0[o]"
        fc.run([str(ffmpeg), "-y", "-loglevel", "error", *args, "-filter_complex", chain, "-map", "[o]",
                "-c:v", "libx264", "-preset", "ultrafast", str(src)])
        fc.run([str(ffmpeg), "-y", "-loglevel", "error", "-f", "lavfi", "-i", "sine=duration=6", str(audio)])
        renders = {}
        for enc in (["h264_nvenc"] if report["nvenc"] else []) + ["libx264"]:
            st = Settings(encoder=enc, output_dir=str(out_dir / enc))
            job = Job(videos=[src], audio_mode="file", audio_path=audio, scene=SceneParams(min_sec=2, max_sec=4),
                      transforms=fc.TransformRanges(flip=True, speed=(1.01, 1.05), zoom=(1.0, 1.05)))
            out = run_job(job, st, lambda p, m: None, lambda lvl, m: None)[0]
            v = next(s for s in fc.probe(ffprobe, out)["streams"] if s["codec_type"] == "video")
            renders[enc] = {"file": str(out), "w": v["width"], "h": v["height"], "dur": fc.duration(ffprobe, out)}
        report["renders"] = renders
        if speech:
            cues = transcribe(speech, bundled_whisper_model(), log=lambda m: None)
            report["whisper_cues"] = [c.text for c in cues]
        report["ok"] = all(r["w"] == 1080 and r["h"] == 1920 for r in renders.values())
    except Exception:
        report["ok"] = False
        report["error"] = traceback.format_exc()
    (out_dir / "selftest.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if report["ok"] else 1
