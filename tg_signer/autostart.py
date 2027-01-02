import argparse
import asyncio
import ctypes
import logging
import os
import signal
import subprocess
import sys
import threading
import time
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any, Callable, Optional, Tuple

from tg_signer.core import get_proxy
from tg_signer.proxy_import import test_proxy_connection

RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
DEFAULT_REG_NAME = "TGLotterySigner"
TRAY_EXE_NAME = "TGLotteryTray.exe"
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_STILL_ACTIVE = 259


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False))


def default_project_dir() -> Path:
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(".")


def _get_winreg():
    if sys.platform != "win32":
        raise RuntimeError("Windows 注册表开机自启仅支持在 Windows 平台使用")
    import winreg

    return winreg


def resolve_pythonw(python_executable: Optional[str] = None) -> Path:
    exe_path = Path(python_executable or sys.executable)
    if sys.platform == "win32" or exe_path.suffix.lower() == ".exe":
        candidate = exe_path.with_name("pythonw.exe")
        if candidate.is_file():
            return candidate
    return exe_path


def resolve_daemon_command_prefix(
    python_executable: Optional[str] = None,
    tray_exe: Optional[Path] = None,
) -> list[str]:
    if tray_exe is not None:
        return [str(Path(tray_exe).resolve())]
    if python_executable is None and is_frozen():
        exe_path = Path(sys.executable).resolve()
        sibling = exe_path.with_name(TRAY_EXE_NAME)
        if sibling.is_file():
            return [str(sibling)]
        return [str(exe_path)]
    py_path = resolve_pythonw(python_executable)
    return [str(py_path), "-X", "utf8", "-m", "tg_signer.autostart"]


def build_autostart_command(
    *,
    project_dir: Path,
    task_name: str = "lottery",
    workdir: str = ".signer",
    session_dir: str = ".",
    account: str = "my_account",
    proxy_wait: int = 180,
    python_executable: Optional[str] = None,
    tray_exe: Optional[Path] = None,
) -> str:
    prefix = resolve_daemon_command_prefix(
        python_executable=python_executable, tray_exe=tray_exe
    )
    abs_project = Path(project_dir).resolve()
    args = [
        *prefix,
        "--project-dir",
        str(abs_project),
        "--task",
        task_name,
        "--workdir",
        workdir,
        "--session-dir",
        session_dir,
        "--account",
        account,
        "--proxy-wait",
        str(proxy_wait),
    ]
    return subprocess.list2cmdline(args)


def enable_windows_autostart(command: str, name: str = DEFAULT_REG_NAME) -> None:
    winreg = _get_winreg()
    with winreg.CreateKeyEx(
        winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE
    ) as key:
        winreg.SetValueEx(key, name, 0, winreg.REG_SZ, command)


def disable_windows_autostart(name: str = DEFAULT_REG_NAME) -> bool:
    winreg = _get_winreg()
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE
        ) as key:
            winreg.DeleteValue(key, name)
            return True
    except FileNotFoundError:
        return False


def get_windows_autostart_command(
    name: str = DEFAULT_REG_NAME,
) -> Optional[str]:
    winreg = _get_winreg()
    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_READ
        ) as key:
            value, _ = winreg.QueryValueEx(key, name)
            return str(value)
    except FileNotFoundError:
        return None


def has_saved_session(session_dir: Path, account: str = "my_account") -> bool:
    if os.environ.get("TG_SESSION_STRING"):
        return True
    base = Path(session_dir)
    return (base / f"{account}.session").is_file() or (
        base / f"{account}.session_string"
    ).is_file()


def pid_file_path(workdir: Path, task_name: str) -> Path:
    return Path(workdir) / f"autostart_{task_name}.pid"


def stop_file_path(workdir: Path, task_name: str) -> Path:
    return Path(workdir) / f"autostart_{task_name}.stop"


def remove_stop_file(workdir: Path, task_name: str) -> None:
    path = stop_file_path(workdir, task_name)
    if path.is_file():
        try:
            path.unlink()
        except OSError:
            pass


