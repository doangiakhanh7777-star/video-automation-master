"""Điều phối 1 job: phân tích cảnh → âm thanh/kịch bản → xáo trộn → render → kiểm tra ffprobe → ghi sổ nhận diện."""
import hashlib
import json
import random
import shutil
import threading
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import __version__
from . import ffmpeg_cmd as fc
from .db import Cache
from .ident import TAG, phash_video, sha1_file
from .llm import LLMConfig, count_fillers, emphasize, fit_length, insert_fillers, make_variants
from .paths import bundled_whisper_model, data_dir, tool
from .scenes import Scene, SceneParams, analyze
from .settings import Settings
from .scenescript import (Shot, describe_frames, insert_fillers_lines, line_words, script_similarity, shorten_lines,
                          word_budget, write_scene_script)
from .shuffle import Clip, OrderOpts, plan_similar, plan_videos
from .subtitles import cues_from_lines, transcribe, write_ass, write_srt
from .textsim import words
from .tts import TAG_RE, ElevenLabsTTS, TTSError, credit_cost, credits_left, plain_text, speed_via_api, to_provider_markup

Progress = Callable[[float, str], None]
Log = Callable[[str, str], None]
Review = Callable[[list[str]], list[str]]
WORD_BUDGET = 0.87  # chừa ~13% cho tag cảm xúc / từ đệm chèn thêm
LENGTH_TOLERANCE = 0.10


class Cancelled(RuntimeError):
    pass


@dataclass
class Similar:
    """Làm thêm clip giống video gốc (manifest đọc từ video do app làm)."""
    manifest: dict
    visual: float = 0.7  # độ giống hình 0..1
    script: float = 0.7  # độ giống kịch bản 0..1


@dataclass
class Job:
    videos: list[Path]
    count: int = 1
    audio_mode: str = "file"  # file | video | tts
    audio_path: Path | None = None  # file audio hoặc video có tiếng
    script: str = ""
    script_mode: str = "shared"  # shared | variants
    emphasize: bool = True
    subtitles: bool = False
    resolution: tuple[int, int] = (1080, 1920)
    scene: SceneParams = field(default_factory=SceneParams)
    transforms: fc.TransformRanges = field(default_factory=fc.TransformRanges)
    order: OrderOpts = field(default_factory=OrderOpts)
    target_sec: float | None = None  # Giọng AI: viết kịch bản vừa thời lượng này
    category: str = ""
    similar: Similar | None = None
    fixed_transform: fc.Transform | None = None  # clip tương tự: giữ biến đổi của video gốc
    voice_speed: float | None = None  # None = theo Cài đặt
    styles: list[dict] = field(default_factory=list)  # phong cách kịch bản, xoay vòng giữa các clip
    info: dict = field(default_factory=dict)  # thẻ sản phẩm / chủ đề: topic, facts, cta
    hook: bool = False  # chữ hook to đầu video (Giọng AI theo cảnh)
    tiktok_subs: bool = False  # phụ đề kiểu TikTok tô màu từng chữ
    music: Path | None = None  # nhạc nền, tự vặn nhỏ khi có giọng
    music_volume: float = 0.2
    seed: int | None = None

    def validate(self) -> None:
        if not self.videos:
            raise ValueError("Chưa chọn video nguồn.")
        if missing := [str(p) for p in self.videos if not p.is_file()]:
            raise FileNotFoundError(f"Không tìm thấy video nguồn: {', '.join(missing)}")
        if self.count < 1:
            raise ValueError("Số video xuất phải ≥ 1.")
        if self.audio_mode in ("file", "video") and not (self.audio_path and self.audio_path.is_file()):
            raise ValueError("Chưa chọn file âm thanh / video lấy tiếng hợp lệ.")
        if self.audio_mode == "tts" and not (self.script.strip() or self.similar or
                                             any(str(v).strip() for v in self.info.values())):
            raise ValueError("Giọng AI cần thông tin sản phẩm / chủ đề hoặc kịch bản gốc.")
        if self.audio_mode == "tts" and not self.similar and self.target_sec is None:
            raise ValueError("Giọng AI theo cảnh cần chọn thời lượng clip.")
        if self.music is not None and not self.music.is_file():
            raise FileNotFoundError(f"Không tìm thấy file nhạc nền: {self.music}")
        if self.target_sec is not None and not 5 <= self.target_sec <= 180:
            raise ValueError(f"Thời lượng clip {self.target_sec}s phải trong 5–180 giây.")
        w, h = self.resolution
        if w * 16 != h * 9 or w < 1080:
            raise ValueError(f"Độ phân giải {w}x{h} phải là 9:16 và ≥ 1080p.")


