"""PyInstaller 入口：无黑框托盘常驻版 (TGLotteryTray.exe)。"""

import os
import sys

os.environ.setdefault("PYTHONUTF8", "1")

from tg_signer.autostart import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
