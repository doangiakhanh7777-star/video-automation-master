import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from pathlib import Path  # noqa: E402

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

from clipforge import ui  # noqa: E402
from clipforge.paths import tool  # noqa: E402
from clipforge.settings import Settings  # noqa: E402
from clipforge.pipeline import Cancelled, Job  # noqa: E402
from clipforge.shuffle import OrderOpts  # noqa: E402
from clipforge.ui import API_PAGE, MainWindow, apply_theme  # noqa: E402

app = QApplication.instance() or QApplication([])
apply_theme(app)


@pytest.fixture
def popups(monkeypatch):
    shown = []
    for kind in ("warning", "information", "critical"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a, k=kind: shown.append((k, a[2])))
    return shown


def wait(pred, timeout=120):
    end = time.time() + timeout
    while not pred():
        app.processEvents()
        if time.time() > end:
            raise TimeoutError
        time.sleep(0.02)


def test_window_builds_job(synthetic_video, tone_audio):
    w = MainWindow()
    w.video_list.add_paths([synthetic_video])
    w.audio_path.setText(str(tone_audio))
    w.count.setValue(3)
    w.res_buttons[2].setChecked(True)
    w.flip.setChecked(True)
    job = w.build_job()
    job.validate()
    assert job.videos == [synthetic_video]
    assert job.count == 3 and job.resolution == (2160, 3840) and job.transforms.flip
    assert job.transforms.speed == (1.01, 1.05) and job.transforms.zoom is None
    assert not w.rb_variant.isEnabled()  # chỉ bật khi dùng giọng AI


def test_video_list_dedup_and_filter(tmp_path):
    w = MainWindow()
    a = tmp_path / "a.mp4"
    w.video_list.add_paths([a, a, tmp_path / "note.txt", tmp_path / "b.MOV"])
    assert [p.name for p in w.video_list.paths()] == ["a.mp4", "b.MOV"]
    assert w.video_count.text() == "2 video"
    w.video_list.clear_all()
    assert w.video_count.text() == "Chưa có video"


def test_tts_mode_shows_scene_card():
    w = MainWindow()
    w.rb_tts.setChecked(True)
    w.count.setValue(2)
    assert not w.script_card.isHidden() and w.file_card.isHidden()
    assert not w.rb_variant.isEnabled() and not w.rb_shared.isEnabled()  # mỗi clip tự có lời theo cảnh
    w.rb_file.setChecked(True)
    assert w.rb_shared.isEnabled() and w.rb_shared.isChecked()


def test_navigation_pages():
    w = MainWindow()
    for i in range(6):
        w.nav.button(i).click()
        assert w.stack.currentIndex() == i
    assert "API" in w.page_title.text()


def test_api_page_saves_settings():
    w = MainWindow()
    w.el_key.setText(" el-123 ")
    w.el_voice.setText("voiceABC")
    w.llm_provider.setCurrentText("openai")
    assert w.llm_url.isEnabled()
    w.llm_key.setText("sk-x")
    w.llm_model.setCurrentText("gpt-4o-mini")
    w.llm_fallback.setCurrentText("gpt-4o")
    w.encoder.setCurrentText("libx264")
    w.btn_save.click()
    s = Settings.load()
    assert (s.elevenlabs_key, s.elevenlabs_voice_id, s.llm_provider, s.llm_key, s.llm_model, s.encoder) == \
        ("el-123", "voiceABC", "openai", "sk-x", "gpt-4o-mini", "libx264")
    assert s.llm_fallback_model == "gpt-4o"
    assert MainWindow().el_key.text() == "el-123"  # mở lại vẫn còn


def test_load_voices_fills_picker(monkeypatch):
    monkeypatch.setattr(ui, "list_voices", lambda key: [("Linh", "v1"), ("Minh", "v2")])
    w = MainWindow()
    w.el_key.setText("k")
    w.load_voices()
    wait(lambda: w.voice_pick.count() == 2)
    assert w.el_voice.text() == "v1" and "✅" in w.el_status.text()
    w.voice_pick.setCurrentIndex(1)
    w._pick_voice(1)
    assert w.el_voice.text() == "v2"


def test_load_models_replaces_deprecated(monkeypatch):
    monkeypatch.setattr(ui, "list_models", lambda cfg: ["gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash"])
    w = MainWindow()
    w.llm_model.setCurrentText("gemini-2.5-flash")
    w.load_models()
    wait(lambda: w.llm_model.count() == 3)
    assert w.llm_model.currentText() == "gemini-3.6-flash"
    assert w.llm_fallback.count() == 4 and w.llm_fallback.currentText() == "gemini-3.5-flash"
    assert "gemini-2.5-flash" in w.llm_status.text() and "✅" in w.llm_status.text()


