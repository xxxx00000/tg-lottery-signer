from pathlib import Path
from click.testing import CliRunner

from tg_signer import autostart
from tg_signer.cli import tg_signer as cli_app
from tg_signer.proxy_import import save_proxy_config


class FakeRegKey:
    def __init__(self, store: dict[str, str]):
        self.store = store

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


class FakeWinReg:
    HKEY_CURRENT_USER = object()
    KEY_SET_VALUE = 1
    KEY_READ = 2
    REG_SZ = 1

    def __init__(self):
        self.values: dict[str, str] = {}

    def CreateKeyEx(self, root, path, reserved, access):
        return FakeRegKey(self.values)

    def OpenKey(self, root, path, reserved, access):
        return FakeRegKey(self.values)

    def SetValueEx(self, key, name, reserved, typ, value):
        key.store[name] = value

    def QueryValueEx(self, key, name):
        if name not in key.store:
            raise FileNotFoundError(name)
        return key.store[name], self.REG_SZ

    def DeleteValue(self, key, name):
        if name not in key.store:
            raise FileNotFoundError(name)
        del key.store[name]


def test_resolve_pythonw_and_build_command(tmp_path):
    scripts = tmp_path / "Scripts"
    scripts.mkdir()
    py = scripts / "python.exe"
    pyw = scripts / "pythonw.exe"
    py.write_text("", encoding="utf-8")
    pyw.write_text("", encoding="utf-8")

    assert autostart.resolve_pythonw(str(py)) == pyw

    cmd = autostart.build_autostart_command(
        project_dir=tmp_path,
        task_name="lottery",
        workdir=".signer",
        session_dir=".",
        account="my_account",
        proxy_wait=120,
        python_executable=str(py),
    )
    assert "pythonw.exe" in cmd
    assert "-m tg_signer.autostart" in cmd
    assert "--task lottery" in cmd
    assert "--proxy-wait 120" in cmd


def test_windows_registry_enable_query_disable(monkeypatch):
    fake_reg = FakeWinReg()
    monkeypatch.setattr(autostart, "_get_winreg", lambda: fake_reg)

    assert autostart.get_windows_autostart_command("MyTest") is None
    autostart.enable_windows_autostart('"C:\\py\\pythonw.exe" -m tg_signer.autostart', name="MyTest")
    assert (
        autostart.get_windows_autostart_command("MyTest")
        == '"C:\\py\\pythonw.exe" -m tg_signer.autostart'
    )
    assert autostart.disable_windows_autostart("MyTest") is True
    assert autostart.disable_windows_autostart("MyTest") is False
    assert autostart.get_windows_autostart_command("MyTest") is None


def test_wait_for_proxy_ready(tmp_path, monkeypatch):
    # 未配置代理时应立即返回 True
    assert autostart.wait_for_proxy_ready(tmp_path, timeout_seconds=1) is True

    save_proxy_config(
        tmp_path,
        {"scheme": "socks5", "hostname": "127.0.0.1", "port": 7890},
    )
    attempts = {"count": 0}

    def fake_test_conn(proxy, timeout=2.0):
        attempts["count"] += 1
        if attempts["count"] < 3:
            return False, 1.0, "refused"
        return True, 0.5, None

    monkeypatch.setattr(autostart, "test_proxy_connection", fake_test_conn)
    assert (
        autostart.wait_for_proxy_ready(
            tmp_path, timeout_seconds=5, poll_interval=0.01
        )
        is True
    )
    assert attempts["count"] == 3

    monkeypatch.setattr(
        autostart,
        "test_proxy_connection",
        lambda proxy, timeout=2.0: (False, 1.0, "refused"),
    )
    assert (
        autostart.wait_for_proxy_ready(
            tmp_path, timeout_seconds=0, poll_interval=0.01
        )
        is False
    )


