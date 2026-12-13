import asyncio
import contextlib
import json
import logging
import random
import re
from collections import OrderedDict, defaultdict
from datetime import datetime, timedelta, timezone
from datetime import time as dt_time
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Optional, Tuple, Union
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from croniter import CroniterBadCronError, croniter
from pyrogram import errors, filters
from pyrogram.handlers import EditedMessageHandler, MessageHandler
from pyrogram.methods.utilities.idle import idle
from pyrogram.types import Message

from tg_signer.config import (
    AutomationConfig,
    FilterConfig,
    HandlerConfig,
    MessageTriggerConfig,
    RuleConfig,
    TimerTriggerConfig,
    TriggerConfig,
)
from tg_signer.core import BaseUserWorker, get_now

from .handlers import (
    get_handler,
    list_handlers,
    load_plugins,
    register_builtin_handlers,
)
from .models import AutomationContext, Event, RuleStateStore

logger = logging.getLogger("tg-signer")

_TIME_WINDOW_RE = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$")
_UTC8_FALLBACK_TZS = {"Asia/Shanghai", "Asia/Chongqing", "Asia/Harbin", "Asia/Urumqi", "PRC"}


def parse_time_window(spec: str) -> Tuple[dt_time, dt_time]:
    match = _TIME_WINDOW_RE.match(spec)
    if not match:
        raise ValueError(f"时间窗口格式无效: {spec!r}")
    sh, sm, eh, em = (int(g) for g in match.groups())
    if not (0 <= sh <= 23 and 0 <= sm <= 59 and 0 <= eh <= 23 and 0 <= em <= 59):
        raise ValueError(f"时间窗口小时或分钟越界: {spec!r}")
    return dt_time(sh, sm), dt_time(eh, em)


def get_now_in_timezone(
    tz_name: Optional[str] = None, now: Optional[datetime] = None
) -> datetime:
    current = now if now is not None else get_now()
    if not tz_name:
        return current
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        if tz_name in _UTC8_FALLBACK_TZS:
            tz = timezone(timedelta(hours=8), name=tz_name)
        else:
            raise ValueError(f"未知时区: {tz_name}") from exc
    if current.tzinfo is None:
        return current.replace(tzinfo=tz)
    return current.astimezone(tz)


def seconds_until_window_change(
    now: datetime, windows: List[str], tz_name: Optional[str] = None
) -> Tuple[bool, float]:
    if not windows:
        return True, 0.0
    local_dt = get_now_in_timezone(tz_name, now)
    today = local_dt.date()
    tzinfo = local_dt.tzinfo

    intervals: List[Tuple[datetime, datetime]] = []
    for spec in windows:
        start_t, end_t = parse_time_window(spec)
        if start_t == end_t:
            return True, 86400.0
        for day_offset in (-1, 0, 1):
            base_day = today + timedelta(days=day_offset)
            s_dt = datetime.combine(base_day, start_t, tzinfo=tzinfo)
            end_day = base_day if start_t < end_t else base_day + timedelta(days=1)
            e_dt = datetime.combine(end_day, end_t, tzinfo=tzinfo)
            intervals.append((s_dt, e_dt))

    intervals.sort(key=lambda item: item[0])
    merged: List[Tuple[datetime, datetime]] = []
    for s_dt, e_dt in intervals:
        if merged and s_dt <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e_dt))
        else:
            merged.append((s_dt, e_dt))

    for s_dt, e_dt in merged:
        if s_dt <= local_dt < e_dt:
            return True, max(0.0, (e_dt - local_dt).total_seconds())

    for s_dt, _ in merged:
        if s_dt > local_dt:
            return False, max(0.0, (s_dt - local_dt).total_seconds())

    return False, 60.0


def is_within_time_windows(
    now: datetime, windows: Optional[List[str]], tz_name: Optional[str] = None
) -> bool:
    if not windows:
        return True
    active, _ = seconds_until_window_change(now, windows, tz_name=tz_name)
    return active


