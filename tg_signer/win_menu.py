import os
import subprocess
import sys
from pathlib import Path
from typing import List


def _tg_signer_cmd() -> List[str]:
    exe = Path(sys.executable).with_name("tg-signer.exe")
    if exe.is_file():
        return [str(exe)]
    return [sys.executable, "-m", "tg_signer"]


def _run_cli_in_process(args: List[str]) -> int:
    import click

    from tg_signer.cli import tg_signer as cli_app

    try:
        cli_app.main(args=args, prog_name="tg-signer", standalone_mode=False)
        return 0
    except click.exceptions.Exit as exc:
        return int(exc.exit_code or 0)
    except click.ClickException as exc:
        exc.show()
        return int(exc.exit_code or 1)
    except SystemExit as exc:
        code = exc.code
        if code is None:
            return 0
        return int(code) if isinstance(code, int) else 1
    except KeyboardInterrupt:
        return 130


def _run_cli(args: List[str]) -> int:
    if getattr(sys, "frozen", False):
        return _run_cli_in_process(args)
    env = {**os.environ, "PYTHONUTF8": "1"}
    proc = subprocess.run([*_tg_signer_cmd(), *args], env=env, check=False)
    return proc.returncode


def _configure_console_utf8() -> None:
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.kernel32.SetConsoleCP(65001)
            ctypes.windll.kernel32.SetConsoleOutputCP(65001)
        except Exception:  # noqa: BLE001
            pass
    for stream_name in ("stdout", "stderr", "stdin"):
        stream = getattr(sys, stream_name, None)
        if stream is not None and hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:  # noqa: BLE001
                pass


def cmd_import_proxy(args: List[str]) -> int:
    if args:
        return _run_cli(["import-proxy", args[0], "--test"])

    print("============================================")
    print("  Telegram 代理配置导入工具")
    print("============================================")
    print("支持格式:")
    print("  1. 直接回车: 自动检测 Windows 系统代理 / 环境变量")
    print("  2. 拖入本地 Clash (.yaml/.yml) / v2rayN / Sing-box (.json) / .env 文件")
    print(
        "  3. 粘贴本地代理端口: socks5://127.0.0.1:7890 / 127.0.0.1:7890 / tg://socks?..."
    )
    print("  4. 输入 clear: 清除已保存的代理（适合已开 TUN/虚拟网卡模式直连）")
    print("  注意: 机场订阅链接 (https://...) 不是代理地址，请填本地代理软件监听端口")
    print()
    try:
        src = input("请输入代理地址/文件路径 (直接回车则自动检测系统代理): ").strip()
    except EOFError:
        src = ""
    src = src.strip('"').strip("'")
    print()
    if src.lower() in {"clear", "none"}:
        return _run_cli(["import-proxy", "--clear"])
    if not src:
        return _run_cli(["import-proxy", "--from-system", "--test"])
    return _run_cli(["import-proxy", src, "--test"])


def cmd_list_groups(_args: List[str]) -> int:
    print("============================================")
    print("  1. 登录并列出最近对话及话题 (message_thread_id)")
    print("============================================")
    _run_cli(["import-proxy", "--show"])
    print()

    account = os.environ.get("TG_ACCOUNT", "my_account")
    has_completed_login = Path(f"{account}.session_string").is_file() or bool(
        os.environ.get("TG_SESSION_STRING")
    )
    login_args = ["login", "-n", "50"]
    if not has_completed_login:
        print("请选择登录方式:")
        print("  1. 手机 Telegram 扫码登录（推荐，免验证码，不受频率限制）")
        print("  2. 手机号验证码登录")
        try:
            mode = input("请输入选项 [1/2，默认 1]: ").strip()
        except EOFError:
            mode = "1"
        if mode != "2":
            login_args = ["login", "--qr", "-n", "50"]
        print()

    rc = _run_cli(login_args)
    if rc != 0:
        print()
        print("登录或获取对话失败！常见原因:")
        print(
            "  - 如果你开了 TUN 模式无需代理，请先运行 import_proxy.bat 输入 clear 清除错误代理"
        )
        print(
            "  - 如果使用系统代理/本地端口，请先运行 import_proxy.bat 导入正确的本地端口 (如 127.0.0.1:7890)"
        )
        return rc

    print()
    print("如果某个群组的话题未完整显示，可输入其 chat_id 继续查询（直接回车跳过）:")
    try:
        chat_id = input("请输入群组 chat_id (例如 -1001234567890): ").strip()
    except EOFError:
        chat_id = ""
    if chat_id:
        return _run_cli(["list-topics", "--chat_id", chat_id, "-l", "50"])
    return 0