def test_wait_for_proxy_ready_hot_reloads_and_clear(tmp_path, monkeypatch):
    # 初始指向不可用的 7897，轮询期间热切换为可用的 7890，应立即切换并成功返回
    save_proxy_config(
        tmp_path,
        {"scheme": "socks5", "hostname": "127.0.0.1", "port": 7897},
    )
    seen_ports = []

    def fake_test_switch(proxy, timeout=2.0):
        seen_ports.append(proxy["port"])
        if len(seen_ports) == 1:
            # 模拟用户在等待期间通过 GUI 将代理端口改为 7890
            save_proxy_config(
                tmp_path,
                {"scheme": "socks5", "hostname": "127.0.0.1", "port": 7890},
            )
            return False, 1.0, "refused"
        return (proxy["port"] == 7890), 0.5, None if proxy["port"] == 7890 else "wrong"

    monkeypatch.setattr(autostart, "test_proxy_connection", fake_test_switch)
    logs = []

    class DummyLogger:
        def info(self, msg, *args):
            logs.append(msg % args if args else msg)

        def warning(self, msg, *args):
            logs.append(msg % args if args else msg)

    assert (
        autostart.wait_for_proxy_ready(
            tmp_path, timeout_seconds=5, poll_interval=0.05, logger=DummyLogger()
        )
        is True
    )
    assert seen_ports == [7897, 7890]
    assert any("已更新" in line and "7890" in line for line in logs)

    # 等待期间清除代理配置（改为直连），应立即返回 True
    save_proxy_config(
        tmp_path,
        {"scheme": "socks5", "hostname": "127.0.0.1", "port": 7897},
    )
    logs.clear()

    def fake_test_clear(proxy, timeout=2.0):
        (tmp_path / "proxy.json").unlink()
        return False, 1.0, "refused"

    monkeypatch.setattr(autostart, "test_proxy_connection", fake_test_clear)
    assert (
        autostart.wait_for_proxy_ready(
            tmp_path, timeout_seconds=5, poll_interval=0.05, logger=DummyLogger()
        )
        is True
    )
    assert any("已清除" in line for line in logs)


def test_wait_for_proxy_ready_resets_deadline_on_auth_change(tmp_path, monkeypatch):
    # 仅修改认证信息且端口不变时，也应感知配置变更并触发新日志（且不泄露密码）
    save_proxy_config(
        tmp_path,
        {
            "scheme": "socks5",
            "hostname": "127.0.0.1",
            "port": 7890,
            "username": "u1",
            "password": "secret_password",
        },
    )
    seen_users = []

    def fake_test_auth(proxy, timeout=2.0):
        seen_users.append(proxy.get("username"))
        if len(seen_users) == 1:
            save_proxy_config(
                tmp_path,
                {
                    "scheme": "socks5",
                    "hostname": "127.0.0.1",
                    "port": 7890,
                    "username": "u2",
                    "password": "new_secret_password",
                },
            )
            return False, 1.0, "auth failed"
        return True, 0.5, None

    monkeypatch.setattr(autostart, "test_proxy_connection", fake_test_auth)
    logs = []

    class DummyLogger:
        def info(self, msg, *args):
            logs.append(msg % args if args else msg)

        def warning(self, msg, *args):
            logs.append(msg % args if args else msg)

    assert (
        autostart.wait_for_proxy_ready(
            tmp_path, timeout_seconds=5, poll_interval=0.05, logger=DummyLogger()
        )
        is True
    )
    assert seen_users == ["u1", "u2"]
    assert any("认证信息" in line for line in logs)
    assert not any("secret_password" in line for line in logs)


def test_cancel_pending_tasks_cleans_orphan_tasks():
    import asyncio

    loop = asyncio.new_event_loop()
    state = {"cancelled": False, "ran_after_cancel": False}

    async def orphan():
        try:
            await asyncio.sleep(300)
            state["ran_after_cancel"] = True
        except asyncio.CancelledError:
            state["cancelled"] = True
            raise

    try:
        task = loop.create_task(orphan())
        loop.run_until_complete(asyncio.sleep(0))
        assert not task.done()

        autostart._cancel_pending_tasks(loop, timeout=2.0)

        assert task.done()
        assert state["cancelled"] is True
        assert state["ran_after_cancel"] is False
    finally:
        loop.close()


def test_pid_file_and_session_checks(tmp_path, monkeypatch):
    workdir = tmp_path / ".signer"
    session_dir = tmp_path / "sessions"
    session_dir.mkdir()

    assert autostart.has_saved_session(session_dir, "acct1") is False
    (session_dir / "acct1.session").write_text("dummy", encoding="utf-8")
    assert autostart.has_saved_session(session_dir, "acct1") is True

    autostart.write_pid_file(workdir, "lottery", 43210)
    monkeypatch.setattr(autostart, "is_pid_running", lambda pid: pid == 43210)
    assert autostart.read_running_pid(workdir, "lottery") == 43210

    # 失效 PID 应自动清理
    monkeypatch.setattr(autostart, "is_pid_running", lambda pid: False)
    assert autostart.read_running_pid(workdir, "lottery") is None
    assert not autostart.pid_file_path(workdir, "lottery").exists()


