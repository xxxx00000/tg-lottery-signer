import asyncio
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Tuple

from pydantic import ValidationError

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
from tg_signer.config import (
    AutomationConfig,
    BaseJSONConfig,
    MonitorConfig,
    SignConfigV3,
)
from tg_signer.core import chat_has_forum_topics, get_api_config, get_proxy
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

TaskKind = Literal["automation", "signer", "monitor"]

TASK_META: Dict[str, Tuple[str, type[BaseJSONConfig]]] = {
    "automation": ("automations", AutomationConfig),
    "signer": ("signs", SignConfigV3),
    "monitor": ("monitors", MonitorConfig),
}

SAFE_TASK_NAME_RE = re.compile(r"^[A-Za-z0-9_\-\u4e00-\u9fff]{1,64}$")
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


def validate_task_kind(kind: str) -> TaskKind:
    if kind not in TASK_META:
        raise ValueError(f"不支持的任务类型: {kind!r}（仅支持 automation / signer / monitor）")
    return kind  # type: ignore[return-value]


def validate_task_name(name: str) -> str:
    cleaned = (name or "").strip()
    if not cleaned or not SAFE_TASK_NAME_RE.match(cleaned):
        raise ValueError(
            "任务名称仅支持 1~64 位中文、英文、数字、下划线或短横线，且不能包含路径符号"
        )
    return cleaned


def _format_validation_error(exc: ValidationError) -> str:
    parts: List[str] = []
    for err in exc.errors():
        loc = ".".join(str(item) for item in err.get("loc", ()))
        msg = err.get("msg", "校验失败")
        parts.append(f"{loc}: {msg}" if loc else str(msg))
    return "配置校验失败：\n" + "\n".join(parts)


