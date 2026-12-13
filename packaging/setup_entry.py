"""PyInstaller 入口：控制台配置与 CLI 工具 (TGLotterySetup.exe)。"""

import os
import sys
from pathlib import Path

os.environ.setdefault("PYTHONUTF8", "1")

from tg_signer.win_menu import (  # noqa: E402
    _configure_console_utf8,
    _run_cli_in_process,
    cmd_main_menu,
)


def _align_working_dir(has_cli_args: bool) -> None:
    if not getattr(sys, "frozen", False):
        return
    exe_dir = Path(sys.executable).resolve().parent
    if not has_cli_args:
        os.chdir(exe_dir)
    elif not Path(".signer").exists() and (exe_dir / ".signer").exists():
        os.chdir(exe_dir)


def main(argv: list[str] | None = None) -> int:
    _configure_console_utf8()
    args = list(sys.argv[1:] if argv is None else argv)
    _align_working_dir(bool(args))
    if not args or args == ["--menu"]:
        return cmd_main_menu([])
    return _run_cli_in_process(args)


if __name__ == "__main__":
    raise SystemExit(main())