def run_job(job: Job, st: Settings, progress: Progress, log: Log, cancel: threading.Event | None = None,
            review: Review | None = None) -> list[Path]:
    cancel = cancel or threading.Event()

    def check():
        if cancel.is_set():
            raise Cancelled("Đã hủy theo yêu cầu.")

    job.validate()
    ffmpeg, ffprobe = tool("ffmpeg"), tool("ffprobe")
    encoder = fc.resolve_encoder(st.encoder, ffmpeg)
    log("INFO", f"Encoder: {encoder} | {job.resolution[0]}x{job.resolution[1]} | {job.count} video"
                f"{f' | danh mục: {job.category}' if job.category else ''}")
    out_dir = Path(st.output_dir) / job.category if job.category else Path(st.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    job_id = f"{time.strftime('%Y%m%d_%H%M%S')}_{random.getrandbits(16):04x}"
    work = data_dir() / "tmp" / f"job_{job_id}"
    work.mkdir(parents=True, exist_ok=True)
    rng = random.Random(job.seed)
    cache = Cache()
    say = lambda msg: log("INFO", msg)  # noqa: E731

    try:
        # 1. Phân tích cảnh (có cache SQLite)
        scenes: list[Scene] = []
        for i, v in enumerate(job.videos):
            check()
            progress(25 * i / len(job.videos), f"Phân tích cảnh: {v.name}")
            scenes += analyze(v, job.scene, cache, log=say)
        say(f"Tổng {len(scenes)} cảnh hợp lệ, {sum(s.duration for s in scenes):.1f}s")

        # 2–4. Âm thanh + kịch bản + xáo trộn (+ phụ đề) cho từng clip
        transforms = ([job.fixed_transform] * job.count if job.fixed_transform
                      else [job.transforms.sample(rng) for _ in range(job.count)])
        progress(25, "Chuẩn bị âm thanh / kịch bản")
        videos = []  # (clips, audio, transform, script, cues, hook)
        if job.audio_mode == "tts" and not job.similar:
            # Giọng AI theo cảnh: dựng cảnh trước → AI xem hình → mỗi cảnh 1 câu → cảnh dài đúng bằng câu
            for sp, t in zip(scene_mode(job, st, scenes, transforms, ffmpeg, ffprobe, work, cache, rng, say, log,
                                        check, review), transforms):
                for w in sp.warnings:
                    log("WARN", w)
                cues = cues_from_lines([plain_text(x) for x in sp.lines], sp.durations) if job.subtitles else None
                videos.append((sp.clips, sp.audio, t, "\n".join(sp.lines), cues, sp.hook))
        else:
            audios, scripts = prepare_audio(job, st, ffmpeg, ffprobe, work, say, check, log, review)
            durations = [fc.duration(ffprobe, a) for a in audios]
            say("Độ dài âm thanh: " + ", ".join(f"{d:.1f}s" for d in durations))
            speeds = [t.speed for t in transforms]
            if job.similar:
                ref = manifest_scenes(job.similar.manifest)
                plans = plan_similar(scenes, ref, durations, speeds, job.scene.min_sec, job.similar.visual, rng)
            else:
                plans = plan_videos(scenes, durations, speeds, job.scene.min_sec, rng, job.order)
            for i, p in enumerate(plans):
                if p.similarity is not None:
                    say(f"Video {i + 1}: giống hình video gốc {p.similarity:.0%}")
                elif i and job.order.shuffle:
                    say(f"Video {i + 1}: khác các video trước tối thiểu {p.diff:.0%} về thứ tự cảnh")
                for w in p.warnings:
                    log("WARN", w)
            cues_by_audio = {}
            if job.subtitles:  # mỗi file audio khác nhau chỉ nhận dạng 1 lần
                model_dir = Path(st.whisper_model_dir) if st.whisper_model_dir else bundled_whisper_model()
                for a in dict.fromkeys(audios):
                    check()
                    progress(38, f"Tạo phụ đề (Whisper offline): {a.name}")
                    cues_by_audio[a] = transcribe(a, model_dir, log=say)
            videos = [(p.clips, a, t, s, cues_by_audio.get(a), "")
                      for p, a, t, s in zip(plans, audios, transforms, scripts)]

        # 5. Render
        outputs = []
        total_segments = sum(len(v[0]) for v in videos)
        done = 0
        w, h = job.resolution
        for vi, (clips, audio, t, script, cues, hook) in enumerate(videos):
            vdir = work / f"v{vi + 1:02d}"
            vdir.mkdir()
            say(f"Video {vi + 1}: {len(clips)} cảnh, biến đổi {t}")
            segs = [vdir / f"seg{k:03d}.mp4" for k in range(len(clips))]
            cmds = [fc.segment_cmd(ffmpeg, c.scene.source, c.src_start, c.src_dur, c.out_dur, seg, w, h,
                                   fc.vary(t, c.variant), encoder) for c, seg in zip(clips, segs)]
            with ThreadPoolExecutor(max_workers=3) as pool:
                futures = [pool.submit(fc.run, cmd) for cmd in cmds]
                for f in futures:
                    f.result()  # lỗi segment nào → nổi lên ngay
                    done += 1
                    progress(40 + 55 * done / total_segments, f"Render video {vi + 1}/{job.count}: cảnh {done}")
                    if cancel.is_set():
                        for x in futures:
                            x.cancel()
                        check()
            concat = vdir / "list.txt"
            concat.write_text("".join(f"file '{s.as_posix()}'\n" for s in segs), encoding="utf-8")
            sub_name = None
            if cues or hook:
                write_ass(cues or [], vdir / "subs.ass", w, h, st.sub_font_size, st.sub_position,
                          tiktok=job.tiktok_subs, hook=hook or None)
                sub_name = "subs.ass"
            dur = fc.duration(ffprobe, audio)
            manifest = make_manifest(job, st, job_id, vi + 1, clips, script, audio, t, dur)
            meta = fc.write_ffmetadata(vdir / "meta.txt", {
                "comment": f"{TAG}:{job_id}:{vi + 1}",
                "description": json.dumps(manifest, ensure_ascii=False, separators=(",", ":"))})
            out = out_dir / f"ClipForge_{job_id}_{vi + 1:02d}.mp4"
            progress(40 + 55 * done / total_segments, f"Ghép & xuất video {vi + 1}/{job.count}")
            fc.run(fc.final_cmd(ffmpeg, concat, audio, out, encoder, sub_name, meta, job.music, job.music_volume),
                   cwd=vdir)
            if cues:
                write_srt(cues, out.with_suffix(".srt"))
            info = fc.verify_output(ffprobe, out, w, h)
            cache.add_output(job.category, out, sha1_file(out), job_id, vi + 1, manifest, phash_video(out))
            say(f"✔ {out.name}: {w}x{h}, {float(info['format']['duration']):.1f}s")
            outputs.append(out)
        progress(100, "Hoàn tất")
        try:
            shutil.rmtree(work)
        except OSError as e:
            log("WARN", f"Không xóa được thư mục tạm {work}: {e}")
        return outputs
    except BaseException:
        log("ERROR", f"Giữ thư mục tạm để kiểm tra: {work}")
        raise
    finally:
        cache.close()


def make_manifest(job: Job, st: Settings, job_id: str, clip_no: int, clips, script: str | None, audio: Path,
                  t: fc.Transform, dur: float) -> dict:
    videos = [str(p) for p in job.videos]
    return {
        "app": TAG, "version": __version__, "job_id": job_id, "clip": clip_no, "category": job.category,
        "videos": videos, "duration": round(dur, 3),
        "scenes": [[videos.index(str(c.scene.source)), c.scene.start, c.scene.end, round(c.out_dur, 3), c.variant]
                   for c in clips],
        "audio_mode": job.audio_mode, "audio_path": None if job.audio_mode == "tts" else str(audio),
        "script": script, "voice_speed": job.voice_speed or st.voice_speed,
        "transform": asdict(t), "resolution": list(job.resolution), "subtitles": job.subtitles,
        "scene_params": asdict(job.scene),
    }


def manifest_scenes(m: dict) -> list[Scene]:
    return [Scene(Path(m["videos"][vi]), start, end) for vi, start, end, *_ in m["scenes"]]


def similar_job(m: dict, count: int, visual: float, script: float, category: str) -> Job:
    """Job làm thêm clip giống video gốc. Video nguồn đã mất → báo rõ file nào, không tự bịa cảnh."""
    if missing := [p for p in m["videos"] if not Path(p).is_file()]:
        raise FileNotFoundError("Video nguồn của video gốc không còn: " + ", ".join(missing))
    tts = m["audio_mode"] == "tts"
    if not tts and not Path(m["audio_path"] or "\0").is_file():
        raise FileNotFoundError(f"File âm thanh của video gốc không còn: {m['audio_path']}")
    return Job(
        videos=[Path(p) for p in m["videos"]], count=count, audio_mode="tts" if tts else "file",
        audio_path=None if tts else Path(m["audio_path"]), subtitles=m["subtitles"],
        resolution=tuple(m["resolution"]), scene=SceneParams(**m["scene_params"]), category=category,
        similar=Similar(m, visual, script), fixed_transform=fc.Transform(**m["transform"]),
        voice_speed=m.get("voice_speed"),
    )


def prepare_audio(job: Job, st: Settings, ffmpeg: Path, ffprobe: Path, work: Path, say, check, log: Log,
                  review: Review | None = None) -> tuple[list[Path], list[str | None]]:
    """→ (file âm thanh, kịch bản đã đánh dấu) cho từng clip."""
    if job.audio_mode == "file":
        return [job.audio_path] * job.count, [None] * job.count
    if job.audio_mode == "video":
        wav = work / "audio_from_video.wav"
        fc.run(fc.extract_audio_cmd(ffmpeg, job.audio_path, wav))
        say(f"Đã tách âm thanh từ {job.audio_path.name}")
        return [wav] * job.count, [None] * job.count
    if job.audio_mode != "tts":
        raise ValueError(f"Chế độ âm thanh không hợp lệ: {job.audio_mode}")

    cfg = LLMConfig(st.llm_provider, st.llm_key, st.llm_model, st.llm_base_url, st.llm_fallback_model)
    warn = lambda msg: log("WARN", msg)  # noqa: E731  (thử lại / chuyển model dự phòng / lệch thời lượng)
    sim = job.similar
    target = job.target_sec or (sim.manifest["duration"] if sim else None)
    want = round(target * st.words_per_sec * WORD_BUDGET) if target else None

    # a. Kịch bản gốc → vừa thời lượng → biến tấu
    if sim:
        base = plain_text(sim.manifest["script"] or "")
        if not base:
            raise ValueError("Video gốc không dùng giọng AI nên không có kịch bản để biến tấu.")
        say(f"Đang viết {job.count} kịch bản giống bản gốc ~{sim.script:.0%}...")
        scripts = make_variants(cfg, base, job.count, min(sim.script + 0.1, 0.99), log=say,
                                llm_log=warn, target_words=want, low=max(sim.script - 0.1, 0.0))
    else:
        base = job.script.strip()
        if want:
            base = fit_length(cfg, base, target, want, log=warn)
            say(f"Kịch bản viết lại cho {target:.0f}s: {len(words(plain_text(base)))} từ (mục tiêu {want})")
        scripts = [base]
        if job.count > 1 and job.script_mode == "variants":
            say(f"Đang biến tấu kịch bản cho {job.count - 1} clip...")
            scripts += make_variants(cfg, base, job.count - 1, st.similarity_threshold, log=say, llm_log=warn,
                                     target_words=want)

    # b. Nhấn nhá (thư viện tag giọng) + từ đệm
    rng = random.Random(job.seed)
    fillers = st.filler_words if st.filler_level != "Tắt" else []
    marked_all = []
    for i, text in enumerate(scripts):
        check()
        if TAG_RE.search(text):  # người dùng tự gắn tag cảm xúc (1 dấu [pause] lẻ không tính)
            say(f"Kịch bản {i + 1} đã có tag cảm xúc → giữ nguyên, bỏ qua bước AI nhấn nhá")
            marked = text
        elif job.emphasize:
            marked = emphasize(cfg, text, fillers, st.filler_level, log=warn)
        else:
            marked = text
        if fillers:
            if n := count_fillers(marked, fillers):
                say(f"Kịch bản {i + 1}: có {n} từ đệm")
            else:
                marked, n = insert_fillers(marked, fillers, st.filler_level, rng)
                say(f"Kịch bản {i + 1}: chèn {n} từ đệm theo luật (LLM không chèn)")
        marked_all.append(marked)

    # c. Duyệt trước khi đọc (mặc định tắt)
    if review and st.review_scripts:
        marked_all = review(marked_all)

    # d. Đọc giọng, đo độ dài; lệch quá ±10% → chỉnh 1 vòng
    ensure_credits(st, sum(credit_cost(m, st.elevenlabs_model) for m in marked_all),
                   f"cần cho {len(marked_all)} kịch bản", warn)
    speak = make_speaker(st, job.voice_speed or st.voice_speed, ffmpeg, ffprobe, work, check, say)
    files = []
    for i, marked in enumerate(marked_all):
        say(f"Đọc giọng ElevenLabs cho kịch bản {i + 1}/{len(marked_all)}")
        out, dur = speak(marked, f"voice_{i + 1:02d}")
        n_words = len(words(plain_text(marked)))
        if target and abs(dur / target - 1) > LENGTH_TOLERANCE:
            new_n = max(5, round(n_words * target / dur))
            warn(f"Giọng clip {i + 1} dài {dur:.1f}s, lệch {dur / target - 1:+.0%} so với {target:.0f}s "
                 f"→ chỉnh kịch bản còn ~{new_n} từ rồi đọc lại")
            marked = fit_length(cfg, marked, target, new_n, log=warn)
            out, dur = speak(marked, f"voice_{i + 1:02d}b")
            n_words = len(words(plain_text(marked)))
            marked_all[i] = marked
            if abs(dur / target - 1) > LENGTH_TOLERANCE:
                warn(f"Giọng clip {i + 1} vẫn lệch {dur / target - 1:+.0%} ({dur:.1f}s) — giữ bản này, "
                     "video dài theo giọng.")
        if n_words and dur > 0:
            st.words_per_sec = round(n_words / dur, 3)
        files.append(out)
    st.save()  # lưu tốc độ đọc đo được cho lần sau
    if len(files) != job.count:  # dùng chung 1 giọng cho N video
        files, marked_all = files * job.count, marked_all * job.count
    return files, marked_all


CHARS_PER_WORD = 4.5  # tiếng Việt trung bình (kể cả khoảng trắng) — chỉ để ước lượng credit trước khi viết lời


def ensure_credits(st: Settings, need: int, what: str, warn) -> None:
    """Dừng sớm khi ElevenLabs không đủ credit — trước khi tốn tiền LLM / đọc dở dang."""
    left = credits_left(st.elevenlabs_key)
    if left is None:
        warn("Không kiểm được credit ElevenLabs (key thiếu quyền User → Read) → bỏ qua bước kiểm credit.")
    elif left < need:
        raise TTSError(f"Không đủ credit ElevenLabs: còn {left}, {what} {need}. "
                       "Nạp thêm / đổi key, hoặc giảm số video / thời lượng.")


def make_speaker(st: Settings, speed: float, ffmpeg: Path, ffprobe: Path, work: Path, check, say):
    """speak(text, name) → (mp3, giây). Tốc độ: phần ElevenLabs nhận được (v2.5: 0.7–1.2) gửi qua API,
    phần còn lại (v3: toàn bộ; v2.5: > 1.2 hoặc < 0.7) chỉnh bằng FFmpeg atempo — giữ cao độ giọng."""
    if not 0.5 <= speed <= 2.0:
        raise ValueError(f"Tốc độ đọc {speed} ngoài khoảng 0.5–2.0.")
    api = min(max(speed, 0.7), 1.2) if speed_via_api(st.elevenlabs_model) else 1.0
    extra = round(speed / api, 4)
    tts = ElevenLabsTTS(st.elevenlabs_key, st.elevenlabs_voice_id, st.elevenlabs_model, speed=api)
    if speed != 1.0:
        say(f"Tốc độ đọc {speed:g}x = ElevenLabs {api:g}x" + (f" × FFmpeg atempo {extra:g}x" if extra != 1 else ""))

    def speak(text: str, name: str) -> tuple[Path, float]:
        check()
        (work / f"{name}.txt").write_text(text, encoding="utf-8")
        out = tts.synthesize(to_provider_markup(text, st.elevenlabs_model), work / f"{name}.mp3")
        if extra != 1:
            fast = work / f"{name}_x{extra:g}.mp3"
            fc.run(fc.atempo_cmd(ffmpeg, out, fast, extra))
            out = fast
        return out, fc.duration(ffprobe, out)

    return speak


@dataclass
class ShotPlan:
    """Kết quả chế độ Giọng AI theo cảnh cho 1 video."""
    clips: list
    audio: Path
    lines: list[str]
    durations: list[float]
    hook: str
    style: str
    warnings: list[str] = field(default_factory=list)


def scene_key(s: Scene) -> str:
    st = s.source.stat()
    return hashlib.sha1(f"{s.source.resolve()}|{st.st_size}|{st.st_mtime_ns}|{s.start:.3f}|{s.end:.3f}".encode()).hexdigest()


def describe_scenes(scs: list[Scene], cfg: LLMConfig, cache: Cache, ffmpeg: Path, work: Path, say, warn) -> dict:
    """AI xem 1 khung hình giữa mỗi cảnh (có cache SQLite → cảnh đã xem không tốn thêm)."""
    out, todo = {}, []
    for s in dict.fromkeys(scs):
        if (d := cache.get_desc(scene_key(s))) is not None:
            out[s] = d
        else:
            todo.append(s)
    if todo:
        frames = []
        for k, s in enumerate(todo):
            jpg = work / f"frame_{k:03d}.jpg"
            fc.run(fc.keyframe_cmd(ffmpeg, s.source, (s.start + s.end) / 2, jpg))
            frames.append(jpg.read_bytes())
        say(f"AI đang xem {len(todo)} cảnh mới ({len(out)} cảnh đã xem trước đó)")
        for s, d in zip(todo, describe_frames(cfg, frames, log=warn), strict=True):
            cache.put_desc(scene_key(s), d)
            out[s] = d
    return out


def allocate(plan_clips: list, durations: list[float], scenes: list[Scene], speed: float,
             rng: random.Random) -> tuple[list[Clip], int]:
    """Cảnh i dài đúng bằng câu i. Câu dài hơn cảnh → ghép thêm cảnh phụ (ít dùng nhất, không liền nhau)."""
    out, used, extra = [], Counter(c.scene for c in plan_clips), 0
    for c, d in zip(plan_clips, durations, strict=True):
        s, rem = c.scene, d
        while rem > 0.04:
            take = min(rem, s.duration / speed)
            var = c.variant if s == c.scene else used[s]
            src = take * speed
            start = s.end - src if var % 2 and s.duration > src + 1e-6 else s.start
            out.append(Clip(s, start, src, take, var))
            rem -= take
            if rem > 0.04:
                prev = s
                s = min((x for x in scenes if x != prev), default=prev, key=lambda x: (used[x], rng.random()))
                used[s] += 1
                extra += 1
    return out, extra


def scene_mode(job: Job, st: Settings, scenes: list[Scene], transforms: list, ffmpeg: Path, ffprobe: Path,
               work: Path, cache: Cache, rng: random.Random, say, log: Log, check,
               review: Review | None = None) -> list[ShotPlan]:
    cfg = LLMConfig(st.llm_provider, st.llm_key, st.llm_model, st.llm_base_url, st.llm_fallback_model)
    warn = lambda msg: log("WARN", msg)  # noqa: E731
    if not job.styles:
        raise ValueError("Chưa chọn phong cách kịch bản nào.")
    plans = plan_videos(scenes, [job.target_sec] * job.count, [t.speed for t in transforms], job.scene.min_sec, rng,
                        job.order)
    for p in plans:
        for w in p.warnings:
            warn(w)
    rate = credit_cost("x" * 100, st.elevenlabs_model) / 100
    ensure_credits(st, round(job.target_sec * job.count * st.words_per_sec * CHARS_PER_WORD * rate * 0.5),
                   "cần ít nhất khoảng", warn)
    descs = describe_scenes([c.scene for p in plans for c in p.clips], cfg, cache, ffmpeg, work, say, warn)
    fillers = st.filler_words if st.filler_level != "Tắt" else []
    speak = make_speaker(st, job.voice_speed or st.voice_speed, ffmpeg, ffprobe, work, check, say)
    results, done_lines = [], []
    for vi, (p, t) in enumerate(zip(plans, transforms)):
        check()
        style = job.styles[vi % len(job.styles)]
        shots = [Shot(c.out_dur, descs[c.scene]) for c in p.clips]
        best, recent = None, [" / ".join(x) for x in done_lines[-3:]]
        for attempt in range(2):  # khác các clip trước (ngưỡng "Độ giống tối đa")
            hook, lines = write_scene_script(cfg, shots, job.info, job.script, style, fillers, st.filler_level,
                                             st.words_per_sec, avoid=recent, log=warn, tags=job.emphasize)
            sim = script_similarity(lines, done_lines)
            if best is None or sim < best[0]:
                best = (sim, hook, lines)
            if sim < st.similarity_threshold:
                break
        sim, hook, lines = best
        if sim >= st.similarity_threshold:
            warn(f"Video {vi + 1}: lời giống clip trước {sim:.0%} (giới hạn {st.similarity_threshold:.0%}) → dùng bản khác nhất.")
        if fillers:
            lines, n = insert_fillers_lines(lines, fillers, st.filler_level, rng)
            if n:
                say(f"Video {vi + 1}: chèn {n} từ đệm theo luật (AI không chèn)")
        say(f"Video {vi + 1} · {style['name']}: {len(lines)} câu cho {len(lines)} cảnh. Hook: {hook}")
        results.append([p, t, style, hook, lines])
        done_lines.append(lines)

    if review and st.review_scripts:  # duyệt (mặc định tắt): mỗi dòng = 1 cảnh
        edited = review(["\n".join(r[4]) for r in results])
        for vi, (r, text) in enumerate(zip(results, edited, strict=True)):
            new = [x.strip() for x in text.splitlines() if x.strip()]
            if len(new) != len(r[4]):
                raise ValueError(f"Duyệt kịch bản: clip {vi + 1} phải giữ đúng {len(r[4])} dòng (mỗi dòng 1 cảnh).")
            r[4] = new

    ensure_credits(st, sum(credit_cost(x, st.elevenlabs_model) for r in results for x in r[4]),
                   f"cần cho {len(results)} video", warn)
    cta = (job.info.get("cta") or "").strip()
    out = []
    for vi, (p, t, style, hook, lines) in enumerate(results):
        say(f"Đọc giọng video {vi + 1}/{len(results)}: {len(lines)} câu")
        parts = [speak(ln, f"v{vi + 1:02d}_line{k:02d}") for k, ln in enumerate(lines)]
        limits = [c.scene.duration / t.speed for c in p.clips]
        over = [k for k, ((_, d), lim) in enumerate(zip(parts, limits)) if d > lim * 1.25 and d - lim > 0.8
                and not (cta and k == len(lines) - 1)]  # câu cuối chứa lời kêu gọi nguyên văn: không rút gọn
        if over:  # câu dài quá cảnh nhiều → AI rút gọn rồi đọc lại (ưu tiên lời ngắn, bắt tai)
            warn(f"Video {vi + 1}: {len(over)} câu dài hơn cảnh → rút gọn rồi đọc lại")
            short = shorten_lines(cfg, [lines[k] for k in over],
                                  [word_budget(limits[k], st.words_per_sec) for k in over], log=warn)
            for k, ln in zip(over, short):
                lines[k] = ln
                parts[k] = speak(ln, f"v{vi + 1:02d}_line{k:02d}b")
        durs = [d for _, d in parts]
        n_words = sum(line_words(x) for x in lines)
        if n_words and sum(durs) > 0:
            st.words_per_sec = round(n_words / sum(durs), 3)
        voice = work / f"voice_{vi + 1:02d}.wav"
        fc.run(fc.concat_audio_cmd(ffmpeg, [a for a, _ in parts], voice))
        clips, extra = allocate(p.clips, durs, scenes, t.speed, rng)
        sp = ShotPlan(clips, voice, lines, durs, hook if job.hook else "", style["name"])
        if extra:
            sp.warnings.append(f"Video {vi + 1}: {extra} câu dài hơn cảnh → ghép thêm cảnh phụ cho khớp giọng.")
        out.append(sp)
    st.save()  # lưu tốc độ đọc đo được
    return out
