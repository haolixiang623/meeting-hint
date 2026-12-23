from meeting_hint.segmenter import Segmenter


def test_flush_interval():
    seg = Segmenter(interval_sec=2.0)
    seg.append("甲")
    assert seg.should_flush() is False
    seg._last_flush -= 3
    assert seg.should_flush() is True
    out = seg.flush()
    assert out is not None
    assert out.seq == 1
    assert out.text == "甲"


def test_pause_blocks_append_and_flush():
    seg = Segmenter(interval_sec=0.01)
    seg.append("一")
    seg.pause()
    seg.append("二")  # ignored while paused
    assert seg.pending_text() == "一"
    assert seg.should_flush() is False
    assert seg.flush() is None  # non-final flush blocked while paused
    seg.resume()
    seg.append("三")
    seg._last_flush -= 1
    out = seg.flush(is_final=True)
    assert out is not None
    assert "一" in out.text and "三" in out.text
    assert out.is_final is True


def test_empty_final():
    seg = Segmenter(interval_sec=1)
    assert seg.flush(is_final=True) is None
