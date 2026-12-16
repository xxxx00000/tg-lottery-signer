import json
import urllib.error
import urllib.request

import pytest
from click.testing import CliRunner

from tg_signer.cli import tg_signer as cli_app
from tg_signer.gui import GuiService, LocalGuiServer
from tg_signer.gui.service import get_task_templates


def _http_json(url: str, *, method: str = "GET", body=None, headers=None):
    data = None
    req_headers = {"Content-Type": "application/json", **(headers or {})}
    if body is not None:
        data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            return resp.status, json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read().decode("utf-8"))


def test_gui_service_crud_all_three_kinds(tmp_path):
    svc = GuiService(project_dir=tmp_path, workdir=".signer", session_dir=".")
    templates = get_task_templates()

    # 1. automation
    auto_saved = svc.save_task(
        "automation", "my_task", templates["timed_button_automation"]["config"]
    )
    assert auto_saved["name"] == "my_task"
    assert auto_saved["config"]["poll_interval_seconds"] == 3.0

    # 2. signer
    sign_saved = svc.save_task(
        "signer", "morning_sign", templates["daily_signer"]["config"]
    )
    assert sign_saved["name"] == "morning_sign"
    assert sign_saved["config"]["sign_at"] == "0 8 * * *"

    # 3. monitor
    mon_saved = svc.save_task(
        "monitor", "alert_watch", templates["basic_monitor"]["config"]
    )
    assert mon_saved["name"] == "alert_watch"

    all_tasks = svc.list_tasks()
    assert len(all_tasks) == 3
    assert {(t["kind"], t["name"]) for t in all_tasks} == {
        ("automation", "my_task"),
        ("signer", "morning_sign"),
        ("monitor", "alert_watch"),
    }

    loaded = svc.get_task("automation", "my_task")
    assert loaded["config"]["timezone"] == "Asia/Shanghai"

    # 非法时间窗口应触发校验失败
    with pytest.raises(ValueError, match="配置校验失败"):
        svc.save_task(
            "automation",
            "bad_win",
            {"active_windows": ["99:00-99:99"], "rules": []},
        )

    # 删除验证
    assert svc.delete_task("monitor", "alert_watch")["deleted"] is True
    assert len(svc.list_tasks("monitor")) == 0


def test_gui_service_rejects_path_traversal_and_invalid_inputs(tmp_path):
    svc = GuiService(project_dir=tmp_path, workdir=".signer", session_dir=".")
    with pytest.raises(ValueError):
        svc.save_task("automation", "../escape", {"rules": []})
    with pytest.raises(ValueError):
        svc.save_task("automation", "a/b", {"rules": []})
    with pytest.raises(ValueError):
        svc.save_task("unknown_kind", "demo", {})
    with pytest.raises(ValueError):
        svc.read_logs("../secret.txt")


def test_gui_http_server_endpoints_and_origin_protection(tmp_path):
    (tmp_path / "logs").mkdir()
    (tmp_path / "logs" / "autostart.log").write_text(
        "[INFO] line1\n[INFO] line2\n", encoding="utf-8"
    )
    svc = GuiService(project_dir=tmp_path, workdir=".signer", session_dir=".")
    server = LocalGuiServer(svc, host="127.0.0.1", port=0)
    url = server.start()
    try:
        # 静态首页可访问，包含浅/深双主题切换且无 UI 装饰 Emoji
        with urllib.request.urlopen(url, timeout=5) as resp:
            assert resp.status == 200
            html = resp.read().decode("utf-8")
            assert "TG Signer" in html
            assert 'localStorage.getItem("app-theme")' in html
            assert '[data-theme="light"]' in html
            assert '[data-theme="dark"]' in html
            assert "applyTheme('light')" in html
            assert "applyTheme('dark')" in html
            assert "applyTheme('system')" in html
            for emoji in ("✅", "❌", "⚠️", "✨", "📊", "⚙️", "🎁", "🎟"):
                assert emoji not in html

        # 模板与总览
        code, tpl_res = _http_json(url + "api/templates")
        assert code == 200 and tpl_res["ok"] is True
        assert "timed_button_automation" in tpl_res["data"]

        code, ov_res = _http_json(url + "api/overview")
        assert code == 200 and ov_res["ok"] is True
        assert ov_res["data"]["task_counts"] == {
            "automation": 0,
            "signer": 0,
            "monitor": 0,
        }

        # 创建任务 & 校验 & 读取 & 删除
        auto_cfg = tpl_res["data"]["timed_button_automation"]["config"]
        code, val_res = _http_json(
            url + "api/tasks/automation/check/validate",
            method="POST",
            body={"config": auto_cfg},
        )
        assert code == 200 and val_res["data"]["valid"] is True

        code, save_res = _http_json(
            url + "api/tasks/automation/demo_task",
            method="POST",
            body={"config": auto_cfg},
        )
        assert code == 200 and save_res["data"]["name"] == "demo_task"

        code, list_res = _http_json(url + "api/tasks?kind=automation")
        assert code == 200 and len(list_res["data"]) == 1

        # 代理保存与清除
        code, proxy_res = _http_json(
            url + "api/proxy",
            method="POST",
            body={"source": "socks5://127.0.0.1:7890", "test": False},
        )
        assert code == 200 and proxy_res["data"]["configured"] is True

        code, clr_res = _http_json(url + "api/proxy", method="DELETE")
        assert code == 200 and clr_res["data"]["configured"] is False

        # 日志读取
        code, log_res = _http_json(url + "api/logs?file=autostart.log&lines=50")
        assert code == 200 and "line2" in log_res["data"]["content"]

        # 跨站 Origin 应被拒绝 (403)
        code, bad_origin = _http_json(
            url + "api/tasks/automation/demo_task",
            method="DELETE",
            headers={"Origin": "https://evil.example.com"},
        )
        assert code == 403 and bad_origin["ok"] is False

        # 本机 Origin 允许删除
        code, del_res = _http_json(
            url + "api/tasks/automation/demo_task",
            method="DELETE",
            headers={"Origin": url.rstrip("/")},
        )
        assert code == 200 and del_res["data"]["deleted"] is True
    finally:
        server.stop()


def test_gui_cli_help():
    runner = CliRunner()
    res = runner.invoke(cli_app, ["gui", "--help"])
    assert res.exit_code == 0, res.output
    assert "--port" in res.output
    assert "--no-browser" in res.output
