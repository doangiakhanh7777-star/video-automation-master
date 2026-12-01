from clipforge.subtitles import Cue, group_words, write_ass, write_srt


def test_group_words_splits_on_punct_and_length():
    words = [(i * 0.3, i * 0.3 + 0.25, w) for i, w in enumerate(
        " Xin chào, các bạn thân mến của mình ơi hôm nay trời đẹp quá.".split())]
    cues = group_words([(s, e, " " + w) for s, e, w in words])
    assert cues[0].text == "Xin chào,"
    assert all(len(c.text.split()) <= 7 for c in cues)
    assert " ".join(c.text for c in cues).split() == [w for _, _, w in words]


def test_write_srt_and_ass(tmp_path):
    cues = [Cue(0.0, 1.5, "Xin chào"), Cue(61.25, 63.0, "Tạm biệt")]
    srt = write_srt(cues, tmp_path / "a.srt").read_text(encoding="utf-8")
    assert "00:00:00,000 --> 00:00:01,500" in srt and "00:01:01,250 --> 00:01:03,000" in srt
    ass = write_ass(cues, tmp_path / "a.ass", 1440, 2560, 64, "bottom").read_text(encoding="utf-8-sig")
    assert "PlayResX: 1440" in ass and "PlayResY: 2560" in ass
    assert "Style: Default,Arial,85," in ass  # 64 * 1440/1080
    assert "Dialogue: 0,0:01:01.25,0:01:03.00,Default,,0,0,0,,Tạm biệt" in ass
