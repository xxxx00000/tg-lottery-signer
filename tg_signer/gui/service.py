import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from tg_signer.autostart import (
    DEFAULT_REG_NAME,
    build_autostart_command,
    disable_windows_autostart,
    enable_windows_autostart,
    get_windows_autostart_command,
    has_saved_session,
    read_running_pid,
    start_background_process,
    stop_background_process,
)
from tg_signer.client.manager import ClientManager
from tg_signer.common.log_reader import read_log_tail
from tg_signer.core import get_api_config, get_proxy
from tg_signer.proxy_import import (
    clear_proxy_config,
    detect_system_proxy,
    format_proxy_url,
    load_proxy_config,
    parse_clash_yaml,
    parse_proxy_json,
    parse_proxy_source,
    parse_proxy_url,
    save_proxy_config,
    test_proxy_connection,
)
from tg_signer.storage.task_store import (
    SAFE_TASK_NAME_RE,
    TASK_META,
    TaskKind,
    TaskStore,
    validate_task_kind,
    validate_task_name,
)

ALLOWED_LOG_FILES = ("autostart.log", "tg-signer.log", "warn.log", "error.log")


def resolve_static_dir() -> Path:
    here = Path(__file__).resolve().parent / "static"
    if here.is_dir():
        return here
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        frozen_dir = Path(meipass) / "tg_signer" / "gui" / "static"
        if frozen_dir.is_dir():
            return frozen_dir
    return here


def get_task_templates() -> Dict[str, Dict[str, Any]]:
    return {
        "timed_button_automation": {
            "kind": "automation",
            "title": "定时窗口自动点击按钮",
            "description": "按自定义时间窗口自动上线监听与主动轮询兜底，命中关键词后自动点击内联回调按钮并发送结果通知。",
            "suggested_name": "button_task",
            "config": {
                "active_windows": ["09:00-09:15"],
                "timezone": "Asia/Shanghai",
                "poll_interval_seconds": 3.0,
                "poll_max_age_seconds": 120,
                "rules": [
                    {
                        "id": "auto_click_button",
                        "enabled": True,
                        "triggers": [
                            {
                                "id": "target_group",
                                "type": "message",
                                "params": {
                                    "chat_id": -1001111111111,
                                    "message_thread_id": None,
                                    "from_user_ids": None,
                                    "reply_to_me": False,
                                    "reply_to_message_id": None,
                                    "include_edited": False,
                                    "time_windows": ["09:00-09:15"],
                                    "timezone": "Asia/Shanghai",
                                    "ignore_case": True,
                                },
                            }
                        ],
                        "filters": {
                            "text_rule": "regex",
                            "text_value": "参与|签到|领取",
                            "ignore_case": True,
                        },
                        "handlers": [
                            {
                                "handler": "click_inline_button",
                                "params": {
                                    "button_text": "参与",
                                    "match_mode": "contains",
                                    "ignore_case": True,
                                    "delay_ms": 0,
                                    "timeout": 20.0,
                                    "max_retries": 2,
                                    "retry_interval_seconds": 0.3,
                                    "dedup_message": True,
                                    "dedup_regex": None,
                                    "dedup_on_success_only": True,
                                    "stop_on_skip": True,
                                },
                            },
                            {
                                "handler": "extract_regex",
                                "params": {
                                    "pattern": "#(\\d+)",
                                    "var": "item_id",
                                },
                            },
                            {
                                "handler": "send_text",
                                "params": {
                                    "chat_id": "me",
                                    "text": "[自动化] 状态: {click_status}\n群组: {chat_id}\n编号: #{item_id}\n按钮: {clicked_button}\n返回: {click_result}",
                                },
                            },
                        ],
                        "vars": {},
                    }
                ],
            },
        },
        "keyword_forward_automation": {
            "kind": "automation",
            "title": "关键词捕获并转发收藏夹",
            "description": "监听指定群组或机器人的关键词消息，命中后自动转发到 Saved Messages。",
            "suggested_name": "keyword_watch",
            "config": {
                "active_windows": None,
                "timezone": "Asia/Shanghai",
                "poll_interval_seconds": None,
                "poll_max_age_seconds": 120,
                "rules": [
                    {
                        "id": "watch_keywords",
                        "enabled": True,
                        "triggers": [
                            {
                                "id": "target_chat",
                                "type": "message",
                                "params": {
                                    "chat_id": -1001111111111,
                                    "message_thread_id": None,
                                    "from_user_ids": None,
                                    "reply_to_me": False,
                                    "reply_to_message_id": None,
                                    "include_edited": False,
                                    "ignore_case": True,
                                },
                            }
                        ],
                        "filters": {
                            "text_rule": "regex",
                            "text_value": "通知|提醒|重要",
                            "ignore_case": True,
                        },
                        "handlers": [
                            {
                                "handler": "forward",
                                "params": {"chat_id": "me"},
                            }
                        ],
                        "vars": {},
                    }
                ],
            },
        },
        "daily_signer": {
            "kind": "signer",
            "title": "每日定时签到",
            "description": "按 Cron 表达式每天自动向目标机器人/群组发送签到消息或点击签到按钮。",
            "suggested_name": "daily_sign",
            "config": {
                "sign_at": "0 8 * * *",
                "random_seconds": 120,
                "sign_interval": 2,
                "chats": [
                    {
                        "chat_id": "@example_sign_bot",
                        "message_thread_id": None,
                        "name": "示例签到机器人",
                        "delete_after": None,
                        "actions": [{"action": 1, "text": "/checkin"}],
                        "action_interval": 1.0,
                    }
                ],
            },
        },
        "basic_monitor": {
            "kind": "monitor",
            "title": "群组消息监控与自动回复",
            "description": "实时监控指定群组/频道消息，命中关键词后自动转发或回复。",
            "suggested_name": "group_monitor",
            "config": {
                "match_cfgs": [
                    {
                        "chat_id": -1001111111111,
                        "rule": "contains",
                        "rule_value": "重要通知",
                        "from_user_ids": None,
                        "always_ignore_me": True,
                        "default_send_text": None,
                        "ai_reply": False,
                        "ai_prompt": None,
                        "send_text_search_regex": None,
                        "send_text_template": None,
                        "delete_after": None,
                        "ignore_case": True,
                        "forward_to_chat_id": None,
                        "external_forwards": None,
                        "push_via_server_chan": False,
                        "server_chan_send_key": None,
                    }
                ]
            },
        },
    }


