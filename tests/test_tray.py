from tg_signer import autostart
from tg_signer.tray import (
    LotteryTrayController,
    create_tray_icon_image,
    format_tray_tooltip,
)


def test_create_tray_icon_image_states():
    img_mon = create_tray_icon_image("monitoring")
    img_slp = create_tray_icon_image("sleeping")
    img_warn = create_tray_icon_image("waiting_proxy")
    img_fb = create_tray_icon_image("unknown_state")

    assert img_mon.size == (64, 64)
    assert img_mon.mode == "RGBA"
    assert img_slp.size == (64, 64)
    assert img_warn.size == (64, 64)
    assert img_fb.size == (64, 64)

    # 验证不同状态的背景像素颜色确有区分
    assert img_mon.getpixel((10, 10)) != img_slp.getpixel((10, 10))
    assert img_mon.getpixel((10, 10)) != img_warn.getpixel((10, 10))


def test_format_tray_tooltip_truncates_safely():
    short = format_tray_tooltip("monitoring", "09:00-09:15")
    assert "实时监听中" in short
    assert "09:00-09:15" in short

    long_detail = "A" * 200
    clipped = format_tray_tooltip("sleeping", long_detail)
    assert len(clipped) <= 120
    assert clipped.endswith("...")


def test_tray_controller_update_status_without_icon(tmp_path):
    exited = {"flag": False}
    ctrl = LotteryTrayController(
        project_dir=tmp_path,
        workdir=tmp_path / ".signer",
        session_dir=tmp_path,
        on_exit=lambda: exited.__setitem__("flag", True),
    )

    ctrl.update_status("monitoring", "09:00-09:15")
    assert ctrl.state == "monitoring"
    assert "实时监听中" in ctrl.status_summary()
    assert "09:00-09:15" in ctrl.tooltip

    ctrl.request_exit()
    assert exited["flag"] is True


def test_stop_background_process_graceful_via_stop_file(tmp_path, monkeypatch):
    workdir = tmp_path / ".signer"
    autostart.write_pid_file(workdir, "lottery", 77889)

    checks = {"n": 0}
    seen_stop_file = {"ok": False}

    def fake_is_running(pid):
        assert pid == 77889
        checks["n"] += 1
        if checks["n"] == 1:
            return True
        seen_stop_file["ok"] = autostart.stop_file_path(workdir, "lottery").is_file()
        return False

    taskkill_called = {"flag": False}
    monkeypatch.setattr(autostart, "is_pid_running", fake_is_running)
    monkeypatch.setattr(
        autostart.subprocess,
        "run",
        lambda *args, **kwargs: taskkill_called.__setitem__("flag", True),
    )

    stopped, pid = autostart.stop_background_process(
        workdir, task_name="lottery", graceful_timeout=1.0
    )
    assert stopped is True
    assert pid == 77889
    assert seen_stop_file["ok"] is True
    assert taskkill_called["flag"] is False
    assert not autostart.stop_file_path(workdir, "lottery").exists()
    assert not autostart.pid_file_path(workdir, "lottery").exists()