def test_load_voices_shows_error(monkeypatch):
    def boom(key):
        raise RuntimeError("ElevenLabs: HTTP 401 API key sai")

    monkeypatch.setattr(ui, "list_voices", boom)
    w = MainWindow()
    w.load_voices()
    wait(lambda: "❌" in w.el_status.text())
    assert "401" in w.el_status.text() and w.btn_voices.isEnabled()


def test_start_without_keys_jumps_to_api(synthetic_video, popups):
    w = MainWindow()
    w.video_list.add_paths([synthetic_video])
    w.rb_tts.setChecked(True)
    w.script.setPlainText("Xin chào các bạn")
    w.start()
    assert w.stack.currentIndex() == API_PAGE
    assert popups and "ElevenLabs" in popups[-1][1] and w.worker is None


def test_start_without_videos_jumps_to_page1(popups):
    w = MainWindow()
    w.go(2)
    w.start()
    assert w.stack.currentIndex() == 0 and "video" in popups[-1][1]


def test_full_render_through_ui(synthetic_video, tone_audio, tmp_path, popups):
    """Bấm Bắt đầu trên giao diện → xuất thật 1 video, ffprobe 1080x1920."""
    from clipforge import ffmpeg_cmd as fc

    w = MainWindow()
    w.video_list.add_paths([synthetic_video])
    w.audio_path.setText(str(tone_audio))
    w.min_sec.setValue(2)
    w.max_sec.setValue(5)
    w.out_dir.setText(str(tmp_path / "out"))
    w.start()
    assert not w.btn_start.isEnabled()
    wait(lambda: w.worker is not None and w.worker.isFinished() and w.btn_start.isEnabled(), timeout=300)
    assert popups[-1][0] == "information", popups
    outs = list((tmp_path / "out" / "Chung").glob("*.mp4"))
    assert len(outs) == 1 and w.progress.value() == 1000
    v = next(s for s in fc.probe(tool("ffprobe"), outs[0])["streams"] if s["codec_type"] == "video")
    assert (v["width"], v["height"]) == (1080, 1920)



# ---------- v1.1 ----------
def test_categories_keep_separate_video_lists(monkeypatch, tmp_path):
    w = MainWindow()
    assert w.category() == "Chung" and "Chung" in w.windowTitle()
    a, b = tmp_path / "a.mp4", tmp_path / "b.mp4"
    w.video_list.add_paths([a])
    monkeypatch.setattr(ui.QInputDialog, "getText", lambda *x, **k: ("Bình giữ nhiệt", True))
    w.add_category()
    assert w.category() == "Bình giữ nhiệt" and w.video_list.count() == 0
    w.video_list.add_paths([a, b])  # a nằm ở cả 2 danh mục
    assert "Bình giữ nhiệt" in w.btn_start.text()
    w.cat_box.setCurrentText("Chung")
    assert [p.name for p in w.video_list.paths()] == ["a.mp4"]
    w2 = MainWindow()  # mở lại: nhớ danh mục + danh sách
    w2.cat_box.setCurrentText("Bình giữ nhiệt")
    assert [p.name for p in w2.video_list.paths()] == ["a.mp4", "b.mp4"]
    assert Path(w2._output_dir()).name == "Bình giữ nhiệt"


def test_rename_and_delete_category(monkeypatch, popups):
    w = MainWindow()
    monkeypatch.setattr(ui.QInputDialog, "getText", lambda *x, **k: ("Ly sứ", True))
    w.add_category()
    monkeypatch.setattr(ui.QInputDialog, "getText", lambda *x, **k: ("Chung", True))
    w.rename_category()
    assert "đã tồn tại" in popups[-1][1] and w.category() == "Ly sứ"
    monkeypatch.setattr(ui.QMessageBox, "question", lambda *a: QMessageBox.Yes)
    w.delete_category()
    assert w.category() == "Chung" and "Ly sứ" not in [w.cat_box.itemText(i) for i in range(w.cat_box.count())]


def test_build_job_v11_options(synthetic_video):
    w = MainWindow()
    w.video_list.add_paths([synthetic_video])
    w.rb_tts.setChecked(True)
    w.script.setPlainText("Xin chào")
    w.clip_sec.setValue(45)
    w.min_diff.setValue(75)
    w.chk_spread.setChecked(False)
    job = w.build_job()
    assert job.target_sec == 45.0 and job.category == "Chung"
    assert job.order == OrderOpts(True, 0.75, False)
    w.chk_shuffle.setChecked(False)
    assert not w.min_diff.isEnabled() and not w.build_job().order.shuffle
    w.rb_file.setChecked(True)
    assert w.build_job().target_sec is None