def get_task_templates() -> Dict[str, Dict[str, Any]]:
    return {
        "lottery_automation": {
            "kind": "automation",
            "title": "定时窗口双群自动抽奖",
            "description": "每晚 20:00 / 22:00 前后自动上线监听、主动轮询兜底、自动点击参与抽奖按钮并私信收藏夹通知。",
            "suggested_name": "lottery",
            "config": {
                "active_windows": ["19:55-20:10", "21:55-22:10"],
                "timezone": "Asia/Shanghai",
                "poll_interval_seconds": 3.0,
                "poll_max_age_seconds": 120,
                "rules": [
                    {
                        "id": "auto_join_lottery",
                        "enabled": True,
                        "triggers": [
                            {
                                "id": "group_1",
                                "type": "message",
                                "params": {
                                    "chat_id": -1001111111111,
                                    "message_thread_id": None,
                                    "from_user_ids": None,
                                    "reply_to_me": False,
                                    "reply_to_message_id": None,
                                    "include_edited": False,
                                    "time_windows": ["19:55-20:10", "21:55-22:10"],
                                    "timezone": "Asia/Shanghai",
                                    "ignore_case": True,
                                },
                            }
                        ],
                        "filters": {
                            "text_rule": "regex",
                            "text_value": "参与抽奖|活动\\s*#|开奖|礼包",
                            "ignore_case": True,
                        },
                        "handlers": [
                            {
                                "handler": "click_inline_button",
                                "params": {
                                    "button_text": "参与抽奖",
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
                                    "pattern": "活动\\s*#(\\d+)",
                                    "var": "activity_id",
                                },
                            },
                            {
                                "handler": "send_text",
                                "params": {
                                    "chat_id": "me",
                                    "text": "[自动抽奖] 状态: {click_status}\n群组: {chat_id}\n活动: #{activity_id}\n按钮: {clicked_button}\n返回: {click_result}",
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
            "description": "监听指定群组或机器人的关键词消息（如中奖通知、兑换码），自动转发到 Saved Messages。",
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
                            "text_value": "兑换码|中奖|恭喜",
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
                "_version": 3,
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
    """无重型依赖的本地 GUI 业务服务层。"""

    def __init__(
        self,
        *,
        project_dir: Path | str = ".",
        workdir: Path | str = ".signer",
        session_dir: Path | str = ".",
        account: str = "my_account",
        default_task: str = "lottery",
        reg_name: str = DEFAULT_REG_NAME,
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

    def _kind_dir(self, kind: TaskKind) -> Path:
        folder_name, _ = TASK_META[kind]
        return self.workdir / folder_name

    def _task_config_path(self, kind: TaskKind, name: str) -> Path:
        valid_kind = validate_task_kind(kind)
        valid_name = validate_task_name(name)
        return self._kind_dir(valid_kind) / valid_name / "config.json"

    def _summarize_task(
        self, kind: TaskKind, name: str, path: Path, payload: Optional[Dict[str, Any]]
    ) -> Dict[str, Any]:
        stat = path.stat()
        summary: Dict[str, Any] = {
            "kind": kind,
            "name": name,
            "path": str(path),
            "updated_at": datetime.fromtimestamp(stat.st_mtime).strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
            "valid": payload is not None,
            "meta": "",
        }
        if not payload:
            summary["meta"] = "配置解析异常"
            return summary
        if kind == "automation":
            rules = payload.get("rules") or []
            enabled_count = sum(1 for r in rules if r.get("enabled", True))
            windows = payload.get("active_windows") or []
            win_text = ", ".join(windows) if windows else "全天候"
            poll = payload.get("poll_interval_seconds")
            poll_text = f" · 轮询 {poll}s" if poll else ""
            summary["meta"] = f"{enabled_count}/{len(rules)} 条启用规则 · 窗口: {win_text}{poll_text}"
            summary["running_pid"] = read_running_pid(self.workdir, name)
        elif kind == "signer":
            chats = payload.get("chats") or []
            sign_at = payload.get("sign_at") or "-"
            summary["meta"] = f"{len(chats)} 个目标 · 定时: {sign_at}"
        elif kind == "monitor":
            matches = payload.get("match_cfgs") or []
            summary["meta"] = f"{len(matches)} 条监控规则"
        return summary

    def list_tasks(self, kind: Optional[str] = None) -> List[Dict[str, Any]]:
        kinds: List[TaskKind] = (
            [validate_task_kind(kind)]
            if kind
            else ["automation", "signer", "monitor"]
        )
        items: List[Dict[str, Any]] = []
        for k in kinds:
            root = self._kind_dir(k)
            if not root.is_dir():
                continue
            for entry in sorted(root.iterdir(), key=lambda p: p.name.lower()):
                if not entry.is_dir():
                    continue
                cfg_file = entry / "config.json"
                if not cfg_file.is_file():
                    continue
                payload: Optional[Dict[str, Any]] = None
                try:
                    payload = json.loads(cfg_file.read_text(encoding="utf-8"))
                except Exception:  # noqa: BLE001
                    payload = None
                items.append(self._summarize_task(k, entry.name, cfg_file, payload))
        return items

    def get_task(self, kind: str, name: str) -> Dict[str, Any]:
        valid_kind = validate_task_kind(kind)
        valid_name = validate_task_name(name)
        cfg_file = self._task_config_path(valid_kind, valid_name)
        if not cfg_file.is_file():
            raise FileNotFoundError(f"任务配置不存在: {valid_kind}/{valid_name}")
        raw = json.loads(cfg_file.read_text(encoding="utf-8"))
        _, cfg_cls = TASK_META[valid_kind]
        try:
            loaded = cfg_cls.load(raw)
            if loaded is None:
                raise ValueError("无法解析该配置文件")
            cfg, _ = loaded
            normalized = cfg.to_jsonable()
        except ValidationError as exc:
            raise ValueError(_format_validation_error(exc)) from exc
        return {
            "kind": valid_kind,
            "name": valid_name,
            "path": str(cfg_file),
            "config": normalized,
        }

    def validate_task_payload(
        self, kind: str, payload: Dict[str, Any] | str
    ) -> Dict[str, Any]:
        valid_kind = validate_task_kind(kind)
        data = json.loads(payload) if isinstance(payload, str) else payload
        if not isinstance(data, dict):
            raise ValueError("配置顶层必须是 JSON 对象")
        _, cfg_cls = TASK_META[valid_kind]
        try:
            loaded = cfg_cls.load(data)
            if loaded is None:
                # 触发精确字段级 Pydantic 校验错误信息
                cfg_cls.model_validate(data)
                raise ValueError("配置校验失败：未匹配到有效配置版本")
            cfg, _ = loaded
            return cfg.to_jsonable()
        except ValidationError as exc:
            raise ValueError(_format_validation_error(exc)) from exc

    def save_task(
        self, kind: str, name: str, payload: Dict[str, Any] | str
    ) -> Dict[str, Any]:
        valid_kind = validate_task_kind(kind)
        valid_name = validate_task_name(name)
        normalized = self.validate_task_payload(valid_kind, payload)
        cfg_file = self._task_config_path(valid_kind, valid_name)
        cfg_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_file = cfg_file.with_suffix(".json.tmp")
        tmp_file.write_text(
            json.dumps(normalized, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
        )
        os.replace(tmp_file, cfg_file)
        return {
            "kind": valid_kind,
            "name": valid_name,
            "path": str(cfg_file),
            "config": normalized,
        }

    def delete_task(self, kind: str, name: str) -> Dict[str, Any]:
        valid_kind = validate_task_kind(kind)
        valid_name = validate_task_name(name)
        cfg_file = self._task_config_path(valid_kind, valid_name)
        if not cfg_file.is_file():
            raise FileNotFoundError(f"任务配置不存在: {valid_kind}/{valid_name}")
        cfg_file.unlink()
        try:
            next(cfg_file.parent.iterdir())
        except StopIteration:
            cfg_file.parent.rmdir()
        return {"kind": valid_kind, "name": valid_name, "deleted": True}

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
                raise ValueError("未检测到已开启的 Windows 系统代理或环境变量代理")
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
        path = self.logs_dir / filename
        if not path.is_file():
            return {
                "file": filename,
                "path": str(path),
                "exists": False,
                "content": "",
                "line_count": 0,
            }
        all_lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        tail = all_lines[-safe_lines:]
        return {
            "file": filename,
            "path": str(path),
            "exists": True,
            "content": "\n".join(tail),
            "line_count": len(tail),
            "total_lines": len(all_lines),
        }

    def get_overview(self, task_name: Optional[str] = None) -> Dict[str, Any]:
        all_tasks = self.list_tasks()
        counts = {"automation": 0, "signer": 0, "monitor": 0}
        for item in all_tasks:
            counts[item["kind"]] += 1
        return {
            "project_dir": str(self.project_dir),
            "workdir": str(self.workdir),
            "account": self.account,
            "session_ok": has_saved_session(self.session_dir, self.account),
            "proxy": self.get_proxy_status(run_test=False),
            "autostart": self.get_autostart_status(task_name or self.default_task),
            "task_counts": counts,
            "tasks": all_tasks,
            "log_files": list(ALLOWED_LOG_FILES),
        }

    def fetch_dialogs(self, limit: int = 40) -> List[Dict[str, Any]]:
        """只读获取最近 Telegram 对话与论坛话题 ID（优先用 session_string + in_memory 避免锁冲突）。"""
        safe_limit = max(1, min(int(limit or 40), 100))
        session_str = os.environ.get("TG_SESSION_STRING")
        ss_file = self.session_dir / f"{self.account}.session_string"
        if not session_str and ss_file.is_file():
            session_str = ss_file.read_text(encoding="utf-8").strip()

        if not session_str:
            if not has_saved_session(self.session_dir, self.account):
                raise RuntimeError(
                    f"未检测到已登录会话 ({self.account})，请先在 TGLotterySetup.exe 中完成扫码登录。"
                )
            if read_running_pid(self.workdir, self.default_task) is not None:
                raise RuntimeError(
                    "后台守护进程正在使用本地 .session 文件且缺少 .session_string，请先停止后台进程或重新登录一次。"
                )

        async def _query() -> List[Dict[str, Any]]:
            from tg_signer.core import Client as TgClient

            api_id, api_hash = get_api_config()
            proxy = get_proxy(workdir=self.workdir)
            client_kwargs: Dict[str, Any] = {
                "api_id": api_id,
                "api_hash": api_hash,
                "proxy": proxy,
                "no_updates": True,
            }
            if session_str:
                client_kwargs["session_string"] = session_str
                client_kwargs["in_memory"] = True
                client_name = f"{self.account}_gui_readonly"
            else:
                client_kwargs["workdir"] = self.session_dir
                client_name = self.account

            app = TgClient(client_name, **client_kwargs)
            results: List[Dict[str, Any]] = []
            async with app:
                async for dialog in app.get_dialogs(limit=safe_limit):
                    chat = dialog.chat
                    is_forum = chat_has_forum_topics(chat)
                    topics: List[Dict[str, Any]] = []
                    if is_forum:
                        try:
                            async for topic in app.get_forum_topics(chat.id, limit=30):
                                topics.append(
                                    {
                                        "id": topic.id,
                                        "title": topic.name or f"话题 {topic.id}",
                                        "closed": bool(
                                            getattr(topic, "is_closed", False)
                                        ),
                                        "pinned": bool(
                                            getattr(topic, "is_pinned", False)
                                        ),
                                    }
                                )
                        except Exception:  # noqa: BLE001
                            topics = []
                    title = (
                        chat.title
                        or " ".join(
                            part
                            for part in (
                                getattr(chat, "first_name", None),
                                getattr(chat, "last_name", None),
                            )
                            if part
                        )
                        or str(chat.id)
                    )
                    results.append(
                        {
                            "id": chat.id,
                            "title": title,
                            "username": f"@{chat.username}" if chat.username else "",
                            "type": str(getattr(chat.type, "name", chat.type)),
                            "is_forum": is_forum,
                            "topics": topics,
                        }
                    )
            return results

        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            return loop.run_until_complete(_query())
        finally:
            try:
                loop.close()
            except Exception:  # noqa: BLE001
                pass
