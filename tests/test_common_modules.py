from datetime import datetime, timezone

import pytest

from tg_signer.common.atomic_io import atomic_write_json, atomic_write_text
from tg_signer.common.formatting import SafeFormatDict, render_template
from tg_signer.common.log_reader import read_log_tail, tail_file
from tg_signer.common.time_windows import (
    is_within_time_windows,
    seconds_until_window_change,
    validate_time_windows,
)


def test_atomic_write_text_and_json_roundtrip(tmp_path):
    txt = tmp_path / "sub" / "note.txt"
    atomic_write_text(txt, "hello\nworld\n")
    assert txt.read_text(encoding="utf-8") == "hello\nworld\n"
    assert not list((tmp_path / "sub").glob("*.tmp"))

    js = tmp_path / "sub" / "cfg.json"
    atomic_write_json(js, {"key": "值", "num": 42})
    assert '"key": "值"' in js.read_text(encoding="utf-8")
    assert not list((tmp_path / "sub").glob("*.tmp"))


def test_safe_format_template_preserves_unknown_keys():
    mapping = SafeFormatDict({"name": "Alice"})
    assert "Alice {missing}".format_map(mapping) == "Alice {missing}"
    assert render_template("{name} #{id} {missing}", {"name": "Bob", "id": 7}) == (
        "Bob #7 {missing}"
    )


def test_time_windows_validation_and_cross_midnight():
    assert validate_time_windows(["9:05-9:15", "23:50-00:10"]) == [
        "09:05-09:15",
        "23:50-00:10",
    ]
    with pytest.raises(ValueError):
        validate_time_windows(["25:00-26:00"])

    tz = timezone.utc
    inside = datetime(2027, 1, 2, 23, 55, 0, tzinfo=tz)
    outside = datetime(2027, 1, 2, 0, 15, 0, tzinfo=tz)
    assert is_within_time_windows(inside, ["23:50-00:10"], "UTC") is True
    assert is_within_time_windows(outside, ["23:50-00:10"], "UTC") is False

    active, wait_s = seconds_until_window_change(inside, ["23:50-00:10"], "UTC")
    assert active is True and wait_s == pytest.approx(15 * 60, abs=1)

    active_full, wait_full = seconds_until_window_change(
        outside, ["08:00-08:00"], "UTC"
    )
    assert active_full is True and wait_full == 86400.0


def test_log_reader_chunks_without_trailing_blank_line(tmp_path):
    log_file = tmp_path / "app.log"
    lines = [f"[INFO] line {i}" for i in range(1, 501)]
    log_file.write_text("\n".join(lines) + "\n", encoding="utf-8")

    tail = tail_file(log_file, limit=5)
    assert tail == [f"[INFO] line {i}" for i in range(496, 501)]

    info = read_log_tail(log_file, lines=3)
    assert info["exists"] is True
    assert info["line_count"] == 3
    assert info["content"] == "\n".join(f"[INFO] line {i}" for i in range(498, 501))

    missing = read_log_tail(tmp_path / "missing.log", lines=10)
    assert missing["exists"] is False
    assert missing["line_count"] == 0
    assert missing["content"] == ""