def test_api_page_saves_voice_options():
    w = MainWindow()
    w.voice_speed.setValue(1.1)
    w.filler_level.setCurrentText("Vừa")
    w.filler_words.setPlainText("đèo mẹ\n\n  trời quơi  \n")
    w.chk_review.setChecked(True)
    w.min_diff.setValue(80)
    w.btn_save.click()
    s = Settings.load()
    assert (s.voice_speed, s.filler_level, s.filler_words, s.review_scripts, s.min_order_diff) == \
        (1.1, "Vừa", ["đèo mẹ", "trời quơi"], True, 0.8)


def test_tts_needs_llm_key(synthetic_video, popups):
    s = Settings(elevenlabs_key="k", elevenlabs_voice_id="v")
    s.save()
    w = MainWindow()
    w.video_list.add_paths([synthetic_video])
    w.rb_tts.setChecked(True)
    w.script.setPlainText("Xin chào")
    w.chk_emph.setChecked(False)
    w.start()
    assert w.stack.currentIndex() == API_PAGE and "LLM" in popups[-1][1]


def test_review_dialog_edits(monkeypatch):
    d = ui.ReviewDialog(["Câu một. Câu hai.", "Bản hai."], 2.0)
    d.edits[0].setPlainText("Câu đã sửa. ")
    assert d.texts() == ["Câu đã sửa.", "Bản hai."]


def test_worker_review_bridge(monkeypatch):
    w = MainWindow()
    worker = ui.Worker(Job(videos=[]), w.settings)
    w.worker = worker
    monkeypatch.setattr(ui.ReviewDialog, "exec", lambda self: QDialog.Accepted)
    worker.review_request.connect(w._on_review)
    assert worker.review(["A"]) == ["A"]
    monkeypatch.setattr(ui.ReviewDialog, "exec", lambda self: QDialog.Rejected)
    with pytest.raises(Cancelled):
        worker.review(["A"])


def test_similar_page_analyze_and_start(monkeypatch, synthetic_video, tmp_path, popups):
    m = {"category": "Bình", "scenes": [[0, 0.0, 3.0, 3.0, 0]], "duration": 9.0, "audio_mode": "file",
         "audio_path": str(tmp_path / "mat.wav"), "script": None, "videos": [str(synthetic_video)]}
    monkeypatch.setattr(ui, "identify", lambda path, cache, fp: (m, "phash"))
    w = MainWindow()
    w.go(4)
    w.sim_path.setText(f"file:///{synthetic_video.as_posix()}")
    w.analyze_similar()
    wait(lambda: w.btn_sim_analyze.isEnabled())
    assert "vân tay hình" in w.sim_info.text() and w.btn_sim_start.isEnabled() and not w.sim_script.isEnabled()
    w.start_similar()  # file âm thanh gốc đã mất → báo rõ
    assert "mat.wav" in popups[-1][1] and w.worker is None


def test_similar_page_not_clipforge(monkeypatch, synthetic_video):
    monkeypatch.setattr(ui, "identify", lambda path, cache, fp: None)
    w = MainWindow()
    w.sim_path.setText(str(synthetic_video))
    w.analyze_similar()
    wait(lambda: w.btn_sim_analyze.isEnabled())
    assert "không do ClipForge" in w.sim_info.text() and not w.btn_whisper_script.isHidden()
    assert not w.btn_sim_start.isEnabled()



# ---------- đổi nhà cung cấp LLM (v1.1.1) ----------
def test_switch_provider_resets_models():
    w = MainWindow()
    w.llm_provider.setCurrentText("openai")
    assert (w.llm_model.currentText(), w.llm_fallback.currentText()) == ("gpt-4o-mini", "gpt-4.1-mini")
    w.llm_provider.setCurrentText("gemini")
    assert (w.llm_model.currentText(), w.llm_fallback.currentText()) == ("gemini-3.6-flash", "gemini-3.5-flash")


def test_load_models_openai_picks_default_not_first(monkeypatch):
    monkeypatch.setattr(ui, "list_models", lambda cfg: ["o3", "gpt-4o-mini", "gpt-4.1-mini"])
    w = MainWindow()
    w.llm_provider.setCurrentText("openai")
    w.llm_model.setCurrentText("whisper-1")
    w.llm_fallback.setCurrentText("gemini-3.5-flash")
    w.load_models()
    wait(lambda: w.llm_model.count() == 3)
    assert w.llm_model.currentText() == "gpt-4o-mini" and w.llm_fallback.currentText() == "gpt-4.1-mini"