def cmd_start_lottery(_args: List[str]) -> int:
    print("============================================")
    print("  启动 Telegram 自动化任务监控")
    print("============================================")
    _run_cli(["import-proxy", "--show"])
    print()
    rc = _run_cli(["automation", "validate", "lottery"])
    if rc != 0:
        print("配置校验失败，请检查 .signer\\automations\\lottery\\config.json")
        return rc
    print()
    return _run_cli(["automation", "run", "lottery"])


def _print_log_tail(path: Path, lines: int = 40) -> None:
    print(f"--- {path} ---")
    if not path.is_file():
        print(f"(暂无 {path.name})")
        return
    try:
        content = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        print(f"读取日志失败: {exc}")
        return
    for line in content[-lines:]:
        print(line)


def cmd_autostart(_args: List[str]) -> int:
    while True:
        print("============================================")
        print("  TG Automation Signer - 开机自启与后台管理")
        print("============================================")
        _run_cli(["autostart", "status", "--task", "lottery"])
        print("============================================")
        print("  1. 开启开机自启（无黑窗后台运行）")
        print("  2. 关闭开机自启（并停止后台进程）")
        print("  3. 立即在后台静默启动")
        print("  4. 停止当前后台进程")
        print("  5. 查看最新运行日志（末尾 40 行）")
        print("  0. 退出")
        print("============================================")
        try:
            choice = input("请输入数字选项 [0-5]: ").strip()
        except EOFError:
            return 0

        print()
        if choice == "1":
            if _run_cli(["automation", "validate", "lottery"]) != 0:
                print(
                    "配置校验失败，请先检查 .signer\\automations\\lottery\\config.json"
                )
            else:
                _run_cli(["autostart", "enable", "--task", "lottery"])
                print()
                try:
                    run_now = (
                        input("是否现在就立即在后台启动一次？[Y/n]: ").strip().lower()
                    )
                except EOFError:
                    run_now = "n"
                if run_now != "n":
                    _run_cli(["autostart", "start", "--task", "lottery"])
        elif choice == "2":
            _run_cli(["autostart", "disable", "--task", "lottery", "--stop"])
        elif choice == "3":
            _run_cli(["autostart", "start", "--task", "lottery"])
        elif choice == "4":
            _run_cli(["autostart", "stop", "--task", "lottery"])
        elif choice == "5":
            _print_log_tail(Path("logs/autostart.log"))
            print()
            _print_log_tail(Path("logs/tg-signer.log"))
        elif choice == "0":
            return 0
        else:
            print("无效选项，请输入 0-5。")
        print()


def cmd_gui(args: List[str]) -> int:
    return _run_cli(["gui", *args])


def cmd_main_menu(_args: List[str]) -> int:
    while True:
        print("============================================")
        print("  TG Automation Signer - 配置与管理工具")
        print("============================================")
        print(f"  当前目录: {Path.cwd()}")
        print("--------------------------------------------")
        print("  1. 打开可视化管理界面 (Web GUI，推荐)")
        print("  2. 导入 / 检测代理配置")
        print("  3. 扫码登录 & 查看群组 / 话题 ID")
        print("  4. 后台托盘与开机自启管理")
        print("  5. 前台测试运行自动化任务 (Ctrl+C 停止)")
        print("  6. 查看最新运行日志（末尾 40 行）")
        print("  0. 退出")
        print("============================================")
        try:
            choice = input("请输入数字选项 [0-6]: ").strip()
        except EOFError:
            return 0

        print()
        if choice == "1":
            cmd_gui([])
        elif choice == "2":
            cmd_import_proxy([])
        elif choice == "3":
            cmd_list_groups([])
        elif choice == "4":
            cmd_autostart([])
        elif choice == "5":
            cmd_start_lottery([])
        elif choice == "6":
            _print_log_tail(Path("logs/autostart.log"))
            print()
            _print_log_tail(Path("logs/tg-signer.log"))
        elif choice == "0":
            return 0
        else:
            print("无效选项，请输入 0-6。")
        print()


def main(argv: List[str] | None = None) -> int:
    _configure_console_utf8()
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        if getattr(sys, "frozen", False):
            return cmd_main_menu([])
        print(
            "Usage: python -m tg_signer.win_menu <menu|gui|import-proxy|list-groups|start-lottery|autostart>"
        )
        return 1

    cmd = args[0]
    rest = args[1:]
    handlers = {
        "menu": cmd_main_menu,
        "gui": cmd_gui,
        "import-proxy": cmd_import_proxy,
        "list-groups": cmd_list_groups,
        "start-lottery": cmd_start_lottery,
        "autostart": cmd_autostart,
    }
    fn = handlers.get(cmd)
    if fn is None:
        print(f"Unknown command: {cmd}")
        return 1
    return fn(rest)


if __name__ == "__main__":
    raise SystemExit(main())
