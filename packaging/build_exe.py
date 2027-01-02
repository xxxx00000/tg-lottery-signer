"""构建 Windows 双单文件 EXE (TGLotteryTray.exe + TGLotterySetup.exe)。"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from tg_signer.tray import create_tray_icon_image  # noqa: E402

PACKAGING_DIR = PROJECT_ROOT / "packaging"
DIST_DIR = PROJECT_ROOT / "dist"
BUILD_DIR = PROJECT_ROOT / "build"
SPEC_DIR = BUILD_DIR / "spec"
ICON_PATH = PACKAGING_DIR / "app_icon.ico"

COMMON_HIDDEN_IMPORTS = [
    "tg_signer",
    "tg_signer.__main__",
    "tg_signer.autostart",
    "tg_signer.tray",
    "tg_signer.win_menu",
    "tg_signer.proxy_import",
    "tg_signer.cli.signer",
    "tg_signer.cli.automation",
    "tg_signer.cli.monitor",
    "tg_signer.automation.engine",
    "tg_signer.automation.handlers",
    "tg_signer.automation.models",
    "tg_signer.automation.dedup",
    "tg_signer.automation.matcher",
    "tg_signer.common",
    "tg_signer.common.atomic_io",
    "tg_signer.common.formatting",
    "tg_signer.common.log_reader",
    "tg_signer.common.time_windows",
    "tg_signer.storage",
    "tg_signer.storage.task_store",
    "tg_signer.client",
    "tg_signer.client.manager",
    "tg_signer.integrations",
    "tg_signer.integrations.forwarders",
    "tg_signer.gui",
    "tg_signer.gui.server",
    "tg_signer.gui.service",
    "pystray._win32",
    "PIL._imaging",
    "python_socks",
    "python_socks.async_.asyncio",
    "yaml",
    "qrcode",
    "croniter",
    "httpx",
    "pydantic",
    "pyrogram.raw.all",
]

COMMON_EXCLUDES = [
    "tkinter",
    "_tkinter",
    "pytest",
    "_pytest",
    "nicegui",
    "matplotlib",
    "numpy",
    "scipy",
    "IPython",
]


def generate_icon() -> Path:
    PACKAGING_DIR.mkdir(parents=True, exist_ok=True)
    img = create_tray_icon_image(state="monitoring", size=256)
    img.save(
        ICON_PATH,
        format="ICO",
        sizes=[(256, 256), (128, 128), (64, 64), (48, 48), (32, 32), (16, 16)],
    )
    print(f"[build] Generated icon: {ICON_PATH}")
    return ICON_PATH


def build_one(name: str, entry: Path, *, windowed: bool) -> Path:
    SPEC_DIR.mkdir(parents=True, exist_ok=True)
    gui_static_dir = PROJECT_ROOT / "tg_signer" / "gui" / "static"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed" if windowed else "--console",
        "--name",
        name,
        "--icon",
        str(ICON_PATH),
        "--distpath",
        str(DIST_DIR),
        "--workpath",
        str(BUILD_DIR / name),
        "--specpath",
        str(SPEC_DIR),
        "--add-data",
        f"{gui_static_dir}{os.pathsep}tg_signer/gui/static",
        "--collect-data",
        "tzdata",
        "--collect-data",
        "pyrogram",
        "--collect-submodules",
        "pyrogram.errors",
        "--collect-submodules",
        "pyrogram.handlers",
    ]
    for mod in COMMON_HIDDEN_IMPORTS:
        cmd.extend(["--hidden-import", mod])
    for mod in COMMON_EXCLUDES:
        cmd.extend(["--exclude-module", mod])
    cmd.append(str(entry))

    print(f"\n[build] Building {name}.exe ({'windowed' if windowed else 'console'})...")
    subprocess.run(cmd, cwd=str(PROJECT_ROOT), check=True)
    exe_path = DIST_DIR / f"{name}.exe"
    if not exe_path.is_file():
        raise FileNotFoundError(f"Expected built EXE not found: {exe_path}")
    size_mb = exe_path.stat().st_size / (1024 * 1024)
    print(f"[build] Done: {exe_path} ({size_mb:.1f} MB)")
    return exe_path


def main() -> int:
    generate_icon()
    built = [
        build_one("TGLotteryTray", PACKAGING_DIR / "tray_entry.py", windowed=True),
        build_one("TGLotterySetup", PACKAGING_DIR / "setup_entry.py", windowed=False),
    ]
    for exe_path in built:
        target = PROJECT_ROOT / exe_path.name
        shutil.copy2(exe_path, target)
        print(f"[build] Copied to project root: {target}")
    print("\n[build] All EXEs built successfully.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