def test_precheck_blocks_gemini_model_with_openai(synthetic_video, popups):
    Settings(elevenlabs_key="k", elevenlabs_voice_id="v", llm_provider="openai", llm_key="sk-x",
             llm_model="gpt-4o-mini", llm_fallback_model="gemini-3.5-flash").save()
    w = MainWindow()
    w.video_list.add_paths([synthetic_video])
    w.rb_tts.setChecked(True)
    w.script.setPlainText("Xin chào")
    w.start()
    assert w.stack.currentIndex() == API_PAGE and "gemini-3.5-flash" in popups[-1][1] and w.worker is None


# ---------- v1.2: thẻ sản phẩm, phong cách, nhạc nền, hàng đợi ----------
def test_product_info_saved_per_category(monkeypatch):
    w = MainWindow()
    w.info_topic.setText("Bình giữ nhiệt")
    w.info_facts.setPlainText("700ml\ninox 316")
    monkeypatch.setattr(ui.QInputDialog, "getText", lambda *x, **k: ("Xe máy", True))
    w.add_category()
    assert w.info_topic.text() == "" and w.info_facts.toPlainText() == ""
    w.info_topic.setText("Xe máy X")
    w.cat_box.setCurrentText("Chung")
    assert w.info_topic.text() == "Bình giữ nhiệt" and w.info_facts.toPlainText() == "700ml\ninox 316"
    w.cat_box.setCurrentText("Xe máy")
    assert w.info_topic.text() == "Xe máy X"


def test_styles_checked_and_custom_go_into_job(synthetic_video):
    w = MainWindow()
    w.video_list.add_paths([synthetic_video])
    w.rb_tts.setChecked(True)
    w.info_topic.setText("Bình")
    w.custom_style_box.setPlainText("Bựa Hà Nội: giọng Hà Nội lầy")
    names = [w.style_list.item(i).data(Qt.UserRole) for i in range(w.style_list.count())]
    assert "Bựa Hà Nội" in names and w._checked_styles() == ["Chồng – vợ lầy", "Bạn thân tao – mày"]
    w.style_list.item(names.index("Bựa Hà Nội")).setCheckState(Qt.Checked)
    job = w.build_job()
    assert [s["name"] for s in job.styles] == ["Chồng – vợ lầy", "Bạn thân tao – mày", "Bựa Hà Nội"]
    assert job.info["topic"] == "Bình" and job.hook and job.tiktok_subs and job.target_sec == 30.0
    w.btn_save.click()
    s = Settings.load()
    assert "Bựa Hà Nội" in s.selected_styles and s.custom_styles == ["Bựa Hà Nội: giọng Hà Nội lầy"]


def test_tts_precheck_needs_info_and_style(synthetic_video, popups):
    Settings(elevenlabs_key="k", elevenlabs_voice_id="v", llm_key="x").save()
    w = MainWindow()
    w.video_list.add_paths([synthetic_video])
    w.rb_tts.setChecked(True)
    w.start()
    assert "thông tin sản phẩm" in popups[-1][1]
    w.info_topic.setText("Bình")
    for i in range(w.style_list.count()):
        w.style_list.item(i).setCheckState(Qt.Unchecked)
    w.start()
    assert "phong cách" in popups[-1][1] and w.worker is None


def test_music_in_job(tmp_path, synthetic_video, tone_audio):
    w = MainWindow()
    w.video_list.add_paths([synthetic_video])
    w.audio_path.setText(str(tone_audio))
    w.music_path.setText(str(tone_audio))
    w.music_vol.setValue(25)
    job = w.build_job()
    assert job.music == tone_audio and job.music_volume == 0.25 and not job.hook


def test_queue_runs_all_items(synthetic_video, tone_audio, tmp_path, popups, monkeypatch):
    w = MainWindow()
    w.out_dir.setText(str(tmp_path / "out"))
    w.video_list.add_paths([synthetic_video])
    w.audio_path.setText(str(tone_audio))
    w.min_sec.setValue(2)
    w.max_sec.setValue(5)
    w.add_to_queue()
    monkeypatch.setattr(ui.QInputDialog, "getText", lambda *x, **k: ("Danh mục 2", True))
    w.add_category()
    w.video_list.add_paths([synthetic_video])
    w.add_to_queue()
    assert w.queue_list.count() == 2 and "Danh mục 2" in w.queue_list.item(1).text()
    w.run_queue()
    wait(lambda: not w._queue_running, timeout=400)
    assert popups[-1][0] == "information" and popups[-1][1].count("✅") == 2
    assert len(list((tmp_path / "out" / "Chung").glob("*.mp4"))) == 1
    assert len(list((tmp_path / "out" / "Danh mục 2").glob("*.mp4"))) == 1
