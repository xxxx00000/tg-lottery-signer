import logging
import os
import sys
from pathlib import Path
from typing import Any, Callable, Optional

from PIL import Image, ImageDraw

from tg_signer.autostart import (
    DEFAULT_REG_NAME,
    build_autostart_command,
    disable_windows_autostart,
    enable_windows_autostart,
    get_windows_autostart_command,
)

_STATE_COLORS = {
    "monitoring": (34, 197, 94, 255),  # 绿色: 实时监听中
    "sleeping": (14, 165, 233, 255),  # 蓝色: 窗口外休眠中
    "waiting_proxy": (245, 158, 11, 255),  # 橙色: 等待代理就绪
    "reconnecting": (245, 158, 11, 255),  # 橙色: 异常退避重连
    "warning": (245, 158, 11, 255),
}

_STATE_LABELS = {
    "monitoring": "实时监听中",
    "sleeping": "休眠等待窗口",
    "waiting_proxy": "等待代理就绪",
    "reconnecting": "异常重连中",
    "warning": "状态异常",
}


def create_tray_icon_image(state: str = "sleeping", size: int = 64) -> Image.Image:
    bg = _STATE_COLORS.get(state, _STATE_COLORS["sleeping"])
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    pad = max(2, size // 16)
    radius = max(6, size // 4)
    draw.rounded_rectangle(
        [pad, pad, size - pad - 1, size - pad - 1],
        radius=radius,
        fill=bg,
    )

    # 在徽章中央绘制简洁的白色菱形+内点图标（代表抽奖/TG通知）
    cx = size // 2
    cy = size // 2
    r_outer = max(8, size // 3 - pad)
    diamond = [
        (cx, cy - r_outer),
        (cx + r_outer, cy),
        (cx, cy + r_outer),
        (cx - r_outer, cy),
    ]
    draw.polygon(diamond, fill=(255, 255, 255, 245))

    r_inner = max(3, r_outer // 3)
    draw.ellipse(
        [cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner],
        fill=bg,
    )
    return img


def format_tray_tooltip(state: str, detail: str = "", max_len: int = 120) -> str:
    label = _STATE_LABELS.get(state, "运行中")
    base = f"TG自动化助手 - {label}"
    if detail:
        text = f"{base}\n{detail}"
    else:
        text = base
    if len(text) > max_len:
        return text[: max_len - 3] + "..."
    return text


def _open_path(path: Path, is_dir: bool = False) -> None:
    target = path.resolve()
    if is_dir:
        target.mkdir(parents=True, exist_ok=True)
    elif not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        target.touch()
    if sys.platform == "win32":
        os.startfile(str(target))


class LotteryTrayController:
    def __init__(
        self,
        *,
        project_dir: Path,
        workdir: Path,
        session_dir: Path,
        task_name: str = "lottery",
        account: str = "my_account",
        reg_name: str = DEFAULT_REG_NAME,
        proxy_wait: int = 180,
        on_exit: Optional[Callable[[], None]] = None,
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.project_dir = Path(project_dir).resolve()
        self.workdir = Path(workdir)
        self.session_dir = Path(session_dir)
        self.task_name = task_name
        self.account = account
        self.reg_name = reg_name
        self.proxy_wait = proxy_wait
        self.on_exit = on_exit
        self.logger = logger or logging.getLogger("tg-signer-autostart")

        self.state = "waiting_proxy"
        self.detail = "正在初始化..."
        self.tooltip = format_tray_tooltip(self.state, self.detail)
        self._icon: Any = None
        self._images: dict[str, Image.Image] = {}
        self._gui_server: Any = None

    def _get_image(self, state: str) -> Image.Image:
        key = state if state in _STATE_COLORS else "sleeping"
        if key not in self._images:
            self._images[key] = create_tray_icon_image(key)
        return self._images[key]

    def status_summary(self) -> str:
        label = _STATE_LABELS.get(self.state, "运行中")
        if self.detail:
            short = self.detail if len(self.detail) <= 36 else self.detail[:33] + "..."
            return f"{label} ({short})"
        return label

    def update_status(self, state: str, detail: str = "") -> None:
        self.state = state
        self.detail = detail
        self.tooltip = format_tray_tooltip(state, detail)
        if self._icon is None:
            return
        try:
            self._icon.icon = self._get_image(state)
            self._icon.title = self.tooltip
            self._icon.update_menu()
        except Exception:  # noqa: BLE001
            pass

    def _is_autostart_enabled(self, _item=None) -> bool:
        try:
            return bool(get_windows_autostart_command(self.reg_name))
        except Exception:  # noqa: BLE001
            return False

    def _toggle_autostart(self, _icon=None, _item=None) -> None:
        try:
            if self._is_autostart_enabled():
                disable_windows_autostart(self.reg_name)
                self.logger.info("通过托盘菜单关闭了开机自启")
            else:
                cmd = build_autostart_command(
                    project_dir=self.project_dir,
                    task_name=self.task_name,
                    workdir=str(self.workdir),
                    session_dir=str(self.session_dir),
                    account=self.account,
                    proxy_wait=self.proxy_wait,
                )
                enable_windows_autostart(cmd, name=self.reg_name)
                self.logger.info("通过托盘菜单开启了开机自启")
            if self._icon is not None:
                self._icon.update_menu()
        except Exception as exc:  # noqa: BLE001
            self.logger.warning("托盘切换开机自启失败: %s", exc)

    def _open_gui(self, _icon=None, _item=None) -> None:
        try:
            if self._gui_server is None:
                from tg_signer.gui import GuiService, LocalGuiServer

                service = GuiService(
                    project_dir=self.project_dir,
                    workdir=self.workdir,
                    session_dir=self.session_dir,
                    account=self.account,
                    default_task=self.task_name,
                    reg_name=self.reg_name,
                )
                self._gui_server = LocalGuiServer(service, host="127.0.0.1", port=18765)
            url = self._gui_server.open_browser()
            self.logger.info("已打开可视化管理界面: %s", url)
        except Exception as exc:  # noqa: BLE001
            self.logger.warning("打开可视化管理界面失败: %s", exc)

    def _open_signer_log(self, _icon=None, _item=None) -> None:
        _open_path(self.project_dir / "logs" / "tg-signer.log")

    def _open_autostart_log(self, _icon=None, _item=None) -> None:
        _open_path(self.project_dir / "logs" / "autostart.log")

    def _open_config(self, _icon=None, _item=None) -> None:
        from tg_signer.storage.task_store import TaskStore

        store = TaskStore(self.project_dir / self.workdir)
        _open_path(store.resolve_config_path("automation", self.task_name))

    def _open_project_dir(self, _icon=None, _item=None) -> None:
        _open_path(self.project_dir, is_dir=True)

    def request_exit(self, _icon=None, _item=None) -> None:
        self.logger.info("托盘收到退出指令，正在停止后台监控...")
        if self.on_exit is not None:
            try:
                self.on_exit()
            except Exception:  # noqa: BLE001
                pass
        self.stop()

    def stop(self) -> None:
        if self._gui_server is not None:
            try:
                self._gui_server.stop()
            except Exception:  # noqa: BLE001
                pass
            self._gui_server = None
        if self._icon is not None:
            try:
                self._icon.visible = False
                self._icon.stop()
            except Exception:  # noqa: BLE001
                pass

    def run(
        self, setup_callback: Optional[Callable[["LotteryTrayController"], None]] = None
    ) -> None:
        import pystray

        menu = pystray.Menu(
            pystray.MenuItem(
                lambda _item: f"状态: {self.status_summary()}",
                None,
                enabled=False,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("打开可视化管理界面 (GUI)", self._open_gui, default=True),
            pystray.MenuItem("查看运行日志 (tg-signer.log)", self._open_signer_log),
            pystray.MenuItem("查看守护日志 (autostart.log)", self._open_autostart_log),
            pystray.MenuItem("编辑抽奖配置 (config.json)", self._open_config),
            pystray.MenuItem("打开项目文件夹", self._open_project_dir),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "开机自启",
                self._toggle_autostart,
                checked=self._is_autostart_enabled,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出后台监控", self.request_exit),
        )

        self._icon = pystray.Icon(
            "tg_lottery_signer",
            self._get_image(self.state),
            title=self.tooltip,
            menu=menu,
        )

        def _on_setup(icon):
            icon.visible = True
            if setup_callback is not None:
                setup_callback(self)

        self._icon.run(setup=_on_setup)