class UserAutomation(BaseUserWorker[AutomationConfig]):
    """规则驱动的自动化执行器。

    核心流程：
    1) 载入规则配置；
    2) 监听消息事件 + 启动定时循环；
    3) 按规则触发并串行执行 handler 链。
    """

    _workdir = ".signer"
    _tasks_dir = "automations"
    cfg_cls = AutomationConfig

    def __init__(self, *args, **kwargs):
        on_status_change: Optional[Callable[[str, str], None]] = kwargs.pop(
            "on_status_change", None
        )
        super().__init__(*args, **kwargs)
        self._on_status_change = on_status_change
        self.state = RuleStateStore(self.state_file, logger)
        self._tick_seconds = 1.0
        self._handlers_registered = False
        self._msg_handler = MessageHandler(self.on_message, filters.all)
        self._edited_msg_handler = EditedMessageHandler(
            self.on_edited_message, filters.all
        )
        # 按 chat_id -> message_id 缓存最近消息，供后续 wait_for/复杂 handler 复用。
        self._message_cache: dict[int, OrderedDict[int, Message]] = defaultdict(
            OrderedDict
        )
        self._message_cache_limit = 200
        # 推送与主动轮询共享的已见消息去重集合，防止同一条消息重复触发。
        self._seen_message_ids: OrderedDict[Tuple[int, int], None] = OrderedDict()
        self._seen_message_limit = 1000

    def _notify_status(self, state: str, detail: str = "") -> None:
        if self._on_status_change is None:
            return
        try:
            self._on_status_change(state, detail)
        except Exception:  # noqa: BLE001
            pass

    def _ensure_message_handlers(self) -> None:
        dispatcher = getattr(self.app, "dispatcher", None)
        groups = getattr(dispatcher, "groups", None)
        if isinstance(groups, dict):
            registered = [h for handlers in groups.values() for h in handlers]
            if self._msg_handler not in registered:
                self.app.add_handler(self._msg_handler)
            if self._edited_msg_handler not in registered:
                self.app.add_handler(self._edited_msg_handler)
            return
        if not self._handlers_registered:
            self.app.add_handler(self._msg_handler)
            self.app.add_handler(self._edited_msg_handler)
            self._handlers_registered = True

    def ensure_ctx(self):
        return {}

    @property
    def state_file(self) -> Path:
        return self.task_dir / "state.json"

    @property
    def handlers_dir(self) -> Path:
        return self.workdir / "handlers"

    def _config_candidates(self) -> List[Path]:
        # JSON 优先，其次 YAML，符合当前产品决策。
        return [
            self.task_dir / "config.json",
            self.task_dir / "config.yaml",
            self.task_dir / "config.yml",
        ]

    def _resolve_config_file(self) -> Path:
        # 返回第一个存在的配置文件；若都不存在，则返回默认 JSON 路径。
        for path in self._config_candidates():
            if path.exists():
                return path
        return self._config_candidates()[0]

    def _read_config_payload(self, path: Path) -> Dict[str, object]:
        if path.suffix in {".yml", ".yaml"}:
            try:
                import yaml  # type: ignore
            except ModuleNotFoundError as exc:
                raise ValueError("未安装pyyaml，无法读取YAML配置") from exc
            with open(path, "r", encoding="utf-8") as fp:
                payload = yaml.safe_load(fp) or {}
            if not isinstance(payload, dict):
                raise ValueError("YAML配置必须是字典结构")
            return payload
        with open(path, "r", encoding="utf-8") as fp:
            return json.load(fp)

    def load_config(
        self, cfg_cls: Optional[type[AutomationConfig]] = None
    ) -> AutomationConfig:  # type: ignore[override]
        cfg_cls = cfg_cls or self.cfg_cls
        config_path = self._resolve_config_file()
        self.log(f"读取自动化配置: {config_path}", level="DEBUG")
        if not config_path.exists():
            self.log("配置文件不存在，生成模板配置", level="INFO")
            config = self.reconfig()
        else:
            payload = self._read_config_payload(config_path)
            loaded = cfg_cls.load(payload)
            if loaded is None:
                raise ValueError(f"无法解析配置: {config_path}")
            config, from_old = loaded
            if config_path.suffix in {".yml", ".yaml"}:
                self.config = config
                self.log(
                    f"配置加载完成: rules={len(config.rules)} (yaml)", level="INFO"
                )
                return config
            if config_path.suffix == ".json" and from_old:
                self.write_config(config)
                self.log("检测到旧版配置并已自动迁移为当前结构", level="INFO")
        self.config = config
        self.log(f"配置加载完成: rules={len(config.rules)}", level="INFO")
        return config

    def export(self):  # type: ignore[override]
        config_path = self._resolve_config_file()
        if not config_path.exists():
            raise FileNotFoundError(f"配置不存在: {config_path}")
        with open(config_path, "r", encoding="utf-8") as fp:
            return fp.read()

    def ask_for_config(self) -> AutomationConfig:
        return self.template_config()

    def template_config(self) -> AutomationConfig:
        return AutomationConfig(
            rules=[
                RuleConfig(
                    id="demo_message_reply",
                    enabled=True,
                    triggers=[
                        MessageTriggerConfig(
                            type="message",
                            params={
                                "chat_id": "@channel_or_user",
                                "from_user_ids": None,
                                "reply_to_me": False,
                            },
                        )
                    ],
                    filters=FilterConfig(
                        text_rule="contains",
                        text_value="关键词",
                        ignore_case=True,
                    ),
                    handlers=[
                        HandlerConfig(
                            handler="send_text",
                            params={"text": "自动回复"},
                        )
                    ],
                    vars={},
                )
            ]
        )

    async def run(
        self,
        num_of_dialogs: int = 20,
        folder: Optional[str] = None,
    ):
        if self.user is None:
            await self.login(num_of_dialogs, print_chat=True, folder=folder)

        cfg = self.load_config(self.cfg_cls)
        if cfg.requires_ai:
            self.ensure_ai_cfg()
        self._configure_client_performance(cfg)

        register_builtin_handlers()
        load_plugins(self.handlers_dir, logger)
        self.log(f"已注册 handlers 数量: {len(list(list_handlers()))}", level="INFO")

        self._ensure_message_handlers()

        if not cfg.active_windows:
            # startup trigger 每条规则只在进程启动后执行一次。
            startup_tasks = [
                asyncio.create_task(self.run_startup(rule))
                for rule in cfg.rules
                if rule.enabled and self._has_trigger(rule, "startup")
            ]
            self.log(f"startup 任务数: {len(startup_tasks)}", level="DEBUG")
            # timer trigger 统一由轮询调度循环驱动。
            timer_task = asyncio.create_task(self.timer_loop())
            async with self.app:
                poll_task: Optional[asyncio.Task] = None
                if cfg.poll_interval_seconds:
                    poll_task = asyncio.create_task(
                        self._poll_target_messages_loop(cfg)
                    )
                try:
                    self.log("开始自动化运行...")
                    self._notify_status("monitoring", "实时监听中（全天候）")
                    await idle()
                finally:
                    if poll_task is not None:
                        poll_task.cancel()
                        with contextlib.suppress(asyncio.CancelledError):
                            await poll_task
            for task in startup_tasks:
                task.cancel()
            timer_task.cancel()
            return

        windows_label = ", ".join(cfg.active_windows)
        tz_label = cfg.timezone or "本地时区"
        self.log(
            f"已启用时间窗口监控模式 ({tz_label}): {windows_label}",
            level="INFO",
        )
        startup_done = False
        while True:
            active, wait_secs = seconds_until_window_change(
                get_now(), cfg.active_windows, tz_name=cfg.timezone
            )
            if not active:
                self._notify_status("sleeping", f"休眠等待下个窗口 ({windows_label})")
                self.log(
                    f"当前不在监控时间段内（窗口: {windows_label}），休眠至下次窗口开启（约 {int(wait_secs)} 秒后）",
                    level="INFO",
                )
                while True:
                    active, wait_secs = seconds_until_window_change(
                        get_now(), cfg.active_windows, tz_name=cfg.timezone
                    )
                    if active:
                        break
                    await asyncio.sleep(min(max(wait_secs, 0.2), 30.0))

            self._ensure_message_handlers()
            startup_tasks: list[asyncio.Task] = []
            timer_task = asyncio.create_task(self.timer_loop())
            try:
                async with self.app:
                    poll_task = (
                        asyncio.create_task(self._poll_target_messages_loop(cfg))
                        if cfg.poll_interval_seconds
                        else None
                    )
                    try:
                        self._notify_status("monitoring", f"实时监听中 ({windows_label})")
                        self.log(
                            f"进入监控时间窗口（{windows_label}），开始实时监听...",
                            level="INFO",
                        )
                        if not startup_done:
                            startup_tasks = [
                                asyncio.create_task(self.run_startup(rule))
                                for rule in cfg.rules
                                if rule.enabled and self._has_trigger(rule, "startup")
                            ]
                            startup_done = True
                        while True:
                            active, wait_secs = seconds_until_window_change(
                                get_now(), cfg.active_windows, tz_name=cfg.timezone
                            )
                            if not active:
                                break
                            await asyncio.sleep(min(max(wait_secs, 0.2), 15.0))
                    finally:
                        if poll_task is not None:
                            poll_task.cancel()
                            with contextlib.suppress(asyncio.CancelledError):
                                await poll_task
                self._notify_status("sleeping", f"窗口已结束，休眠中 ({windows_label})")
                self.log("监控窗口已结束，已断开 Telegram 连接并进入休眠", level="INFO")
            finally:
                for task in startup_tasks:
                    task.cancel()
                timer_task.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await timer_task

    def _configure_client_performance(self, cfg: AutomationConfig) -> None:
        # 关闭无用的论坛话题元数据拉取，避免每条群消息解析时触发阻塞的 GetForumTopicsByID RPC。
        if hasattr(self.app, "fetch_topics"):
            self.app.fetch_topics = False
        needs_replies = any(
            trigger.type == "message"
            and (
                trigger.params.reply_to_me
                or trigger.params.reply_to_message_id is not None
            )
            for rule in cfg.rules
            if rule.enabled
            for trigger in rule.triggers
        )
        if hasattr(self.app, "fetch_replies"):
            self.app.fetch_replies = needs_replies
        self.log(
            f"客户端解析优化: fetch_topics=False, fetch_replies={needs_replies}",
            level="INFO",
        )

    def _mark_message_seen(self, chat_id: int, message_id: int) -> bool:
        key = (chat_id, message_id)
        if key in self._seen_message_ids:
            self._seen_message_ids.move_to_end(key)
            return False
        self._seen_message_ids[key] = None
        while len(self._seen_message_ids) > self._seen_message_limit:
            self._seen_message_ids.popitem(last=False)
        return True

    def _collect_poll_targets(
        self, cfg: AutomationConfig
    ) -> List[Tuple[Union[int, str], Optional[int]]]:
        targets: List[Tuple[Union[int, str], Optional[int]]] = []
        seen: set[Tuple[Union[int, str], Optional[int]]] = set()
        for rule in cfg.rules:
            if not rule.enabled:
                continue
            for trigger in rule.triggers:
                if trigger.type != "message":
                    continue
                chat_ids: List[Union[int, str]] = list(trigger.params.chat_ids or [])
                if trigger.params.chat_id is not None:
                    chat_ids.append(trigger.params.chat_id)
                if not chat_ids:
                    continue
                thread_ids: List[Optional[int]] = list(
                    trigger.params.message_thread_ids or []
                )
                if trigger.params.message_thread_id is not None:
                    thread_ids.append(trigger.params.message_thread_id)
                if not thread_ids:
                    thread_ids = [None]
                for cid in chat_ids:
                    for tid in thread_ids:
                        pair = (cid, tid)
                        if pair not in seen:
                            seen.add(pair)
                            targets.append(pair)
        return targets

    def _is_message_recent(self, message: Message, max_age_seconds: int) -> bool:
        msg_date = getattr(message, "date", None)
        if not isinstance(msg_date, datetime):
            return False
        now = get_now()
        if msg_date.tzinfo is None and now.tzinfo is not None:
            local_tz = datetime.now().astimezone().tzinfo
            msg_date = msg_date.replace(tzinfo=local_tz)
        elif msg_date.tzinfo is not None and now.tzinfo is None:
            now = now.replace(tzinfo=msg_date.tzinfo)
        return (now - msg_date).total_seconds() <= max_age_seconds

    async def _poll_target_once(
        self,
        chat_id: Union[int, str],
        thread_id: Optional[int],
        *,
        max_age_seconds: int,
        limit: int = 3,
        timeout: float = 8.0,
    ) -> int:
        async def _fetch() -> List[Message]:
            items: List[Message] = []
            if thread_id is not None:
                async for msg in self.app.get_discussion_replies(
                    chat_id, thread_id, limit=limit
                ):
                    items.append(msg)
            else:
                async for msg in self.app.get_chat_history(chat_id, limit=limit):
                    items.append(msg)
            return items

        messages = await asyncio.wait_for(_fetch(), timeout=timeout)
        dispatched = 0
        for msg in reversed(messages):
            if msg.chat is None:
                continue
            if not self._mark_message_seen(msg.chat.id, msg.id):
                continue
            if not self._is_message_recent(msg, max_age_seconds):
                continue
            self.log(
                f"主动轮询兜底捕获新消息: chat={msg.chat.id}, "
                f"thread={getattr(msg, 'message_thread_id', None)}, msg_id={msg.id}",
                level="INFO",
            )
            await self._handle_message_event(
                msg, event_type="message", _already_marked=True
            )
            dispatched += 1
        return dispatched

    async def _poll_target_messages_loop(self, cfg: AutomationConfig) -> None:
        interval = cfg.poll_interval_seconds
        if not interval:
            return
        targets = self._collect_poll_targets(cfg)
        if not targets:
            return
        self.log(
            f"已启用主动轮询兜底: targets={targets}, interval={interval}s, max_age={cfg.poll_max_age_seconds}s",
            level="INFO",
        )
        while True:
            flood_wait = 0.0
            results = await asyncio.gather(
                *(
                    self._poll_target_once(
                        cid,
                        tid,
                        max_age_seconds=cfg.poll_max_age_seconds,
                    )
                    for cid, tid in targets
                ),
                return_exceptions=True,
            )
            for (cid, tid), res in zip(targets, results):
                if isinstance(res, asyncio.CancelledError):
                    raise res
                if isinstance(res, errors.FloodWait):
                    wait_sec = float(getattr(res, "value", 0) or 0) + 1.0
                    flood_wait = max(flood_wait, wait_sec)
                    self.log(
                        f"主动轮询触发 FloodWait ({wait_sec:.1f}s): chat={cid}, thread={tid}",
                        level="WARNING",
                    )
                elif isinstance(res, Exception):
                    self.log(
                        f"主动轮询单次失败: chat={cid}, thread={tid}, err={res!r}",
                        level="DEBUG",
                    )
            await asyncio.sleep(max(interval, flood_wait))

    def _has_trigger(self, rule: RuleConfig, trigger_type: str) -> bool:
        return any(trigger.type == trigger_type for trigger in rule.triggers)

    async def run_startup(self, rule: RuleConfig) -> None:
        for index, trigger in enumerate(rule.triggers):
            if trigger.type != "startup":
                continue
            trigger_params = trigger.params
            trigger_id = self._trigger_id(rule, trigger, index)
            self.log(
                f"执行 startup 触发: rule={rule.id}, trigger={trigger_id}",
                level="DEBUG",
            )
            event = Event(
                type="startup",
                chat_id=trigger_params.chat_id,
                message=None,
                now=get_now(),
                trigger_id=trigger_id,
                rule_id=rule.id,
            )
            await self._run_rule(rule, event)

    async def timer_loop(self) -> None:
        self.log(f"timer 轮询启动, tick={self._tick_seconds}s", level="DEBUG")
        while True:
            now = get_now()
            cfg = self.config
            for rule in cfg.rules:
                if not rule.enabled:
                    continue
                for index, trigger in enumerate(rule.triggers):
                    if trigger.type != "timer":
                        continue
                    timer_trigger = trigger
                    trigger_id = self._trigger_id(rule, trigger, index)
                    next_run = self.state.get_trigger_next_run(rule.id, trigger_id)
                    if next_run is None:
                        # 首次见到该 trigger，计算并写入 next_run_at。
                        next_run = self._compute_next_run(timer_trigger, now)
                        if next_run:
                            self.state.set_trigger_next_run(
                                rule.id, trigger_id, next_run
                            )
                            self.state.save()
                            self.log(
                                f"初始化 timer 下次执行: rule={rule.id}, trigger={trigger_id}, next={next_run.isoformat()}",
                                level="DEBUG",
                            )
                        else:
                            self.log(
                                f"timer 未配置 cron/interval: rule={rule.id}, trigger={trigger_id}",
                                level="DEBUG",
                            )
                        continue
                    if now >= next_run:
                        self.log(
                            f"触发 timer: rule={rule.id}, trigger={trigger_id}, due={next_run.isoformat()}",
                            level="DEBUG",
                        )
                        event = Event(
                            type="timer",
                            chat_id=timer_trigger.params.chat_id,
                            message=None,
                            now=now,
                            trigger_id=trigger_id,
                            rule_id=rule.id,
                        )
                        await self._run_rule(rule, event)
                        next_run = self.state.get_trigger_next_run(rule.id, trigger_id)
                        if not next_run or next_run <= now:
                            # 未被 schedule_next 覆盖时，按 trigger 默认策略推导下一次。
                            next_run = self._compute_next_run(timer_trigger, now)
                        self.state.set_trigger_next_run(rule.id, trigger_id, next_run)
                        self.state.set_trigger_last_run(rule.id, trigger_id, now)
                        self.state.save()
                        self.log(
                            f"timer 执行完成: rule={rule.id}, trigger={trigger_id}, next={next_run.isoformat() if next_run else 'None'}",
                            level="DEBUG",
                        )
            await asyncio.sleep(self._tick_seconds)

    async def on_message(self, client, message: Message):
        _ = client
        await self._handle_message_event(message, event_type="message")

    async def on_edited_message(self, client, message: Message):
        _ = client
        await self._handle_message_event(message, event_type="edited_message")

    async def _handle_message_event(
        self, message: Message, event_type: str, *, _already_marked: bool = False
    ) -> None:
        # 消息/编辑消息统一走“触发器匹配 -> 过滤器匹配 -> handler链”三段式流程。
        if (
            event_type == "message"
            and not _already_marked
            and message.chat is not None
            and not self._mark_message_seen(message.chat.id, message.id)
        ):
            return
        self._cache_message(message)
        cfg = self.config
        logged_target_chat = False
        for rule in cfg.rules:
            if not rule.enabled:
                continue
            for index, trigger in enumerate(rule.triggers):
                if trigger.type != "message":
                    continue
                if (
                    event_type == "message"
                    and not logged_target_chat
                    and (trigger.params.chat_id or trigger.params.chat_ids)
                    and self._match_chat(
                        message, trigger.params.chat_id, trigger.params.chat_ids
                    )
                    and (
                        trigger.params.message_thread_id is None
                        and not trigger.params.message_thread_ids
                        or self._match_thread(
                            message,
                            trigger.params.message_thread_id,
                            trigger.params.message_thread_ids,
                        )
                    )
                ):
                    logged_target_chat = True
                    sender = getattr(message, "from_user", None)
                    sender_desc = (
                        f"{sender.id}/@{sender.username}"
                        if sender
                        else getattr(getattr(message, "sender_chat", None), "id", None)
                    )
                    preview = (message.text or message.caption or "").replace("\n", " ")[:40]
                    self.log(
                        f"收到目标群消息: chat={message.chat.id}, thread={getattr(message, 'message_thread_id', None)}, "
                        f"msg_id={message.id}, from={sender_desc}, text={preview!r}",
                        level="INFO",
                    )
                if not self._match_message_trigger(
                    trigger, message, event_type=event_type
                ):
                    continue
                if rule.filters and not self._match_filter(rule.filters, message):
                    continue
                trigger_id = self._trigger_id(rule, trigger, index)
                self.log(
                    f"{event_type}命中规则: rule={rule.id}, trigger={trigger_id}, chat={message.chat.id}",
                    level="DEBUG",
                )
                event = Event(
                    type=event_type,
                    chat_id=message.chat.id,
                    message=message,
                    now=get_now(),
                    trigger_id=trigger_id,
                    rule_id=rule.id,
                )
                await self._run_rule(rule, event)

    def _cache_message(self, message: Message) -> None:
        message_id = message.id
        chat_id = message.chat and message.chat.id
        if chat_id is None:
            return
        cache = self._message_cache[chat_id]
        cache[message_id] = message
        cache.move_to_end(message_id)
        while len(cache) > self._message_cache_limit:
            cache.popitem(last=False)
        self.log(
            f"消息已缓存: chat={chat_id}, message_id={message_id}, cached={len(cache)}",
            level="DEBUG",
        )

    def get_cached_messages(
        self, chat_id: int, limit: Optional[int] = None
    ) -> List[Message]:
        cache = self._message_cache.get(chat_id)
        if not cache:
            return []
        messages = list(cache.values())
        if limit is None or limit <= 0:
            return messages
        return messages[-limit:]

    def _trigger_id(self, rule: RuleConfig, trigger: TriggerConfig, index: int) -> str:
        return trigger.id or f"{rule.id}:{index}"

    def _compute_next_run(
        self, trigger: TimerTriggerConfig, now: datetime
    ) -> Optional[datetime]:
        # timer 支持 cron 或固定间隔，二选一。
        trigger_params = trigger.params
        if trigger_params.cron:
            try:
                it = croniter(trigger_params.cron, start_time=now)
                next_dt: datetime = it.next(ret_type=datetime)
            except CroniterBadCronError:
                self.log(f"cron表达式无效: {trigger_params.cron}", level="WARNING")
                return None
        elif trigger_params.interval_seconds:
            next_dt = now + timedelta(seconds=trigger_params.interval_seconds)
        else:
            return None
        if trigger_params.random_seconds:
            next_dt += timedelta(
                seconds=random.randint(0, trigger_params.random_seconds)
            )
        self.log(
            f"计算下次 timer: cron={trigger_params.cron}, interval={trigger_params.interval_seconds}, next={next_dt.isoformat()}",
            level="DEBUG",
        )
        return next_dt

    def _match_message_trigger(
        self,
        trigger: MessageTriggerConfig,
        message: Message,
        event_type: str = "message",
    ) -> bool:
        trigger_params = trigger.params
        if event_type == "edited_message" and not trigger_params.include_edited:
            return False
        if trigger_params.chat_id or trigger_params.chat_ids:
            if not self._match_chat(
                message, trigger_params.chat_id, trigger_params.chat_ids
            ):
                return False
        if (
            trigger_params.message_thread_id is not None
            or trigger_params.message_thread_ids
        ):
            if not self._match_thread(
                message,
                trigger_params.message_thread_id,
                trigger_params.message_thread_ids,
            ):
                return False
        if trigger_params.from_user_ids:
            if not self._match_user(message, trigger_params.from_user_ids):
                return False
        if trigger_params.reply_to_me:
            if not message.reply_to_message:
                return False
            if not message.reply_to_message.from_user:
                return False
            if not message.reply_to_message.from_user.is_self:
                return False
        if trigger_params.reply_to_message_id:
            if not message.reply_to_message:
                return False
            if message.reply_to_message.id != trigger_params.reply_to_message_id:
                return False
        if trigger_params.time_windows:
            tz_name = trigger_params.timezone or getattr(
                getattr(self, "_config", None), "timezone", None
            )
            if not is_within_time_windows(
                get_now(), trigger_params.time_windows, tz_name=tz_name
            ):
                return False
        return True

    def _match_filter(self, filter_cfg: FilterConfig, message: Message) -> bool:
        if filter_cfg.chat_id or filter_cfg.chat_ids:
            if not self._match_chat(message, filter_cfg.chat_id, filter_cfg.chat_ids):
                return False
        if (
            filter_cfg.message_thread_id is not None
            or filter_cfg.message_thread_ids
        ):
            if not self._match_thread(
                message,
                filter_cfg.message_thread_id,
                filter_cfg.message_thread_ids,
            ):
                return False
        if filter_cfg.from_user_ids:
            if not self._match_user(message, filter_cfg.from_user_ids):
                return False
        if filter_cfg.time_windows:
            tz_name = filter_cfg.timezone or getattr(
                getattr(self, "_config", None), "timezone", None
            )
            if not is_within_time_windows(
                get_now(), filter_cfg.time_windows, tz_name=tz_name
            ):
                return False
        text = message.text or message.caption or ""
        rule = filter_cfg.text_rule
        value = filter_cfg.text_value or ""
        if rule != "all" and not value:
            return False
        if rule == "all":
            return True
        if rule == "exact":
            if filter_cfg.ignore_case:
                return text.lower() == value.lower()
            return text == value
        if rule == "contains":
            if filter_cfg.ignore_case:
                return value.lower() in text.lower()
            return value in text
        if rule == "regex":
            flags = 0 if not filter_cfg.ignore_case else re.IGNORECASE
            return re.search(value, text, flags=flags) is not None
        return False

    def _match_thread(
        self,
        message: Message,
        message_thread_id: Optional[int],
        message_thread_ids: Optional[List[int]],
    ) -> bool:
        targets: List[int] = list(message_thread_ids or [])
        if message_thread_id is not None:
            targets.append(message_thread_id)
        if not targets:
            return True
        msg_thread_id = getattr(message, "message_thread_id", None)
        if msg_thread_id is None:
            msg_thread_id = getattr(message, "reply_to_top_message_id", None)
        return msg_thread_id in targets

    def _match_user(
        self, message: Message, from_user_ids: Iterable[Union[int, str]]
    ) -> bool:
        if not message.from_user:
            return True
        normalized = {
            self._normalize_user_id(item) for item in from_user_ids if item is not None
        }
        user_id = message.from_user.id
        username = message.from_user.username
        if user_id in normalized:
            return True
        if username and username.lower().strip("@") in normalized:
            return True
        if "me" in normalized and message.from_user.is_self:
            return True
        return False

    def _normalize_user_id(self, value: Union[int, str]) -> Union[int, str]:
        if isinstance(value, str):
            if value in {"me", "self"}:
                return "me"
            return value.lower().strip("@")
        return value

    def _match_chat(
        self,
        message: Message,
        chat_id: Optional[Union[int, str]],
        chat_ids: Optional[List[Union[int, str]]],
    ) -> bool:
        if chat_ids is None:
            chat_ids = []
        if chat_id is not None:
            chat_ids = list(chat_ids) + [chat_id]
        if not chat_ids:
            return True
        for target in chat_ids:
            if isinstance(target, int) and message.chat.id == target:
                return True
            if isinstance(target, str):
                target_norm = target.strip("@")
                if message.chat.username == target_norm:
                    return True
        return False

    async def _run_rule(self, rule: RuleConfig, event: Event) -> None:
        # 规则级变量 = 配置初始变量 + 持久化状态变量（后者覆盖前者）。
        ctx_vars = {**rule.vars, **self.state.get_rule_vars(rule.id)}
        self.log(
            f"开始执行规则: rule={rule.id}, trigger={event.trigger_id}, type={event.type}",
            level="DEBUG",
        )
        ctx = AutomationContext(
            vars=ctx_vars,
            state=self.state,
            client=self.app,
            logger=logger,
            worker=self,
            workdir=self.workdir,
        )
        for handler_cfg in rule.handlers:
            handler = get_handler(handler_cfg.handler)
            if not handler:
                self.log(f"未找到handler: {handler_cfg.handler}", level="WARNING")
                break
            try:
                self.log(
                    f"执行 handler: rule={rule.id}, handler={handler_cfg.handler}",
                    level="DEBUG",
                )
                result = await handler(event, ctx, handler_cfg.params or {})
                self.log(
                    f"handler 结果: rule={rule.id}, handler={handler_cfg.handler}, result={result}",
                    level="DEBUG",
                )
            except Exception as exc:  # noqa: BLE001
                self.log(
                    f"handler执行失败: {handler_cfg.handler} ({exc})", level="ERROR"
                )
                break
            if result in {"stop", "defer"}:
                # stop/defer 都会中断后续 handler。
                break
        self.state.set_rule_vars(rule.id, ctx.vars)
        self.state.save()
        self.log(
            f"规则执行结束并持久化变量: rule={rule.id}, keys={list(ctx.vars.keys())}",
            level="DEBUG",
        )