def is_pid_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(
            _PROCESS_QUERY_LIMITED_INFORMATION, False, int(pid)
        )
        if not handle:
            return False
        try:
            exit_code = ctypes.c_ulong()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return False
            return exit_code.value == _STILL_ACTIVE
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def write_pid_file(workdir: Path, task_name: str, pid: int) -> Path:
    path = pid_file_path(workdir, task_name)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(pid), encoding="utf-8")
    return path


def remove_pid_file(workdir: Path, task_name: str) -> None:
    path = pid_file_path(workdir, task_name)
    if path.is_file():
        try:
            path.unlink()
        except OSError:
            pass


def read_running_pid(workdir: Path, task_name: str) -> Optional[int]:
    path = pid_file_path(workdir, task_name)
    if not path.is_file():
        return None
    try:
        pid = int(path.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        remove_pid_file(workdir, task_name)
        return None
    if not is_pid_running(pid):
        remove_pid_file(workdir, task_name)
        return None
    return pid


def start_background_process(
    *,
    project_dir: Path,
    task_name: str = "lottery",
    workdir: str = ".signer",
    session_dir: str = ".",
    account: str = "my_account",
    proxy_wait: int = 180,
    python_executable: Optional[str] = None,
    tray_exe: Optional[Path] = None,
) -> int:
    prefix = resolve_daemon_command_prefix(
        python_executable=python_executable, tray_exe=tray_exe
    )
    abs_project = Path(project_dir).resolve()
    cmd = [
        *prefix,
        "--project-dir",
        str(abs_project),
        "--task",
        task_name,
        "--workdir",
        workdir,
        "--session-dir",
        session_dir,
        "--account",
        account,
        "--proxy-wait",
        str(proxy_wait),
    ]
    popen_kwargs: dict[str, Any] = {
        "cwd": str(abs_project),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
    }
    if sys.platform == "win32":
        popen_kwargs["creationflags"] = getattr(
            subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200
        )
    else:
        popen_kwargs["start_new_session"] = True
    proc = subprocess.Popen(cmd, **popen_kwargs)
    return proc.pid


def stop_background_process(
    workdir: Path, task_name: str = "lottery", graceful_timeout: float = 3.0
) -> Tuple[bool, Optional[int]]:
    pid = read_running_pid(workdir, task_name)
    if pid is None:
        remove_stop_file(workdir, task_name)
        return False, None

    # 先写停止信号文件，让带托盘的后台进程优雅移除图标并退出
    stop_path = stop_file_path(workdir, task_name)
    try:
        stop_path.parent.mkdir(parents=True, exist_ok=True)
        stop_path.write_text("stop", encoding="utf-8")
    except OSError:
        pass

    deadline = time.monotonic() + max(0.0, graceful_timeout)
    while time.monotonic() < deadline:
        if not is_pid_running(pid):
            remove_stop_file(workdir, task_name)
            remove_pid_file(workdir, task_name)
            return True, pid
        time.sleep(0.15)

    if sys.platform == "win32":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
    else:
        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass
    remove_stop_file(workdir, task_name)
    remove_pid_file(workdir, task_name)
    return True, pid


def wait_for_proxy_ready(
    workdir: Path,
    timeout_seconds: int = 180,
    poll_interval: float = 3.0,
    logger: Optional[logging.Logger] = None,
    stop_event: Optional[threading.Event] = None,
) -> bool:
    deadline = time.monotonic() + max(0, timeout_seconds)
    last_proxy_key: Optional[tuple] = None
    last_proxy_desc: Optional[str] = None
    while True:
        if stop_event is not None and stop_event.is_set():
            return False
        proxy = get_proxy(None, workdir=workdir)
        if not proxy:
            if logger and last_proxy_desc is not None:
                logger.info("检测到代理配置已清除，改为直连启动")
            return True
        proxy_desc = f"{proxy['scheme']}://{proxy['hostname']}:{proxy['port']}"
        proxy_key = (
            proxy["scheme"],
            proxy["hostname"],
            proxy["port"],
            proxy.get("username"),
            proxy.get("password"),
        )
        if last_proxy_key is not None and proxy_key != last_proxy_key:
            if logger:
                if proxy_desc != last_proxy_desc:
                    logger.info(
                        "检测到代理配置已更新: %s -> %s，立即切换检测",
                        last_proxy_desc,
                        proxy_desc,
                    )
                else:
                    logger.info(
                        "检测到代理配置（认证信息）已更新: %s，立即切换检测",
                        proxy_desc,
                    )
            deadline = time.monotonic() + max(0, timeout_seconds)
        ok, latency_ms, err = test_proxy_connection(proxy, timeout=2.0)
        if ok:
            if logger:
                logger.info(
                    "代理端口已就绪: %s (%.1f ms)",
                    proxy_desc,
                    latency_ms,
                )
            return True
        if time.monotonic() >= deadline:
            if logger:
                logger.warning(
                    "等待代理端口就绪超时 (%ss): %s (%s)，将继续尝试启动",
                    timeout_seconds,
                    proxy_desc,
                    err,
                )
            return False
        if logger and proxy_key != last_proxy_key:
            logger.info(
                "等待代理客户端就绪: %s (最多等待 %ss)...",
                proxy_desc,
                timeout_seconds,
            )
        last_proxy_key = proxy_key
        last_proxy_desc = proxy_desc
        if stop_event is not None:
            if stop_event.wait(max(0.05, poll_interval)):
                return False
        else:
            time.sleep(max(0.05, poll_interval))


def _ensure_stdio_for_windowless(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    if sys.stdout is None:
        sys.stdout = open(log_path, "a", encoding="utf-8", buffering=1)
    if sys.stderr is None:
        sys.stderr = open(log_path, "a", encoding="utf-8", buffering=1)


def _setup_autostart_logger(log_dir: Path) -> logging.Logger:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "autostart.log"
    _ensure_stdio_for_windowless(log_file)

    daemon_logger = logging.getLogger("tg-signer-autostart")
    daemon_logger.setLevel(logging.INFO)
    daemon_logger.handlers.clear()
    daemon_logger.propagate = False

    fmt = logging.Formatter("[%(levelname)s] %(asctime)s %(message)s")
    fh = RotatingFileHandler(
        log_file, maxBytes=1024 * 1024 * 2, backupCount=5, encoding="utf-8"
    )
    fh.setFormatter(fmt)
    daemon_logger.addHandler(fh)

    # 为 pyrogram 警告日志补充时间戳并复用同一个 RotatingFileHandler，便于诊断断连时间点。
    pyrogram_logger = logging.getLogger("pyrogram")
    pyrogram_logger.setLevel(logging.WARNING)
    pyrogram_logger.handlers.clear()
    pyrogram_logger.propagate = False
    pyrogram_logger.addHandler(fh)
    return daemon_logger


def _cancel_pending_tasks(
    loop: asyncio.AbstractEventLoop, timeout: float = 3.0
) -> None:
    if loop.is_closed():
        return
    pending = [t for t in asyncio.all_tasks(loop) if not t.done()]
    if not pending:
        return
    for task in pending:
        task.cancel()
    try:
        done, _ = loop.run_until_complete(
            asyncio.wait(pending, timeout=max(0.1, timeout))
        )
        for task in done:
            if not task.cancelled():
                task.exception()
    except Exception:  # noqa: BLE001
        pass


def _run_worker_loop(
    *,
    workdir_path: Path,
    task_name: str,
    account: str,
    session_dir: str,
    workdir: str,
    proxy_wait: int,
    max_backoff: int,
    daemon_logger: logging.Logger,
    stop_event: threading.Event,
    on_status: Callable[[str, str], None],
    loop_holder: dict[str, Any],
) -> int:
    from tg_signer.automation import UserAutomation
    from tg_signer.logger import configure_logger

    configure_logger(log_level="INFO", log_dir="logs", log_file="logs/tg-signer.log")

    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    loop_holder["loop"] = loop

    backoff = 10
    try:
        while not stop_event.is_set():
            on_status("waiting_proxy", "等待代理就绪...")
            wait_for_proxy_ready(
                workdir_path,
                timeout_seconds=proxy_wait,
                poll_interval=3.0,
                logger=daemon_logger,
                stop_event=stop_event,
            )
            if stop_event.is_set():
                return 0
            proxy = get_proxy(None, workdir=workdir_path)
            worker = UserAutomation(
                task_name=task_name,
                account=account,
                proxy=proxy,
                session_dir=session_dir,
                workdir=workdir,
                loop=loop,
                on_status_change=on_status,
            )
            started_at = time.monotonic()
            try:
                daemon_logger.info("启动自动化任务: %s", task_name)
                task = loop.create_task(worker.run())
                loop_holder["task"] = task
                loop.run_until_complete(task)
                daemon_logger.info("自动化任务正常退出: %s", task_name)
                return 0
            except asyncio.CancelledError:
                if stop_event.is_set():
                    daemon_logger.info("收到托盘/停止信号，退出任务: %s", task_name)
                    return 0
                daemon_logger.warning("自动化任务被取消，%ss 后重启...", backoff)
            except (KeyboardInterrupt, SystemExit):
                daemon_logger.info("收到退出信号，停止后台任务: %s", task_name)
                return 0
            except Exception as exc:  # noqa: BLE001
                if stop_event.is_set():
                    return 0
                if time.monotonic() - started_at >= 60.0:
                    backoff = 10
                on_status("reconnecting", f"异常重启中 ({backoff}s 后重试)")
                daemon_logger.exception(
                    "自动化任务异常退出 (%s)，%ss 后自动重启...", exc, backoff
                )
            finally:
                loop_holder["task"] = None
                _cancel_pending_tasks(loop)

            if stop_event.wait(backoff):
                return 0
            backoff = min(backoff * 2, max_backoff)
        return 0
    finally:
        loop_holder["loop"] = None
        try:
            loop.close()
        except Exception:  # noqa: BLE001
            pass


def run_daemon(
    *,
    project_dir: Path,
    task_name: str = "lottery",
    workdir: str = ".signer",
    session_dir: str = ".",
    account: str = "my_account",
    proxy_wait: int = 180,
    max_backoff: int = 120,
    enable_tray: bool = True,
    tray_factory: Optional[Callable[..., Any]] = None,
) -> int:
    os.chdir(Path(project_dir).resolve())
    workdir_path = Path(workdir)
    daemon_logger = _setup_autostart_logger(Path("logs"))

    existing_pid = read_running_pid(workdir_path, task_name)
    if existing_pid is not None and existing_pid != os.getpid():
        daemon_logger.info(
            "检测到任务「%s」已在运行 (PID=%s)，跳过重复启动。",
            task_name,
            existing_pid,
        )
        return 0

    remove_stop_file(workdir_path, task_name)
    write_pid_file(workdir_path, task_name, os.getpid())
    daemon_logger.info(
        "后台守护进程已启动: task=%s, pid=%s, project=%s",
        task_name,
        os.getpid(),
        Path(project_dir).resolve(),
    )

    stop_event = threading.Event()
    loop_holder: dict[str, Any] = {}
    tray_holder: dict[str, Any] = {}

    def request_stop() -> None:
        stop_event.set()
        loop = loop_holder.get("loop")
        task = loop_holder.get("task")
        if loop is not None and task is not None and not loop.is_closed():
            try:
                loop.call_soon_threadsafe(task.cancel)
            except Exception:  # noqa: BLE001
                pass
        tray = tray_holder.get("tray")
        if tray is not None:
            tray.stop()

    def stop_file_watcher() -> None:
        stop_path = stop_file_path(workdir_path, task_name)
        while not stop_event.wait(0.4):
            if stop_path.is_file():
                daemon_logger.info("检测到停止信号文件，准备优雅退出...")
                request_stop()
                break

    watcher_thread = threading.Thread(
        target=stop_file_watcher, name="tg-stop-watcher", daemon=True
    )
    watcher_thread.start()

    try:
        use_tray = enable_tray and sys.platform == "win32"
        tray_cls = tray_factory
        if use_tray and tray_cls is None:
            try:
                from tg_signer.tray import LotteryTrayController

                tray_cls = LotteryTrayController
            except Exception as exc:  # noqa: BLE001
                daemon_logger.warning(
                    "无法初始化系统托盘，降级为无托盘后台运行: %s", exc
                )
                tray_cls = None

        if tray_cls is None:
            return _run_worker_loop(
                workdir_path=workdir_path,
                task_name=task_name,
                account=account,
                session_dir=session_dir,
                workdir=workdir,
                proxy_wait=proxy_wait,
                max_backoff=max_backoff,
                daemon_logger=daemon_logger,
                stop_event=stop_event,
                on_status=lambda _s, _d: None,
                loop_holder=loop_holder,
            )

        tray = tray_cls(
            project_dir=Path(project_dir),
            workdir=workdir_path,
            session_dir=Path(session_dir),
            task_name=task_name,
            account=account,
            proxy_wait=proxy_wait,
            on_exit=request_stop,
            logger=daemon_logger,
        )
        tray_holder["tray"] = tray
        worker_rc: dict[str, int] = {"code": 0}

        def _worker_entry() -> None:
            try:
                worker_rc["code"] = _run_worker_loop(
                    workdir_path=workdir_path,
                    task_name=task_name,
                    account=account,
                    session_dir=session_dir,
                    workdir=workdir,
                    proxy_wait=proxy_wait,
                    max_backoff=max_backoff,
                    daemon_logger=daemon_logger,
                    stop_event=stop_event,
                    on_status=tray.update_status,
                    loop_holder=loop_holder,
                )
            finally:
                tray.stop()

        worker_thread = threading.Thread(
            target=_worker_entry, name="tg-lottery-worker", daemon=True
        )
        tray.run(setup_callback=lambda _ctrl: worker_thread.start())
        request_stop()
        worker_thread.join(timeout=5.0)
        return worker_rc["code"]
    finally:
        stop_event.set()
        remove_stop_file(workdir_path, task_name)
        remove_pid_file(workdir_path, task_name)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="tg-signer 开机自启后台守护进程")
    parser.add_argument(
        "--project-dir",
        default=None,
        help="项目根目录（冻结 EXE 默认使用 EXE 所在目录）",
    )
    parser.add_argument("--task", default="lottery", help="自动化任务名称")
    parser.add_argument("--workdir", default=".signer", help="tg-signer 工作目录")
    parser.add_argument("--session-dir", default=".", help="session 文件目录")
    parser.add_argument("--account", default="my_account", help="账号名称")
    parser.add_argument(
        "--proxy-wait", type=int, default=180, help="开机等待代理就绪的最长秒数"
    )
    parser.add_argument(
        "--max-backoff", type=int, default=120, help="异常重启最大退避秒数"
    )
    parser.add_argument(
        "--no-tray", action="store_true", default=False, help="禁用系统托盘图标"
    )
    args = parser.parse_args(argv)
    project_dir = (
        Path(args.project_dir)
        if args.project_dir is not None
        else default_project_dir()
    )
    return run_daemon(
        project_dir=project_dir,
        task_name=args.task,
        workdir=args.workdir,
        session_dir=args.session_dir,
        account=args.account,
        proxy_wait=args.proxy_wait,
        max_backoff=args.max_backoff,
        enable_tray=not args.no_tray,
    )


if __name__ == "__main__":
    raise SystemExit(main())