class GuiService:
    """Thin orchestration layer composing TaskStore, log_reader, proxy_import, and ClientManager."""

    def __init__(
        self,
        *,
        project_dir: Path | str = ".",
        workdir: Path | str = ".signer",
        session_dir: Path | str = ".",
        account: str = "my_account",
        default_task: str = "lottery",
        reg_name: str = DEFAULT_REG_NAME,
        client_manager: Optional[ClientManager] = None,
    ) -> None:
        self.project_dir = Path(project_dir).resolve()
        wd = Path(workdir)
        self.workdir = wd if wd.is_absolute() else (self.project_dir / wd).resolve()
        sd = Path(session_dir)
        self.session_dir = sd if sd.is_absolute() else (self.project_dir / sd).resolve()
        self.logs_dir = (self.project_dir / "logs").resolve()
        self.account = account
        self.default_task = default_task
        self.reg_name = reg_name
        self._workdir_arg = str(workdir)
        self._session_dir_arg = str(session_dir)
        self.task_store = TaskStore(self.workdir)
        self.client_manager = client_manager or ClientManager()

    def list_tasks(self, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        return self.task_store.list(kind, running_pid_fn=read_running_pid)

    def get_task(self, kind: str, name: str) -> Dict[str, Any]:
        return self.task_store.load(kind, name)

    def validate_task_payload(
        self, kind: str, payload: Dict[str, Any] | str
    ) -> Dict[str, Any]:
        cfg, _ = self.task_store.validate(kind, payload)
        return cfg.to_jsonable()

    def save_task(
        self, kind: str, name: str, payload: Dict[str, Any] | str
    ) -> Dict[str, Any]:
        return self.task_store.save(kind, name, payload)

    def rename_task(self, kind: str, old_name: str, new_name: str) -> Dict[str, Any]:
        return self.task_store.rename(kind, old_name, new_name)

    def delete_task(self, kind: str, name: str) -> Dict[str, Any]:
        return self.task_store.delete(kind, name)

    def get_proxy_status(self, *, run_test: bool = False) -> Dict[str, Any]:
        proxy = load_proxy_config(self.workdir)
        result: Dict[str, Any] = {
            "configured": proxy is not None,
            "proxy": proxy,
            "display": format_proxy_url(proxy, mask_password=True) if proxy else "",
            "config_file": str(self.workdir / "proxy.json"),
        }
        if run_test and proxy:
            ok, latency_ms, err = test_proxy_connection(proxy, timeout=3.0)
            result["test"] = {
                "ok": ok,
                "latency_ms": round(latency_ms, 1),
                "error": err,
                "checked_at": datetime.now(timezone.utc).isoformat(),
            }
        return result

    def save_proxy(
        self,
        *,
        source: Optional[str] = None,
        from_system: bool = False,
        run_test: bool = True,
    ) -> Dict[str, Any]:
        if from_system:
            proxy = detect_system_proxy()
            if not proxy:
                raise ValueError(
                    "未检测到可用的系统代理或常见本地代理端口，请手动填写本地代理地址（如 socks5://127.0.0.1:7890）"
                )
        else:
            raw = (source or "").strip()
            if not raw:
                raise ValueError("请填写代理地址、配置文件路径或 Clash/JSON 配置内容")
            maybe_path = Path(raw.strip('"').strip("'"))
            if "\n" not in raw and maybe_path.is_file():
                proxy = parse_proxy_source(maybe_path)
            elif "\n" in raw:
                if raw.lstrip().startswith("{"):
                    proxy = parse_proxy_json(raw)
                else:
                    proxy = parse_clash_yaml(raw)
            else:
                proxy = parse_proxy_url(raw)

        save_proxy_config(self.workdir, proxy)
        return self.get_proxy_status(run_test=run_test)

    def clear_proxy(self) -> Dict[str, Any]:
        removed = clear_proxy_config(self.workdir)
        status = self.get_proxy_status(run_test=False)
        status["removed"] = removed
        return status

    def get_autostart_status(self, task_name: Optional[str] = None) -> Dict[str, Any]:
        task = validate_task_name(task_name or self.default_task)
        try:
            reg_cmd = get_windows_autostart_command(self.reg_name)
            supported = True
        except RuntimeError:
            reg_cmd = None
            supported = False
        pid = read_running_pid(self.workdir, task)
        return {
            "task": task,
            "supported": supported,
            "reg_name": self.reg_name,
            "enabled": bool(reg_cmd),
            "command": reg_cmd or "",
            "running": pid is not None,
            "pid": pid,
            "session_ok": has_saved_session(self.session_dir, self.account),
            "account": self.account,
        }

    def autostart_action(
        self, action: str, *, task_name: Optional[str] = None, proxy_wait: int = 180
    ) -> Dict[str, Any]:
        task = validate_task_name(task_name or self.default_task)
        if action == "enable":
            cmd = build_autostart_command(
                project_dir=self.project_dir,
                task_name=task,
                workdir=self._workdir_arg,
                session_dir=self._session_dir_arg,
                account=self.account,
                proxy_wait=proxy_wait,
            )
            enable_windows_autostart(cmd, name=self.reg_name)
        elif action == "disable":
            disable_windows_autostart(name=self.reg_name)
        elif action == "start":
            existing = read_running_pid(self.workdir, task)
            if existing is None:
                start_background_process(
                    project_dir=self.project_dir,
                    task_name=task,
                    workdir=self._workdir_arg,
                    session_dir=self._session_dir_arg,
                    account=self.account,
                    proxy_wait=proxy_wait,
                )
        elif action == "stop":
            stop_background_process(self.workdir, task_name=task)
        else:
            raise ValueError(f"不支持的自启操作: {action!r}")
        return self.get_autostart_status(task)

    def read_logs(
        self, filename: str = "autostart.log", lines: int = 120
    ) -> Dict[str, Any]:
        if filename not in ALLOWED_LOG_FILES:
            raise ValueError(f"不支持的日志文件: {filename!r}")
        safe_lines = max(10, min(int(lines or 120), 1000))
        return read_log_tail(self.logs_dir / filename, lines=safe_lines)

    def get_overview(self, task_name: Optional[str] = None) -> Dict[str, Any]:
        all_tasks = self.list_tasks()
        counts = {"automation": 0, "signer": 0, "monitor": 0}
        for item in all_tasks:
            counts[item["kind"]] += 1
        return {
            "project_dir": str(self.project_dir),
            "workdir": str(self.workdir),
            "account": self.account,
            "default_task": self.default_task,
            "session_ok": has_saved_session(self.session_dir, self.account),
            "proxy": self.get_proxy_status(run_test=False),
            "autostart": self.get_autostart_status(task_name or self.default_task),
            "task_counts": counts,
            "tasks": all_tasks,
            "log_files": list(ALLOWED_LOG_FILES),
        }

    def _any_automation_running(self) -> Optional[tuple[str, int]]:
        candidates = {self.default_task}
        for item in self.task_store.list("automation"):
            candidates.add(item["name"])
        for name in sorted(candidates):
            pid = read_running_pid(self.workdir, name)
            if pid is not None:
                return name, pid
        return None

    def fetch_dialogs(self, limit: int = 40) -> List[Dict[str, Any]]:
        """只读获取最近 Telegram 对话与论坛话题 ID（优先使用 session_string + in_memory 避免锁冲突）。"""
        session_str = os.environ.get("TG_SESSION_STRING")
        ss_file = self.session_dir / f"{self.account}.session_string"
        if not session_str and ss_file.is_file():
            session_str = ss_file.read_text(encoding="utf-8").strip()

        if not session_str:
            if not has_saved_session(self.session_dir, self.account):
                raise RuntimeError(
                    f"未检测到已登录会话 ({self.account})，请先在 TGLotterySetup.exe 中完成扫码登录。"
                )
            running = self._any_automation_running()
            if running is not None:
                task_name, pid = running
                raise RuntimeError(
                    f"后台守护进程 ({task_name}, PID={pid}) 正在使用本地 .session 文件且缺少 .session_string，请先停止后台进程或重新登录一次。"
                )

        api_id, api_hash = get_api_config()
        proxy = get_proxy(workdir=self.workdir)
        return self.client_manager.fetch_dialogs_readonly(
            api_id=api_id,
            api_hash=api_hash,
            account=self.account,
            session_dir=self.session_dir,
            proxy=proxy,
            session_string=session_str,
            limit=limit,
        )


__all__ = [
    "ALLOWED_LOG_FILES",
    "GuiService",
    "SAFE_TASK_NAME_RE",
    "TASK_META",
    "TaskKind",
    "get_task_templates",
    "resolve_static_dir",
    "validate_task_kind",
    "validate_task_name",
]