def test_cli_autostart_commands(tmp_path, monkeypatch):
    fake_reg = FakeWinReg()
    monkeypatch.setattr(autostart, "_get_winreg", lambda: fake_reg)
    monkeypatch.chdir(tmp_path)

    workdir = tmp_path / ".signer"
    runner = CliRunner()

    res_en = runner.invoke(
        cli_app,
        ["-w", str(workdir), "autostart", "enable", "--task", "lottery"],
    )
    assert res_en.exit_code == 0, res_en.output
    assert "已开启开机自启" in res_en.output
    assert "尚未" in res_en.output  # 提醒尚未登录

    monkeypatch.setattr("tg_signer.cli.signer.read_running_pid", lambda wd, task_name: 9999)
    res_st = runner.invoke(
        cli_app,
        ["-w", str(workdir), "autostart", "status", "--task", "lottery"],
    )
    assert res_st.exit_code == 0, res_st.output
    assert "已开启" in res_st.output
    assert "PID=9999" in res_st.output

    monkeypatch.setattr(
        "tg_signer.cli.signer.stop_background_process",
        lambda wd, task_name: (True, 9999),
    )
    res_dis = runner.invoke(
        cli_app,
        ["-w", str(workdir), "autostart", "disable", "--task", "lottery", "--stop"],
    )
    assert res_dis.exit_code == 0, res_dis.output
    assert "已关闭开机自启" in res_dis.output
    assert "PID=9999" in res_dis.output

    monkeypatch.setattr("tg_signer.cli.signer.read_running_pid", lambda wd, task_name: None)
    monkeypatch.setattr(
        "tg_signer.cli.signer.start_background_process",
        lambda **kwargs: 5566,
    )
    res_start = runner.invoke(
        cli_app,
        ["-w", str(workdir), "autostart", "start", "--task", "lottery"],
    )
    assert res_start.exit_code == 0, res_start.output
    assert "PID=5566" in res_start.output

    res_stop = runner.invoke(
        cli_app,
        ["-w", str(workdir), "autostart", "stop", "--task", "lottery"],
    )
    assert res_stop.exit_code == 0, res_stop.output
    assert "PID=9999" in res_stop.output


def test_frozen_mode_autostart_resolves_tray_exe(tmp_path, monkeypatch):
    setup_exe = tmp_path / "TGLotterySetup.exe"
    tray_exe = tmp_path / "TGLotteryTray.exe"
    setup_exe.write_text("", encoding="utf-8")
    tray_exe.write_text("", encoding="utf-8")

    monkeypatch.setattr(autostart.sys, "frozen", True, raising=False)
    monkeypatch.setattr(autostart.sys, "executable", str(setup_exe))

    assert autostart.default_project_dir() == tmp_path.resolve()
    assert autostart.resolve_daemon_command_prefix() == [str(tray_exe.resolve())]

    cmd = autostart.build_autostart_command(
        project_dir=tmp_path,
        task_name="lottery",
        workdir=".signer",
        session_dir=".",
        account="my_account",
        proxy_wait=90,
    )
    assert "TGLotteryTray.exe" in cmd
    assert "-m tg_signer.autostart" not in cmd
    assert "--task lottery" in cmd
    assert "--proxy-wait 90" in cmd

    captured = {}

    class DummyProc:
        pid = 7788

    def fake_popen(args, **kwargs):
        captured["args"] = args
        captured["cwd"] = kwargs.get("cwd")
        return DummyProc()

    monkeypatch.setattr(autostart.subprocess, "Popen", fake_popen)
    pid = autostart.start_background_process(project_dir=tmp_path, task_name="lottery")
    assert pid == 7788
    assert captured["args"][0] == str(tray_exe.resolve())
    assert "-m" not in captured["args"]


def test_win_menu_frozen_runs_cli_in_process(monkeypatch):
    from tg_signer import win_menu

    called = {}

    def fake_in_process(args):
        called["args"] = list(args)
        return 0

    monkeypatch.setattr(win_menu.sys, "frozen", True, raising=False)
    monkeypatch.setattr(win_menu, "_run_cli_in_process", fake_in_process)
    assert win_menu._run_cli(["import-proxy", "--show"]) == 0
    assert called["args"] == ["import-proxy", "--show"]
