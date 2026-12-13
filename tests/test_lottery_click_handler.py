import logging
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest
from pydantic import ValidationError
from pyrogram import errors
from pyrogram.enums import ChatType
from pyrogram.types import (
    Chat,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)

from tg_signer.automation.engine import (
    UserAutomation,
    is_within_time_windows,
    seconds_until_window_change,
)
from tg_signer.automation.handlers import click_inline_button
from tg_signer.automation.models import AutomationContext, Event, RuleStateStore
from tg_signer.config import (
    AutomationConfig,
    FilterConfig,
    HandlerConfig,
    MessageTriggerConfig,
    RuleConfig,
)


class FakeCallbackClient:
    def __init__(self, outcomes):
        self.outcomes = list(outcomes)
        self.calls = []

    async def request_callback_answer(
        self, chat_id, message_id, callback_data, timeout=10.0
    ):
        self.calls.append(
            {
                "chat_id": chat_id,
                "message_id": message_id,
                "callback_data": callback_data,
                "timeout": timeout,
            }
        )
        outcome = self.outcomes.pop(0)
        if isinstance(outcome, BaseException):
            raise outcome
        return SimpleNamespace(message=outcome)


def make_ctx(tmp_path, client, vars_dict=None):
    state = RuleStateStore(tmp_path / "state.json", logging.getLogger("test"))
    return AutomationContext(
        vars={} if vars_dict is None else dict(vars_dict),
        state=state,
        client=client,
        logger=logging.getLogger("test"),
        worker=SimpleNamespace(),
        workdir=tmp_path,
    )


def make_lottery_message(
    *,
    chat_id=-1001111111111,
    message_id=101,
    caption="电量小礼包\n活动 #74 · 参与中",
    button_text="🎁 参与抽奖",
    callback_data="join_74",
    message_thread_id=88,
):
    chat = Chat(type=ChatType.FORUM, id=chat_id, title="示例抽奖群")
    markup = InlineKeyboardMarkup(
        [[InlineKeyboardButton(text=button_text, callback_data=callback_data)]]
    )
    msg = Message(
        id=message_id,
        chat=chat,
        text=None,
        caption=caption,
        reply_markup=markup,
    )
    msg.message_thread_id = message_thread_id
    return msg


def make_event(message):
    return Event(
        type="message",
        chat_id=message.chat.id,
        message=message,
        now=datetime(2026, 11, 29, 22, 0, tzinfo=timezone(timedelta(hours=8))),
        trigger_id="t1",
        rule_id="auto_join_lottery",
    )


@pytest.mark.asyncio
async def test_click_inline_button_photo_caption_success(tmp_path):
    client = FakeCallbackClient(
        ["✅ 成功参与本期抽奖！中奖后在机器人私聊发放兑换码。"]
    )
    ctx = make_ctx(tmp_path, client)
    msg = make_lottery_message()
    res = await click_inline_button(
        make_event(msg),
        ctx,
        {"button_text": "参与抽奖", "dedup_regex": r"活动\s*#(\d+)"},
    )

    assert res == "continue"
    assert len(client.calls) == 1
    assert client.calls[0]["chat_id"] == -1001111111111
    assert client.calls[0]["message_id"] == 101
    assert client.calls[0]["callback_data"] == "join_74"
    assert ctx.vars["click_status"] == "success"
    assert "成功参与本期抽奖" in ctx.vars["click_result"]
    assert ctx.vars["clicked_button"] == "🎁 参与抽奖"
    assert ctx.vars["activity_id"] == "74"


@pytest.mark.asyncio
async def test_click_inline_button_failed_popup(tmp_path):
    client = FakeCallbackClient(["本期报名已结束或尚未发布。"])
    ctx = make_ctx(tmp_path, client)
    msg = make_lottery_message()
    res = await click_inline_button(make_event(msg), ctx, {"button_text": "参与抽奖"})

    assert res == "continue"
    assert ctx.vars["click_status"] == "failed"
    assert "已结束" in ctx.vars["click_result"]


@pytest.mark.asyncio
async def test_click_inline_button_dedup_message_and_cross_group_activity(tmp_path):
    # 第一群失败时，第二群同活动 #74 仍应尝试点击；第二群成功后，同活动应被去重跳过。
    client = FakeCallbackClient(
        [
            "本期报名已结束或尚未发布。",
            "✅ 成功参与本期抽奖！",
            "✅ 不应再被触发",
        ]
    )
    ctx = make_ctx(tmp_path, client)
    params = {
        "button_text": "参与抽奖",
        "dedup_message": True,
        "dedup_regex": r"活动\s*#(\d+)",
        "dedup_on_success_only": True,
        "stop_on_skip": True,
    }

    msg_g1 = make_lottery_message(chat_id=-1001, message_id=10, caption="活动 #74")
    assert await click_inline_button(make_event(msg_g1), ctx, params) == "continue"
    assert ctx.vars["click_status"] == "failed"

    # 同一消息禁止重复点击
    assert await click_inline_button(make_event(msg_g1), ctx, params) == "stop"

    # 群 2 同活动 #74 仍可尝试并成功
    msg_g2 = make_lottery_message(chat_id=-1002, message_id=20, caption="活动 #74")
    assert await click_inline_button(make_event(msg_g2), ctx, params) == "continue"
    assert ctx.vars["click_status"] == "success"

    # 群 3 同活动 #74 已被成功参与过，应跳过
    msg_g3 = make_lottery_message(chat_id=-1003, message_id=30, caption="活动 #74")
    assert await click_inline_button(make_event(msg_g3), ctx, params) == "stop"
    assert len(client.calls) == 2


@pytest.mark.asyncio
async def test_click_inline_button_retry_and_bad_request(tmp_path):
    client = FakeCallbackClient([TimeoutError("timeout"), "✅ 成功参与本期抽奖！"])
    ctx = make_ctx(tmp_path, client)
    msg = make_lottery_message()
    res = await click_inline_button(
        make_event(msg),
        ctx,
        {"button_text": "参与抽奖", "max_retries": 2, "retry_interval_seconds": 0.01},
    )
    assert res == "continue"
    assert len(client.calls) == 2
    assert ctx.vars["click_status"] == "success"

    bad_client = FakeCallbackClient([errors.BadRequest("QUERY_ID_INVALID")])
    bad_ctx = make_ctx(tmp_path, bad_client)
    res2 = await click_inline_button(
        make_event(msg),
        bad_ctx,
        {"button_text": "参与抽奖", "max_retries": 2, "retry_interval_seconds": 0.01},
    )
    assert res2 == "continue"
    assert len(bad_client.calls) == 1
    assert bad_ctx.vars["click_status"] == "error"


@pytest.mark.asyncio
async def test_include_edited_false_blocks_edited_message(tmp_path):
    worker = UserAutomation(
        task_name="t", account="acct", workdir=tmp_path, session_dir=tmp_path
    )
    worker.config = AutomationConfig(
        rules=[
            RuleConfig(
                id="r_no_edit",
                enabled=True,
                triggers=[
                    MessageTriggerConfig(
                        type="message",
                        params={"chat_id": -1001, "include_edited": False},
                    )
                ],
                handlers=[],
            )
        ]
    )
    seen = []

    async def fake_run_rule(rule, event):
        seen.append((rule.id, event.type))

    worker._run_rule = fake_run_rule  # type: ignore[method-assign]
    msg = make_lottery_message(chat_id=-1001, message_id=5)
    await worker.on_message(None, msg)
    await worker.on_edited_message(None, msg)

    assert seen == [("r_no_edit", "message")]


def test_message_thread_id_filtering(tmp_path):
    worker = UserAutomation(
        task_name="t", account="acct", workdir=tmp_path, session_dir=tmp_path
    )
    msg_topic_88 = make_lottery_message(message_thread_id=88)
    msg_topic_99 = make_lottery_message(message_thread_id=99)

    trig = MessageTriggerConfig(
        type="message", params={"chat_id": -1001111111111, "message_thread_ids": [88, 77]}
    )
    assert worker._match_message_trigger(trig, msg_topic_88)
    assert not worker._match_message_trigger(trig, msg_topic_99)

    flt = FilterConfig(message_thread_id=88, text_rule="contains", text_value="活动 #74")
    assert worker._match_filter(flt, msg_topic_88)
    assert not worker._match_filter(flt, msg_topic_99)


def test_time_windows_and_transition_calculations():
    tz_bj = timezone(timedelta(hours=8))
    windows = ["19:55-20:10", "21:55-22:10"]

    t_before = datetime(2026, 11, 29, 19, 54, 50, tzinfo=tz_bj)
    assert not is_within_time_windows(t_before, windows, "Asia/Shanghai")
    assert seconds_until_window_change(t_before, windows, "Asia/Shanghai") == (
        False,
        10.0,
    )

    t_start = datetime(2026, 11, 29, 19, 55, 0, tzinfo=tz_bj)
    assert is_within_time_windows(t_start, windows, "Asia/Shanghai")
    assert seconds_until_window_change(t_start, windows, "Asia/Shanghai") == (
        True,
        900.0,
    )

    t_end = datetime(2026, 11, 29, 20, 10, 0, tzinfo=tz_bj)
    assert not is_within_time_windows(t_end, windows, "Asia/Shanghai")

    t_second = datetime(2026, 11, 29, 21, 58, 0, tzinfo=tz_bj)
    assert is_within_time_windows(t_second, windows, "Asia/Shanghai")

    # 跨零点时间窗
    overnight = ["23:55-00:05"]
    assert is_within_time_windows(
        datetime(2026, 11, 29, 23, 57, 0, tzinfo=tz_bj), overnight, "Asia/Shanghai"
    )
    assert is_within_time_windows(
        datetime(2026, 11, 30, 0, 3, 0, tzinfo=tz_bj), overnight, "Asia/Shanghai"
    )
    assert not is_within_time_windows(
        datetime(2026, 11, 30, 0, 6, 0, tzinfo=tz_bj), overnight, "Asia/Shanghai"
    )


def test_automation_config_rejects_invalid_time_windows():
    with pytest.raises(ValidationError):
        AutomationConfig(active_windows=["25:00-26:00"], rules=[])
    with pytest.raises(ValidationError):
        RuleConfig(
            id="bad",
            triggers=[
                MessageTriggerConfig(
                    type="message",
                    params={"time_windows": ["not-a-window"]},
                )
            ],
            handlers=[HandlerConfig(handler="click_inline_button")],
        )


def test_ensure_message_handlers_reregisters_after_clear(tmp_path):
    worker = UserAutomation(
        task_name="t", account="acct", workdir=tmp_path, session_dir=tmp_path
    )
    worker._ensure_message_handlers()
    assert len(worker.app.dispatcher.groups.get(0, [])) == 2

    # 调用两次不应重复注册
    worker._ensure_message_handlers()
    assert len(worker.app.dispatcher.groups.get(0, [])) == 2

    # 模拟 Kurigram Client.stop(clear_handlers=True) 清空 dispatcher.groups
    worker.app.dispatcher.groups.clear()
    worker._ensure_message_handlers()
    assert len(worker.app.dispatcher.groups.get(0, [])) == 2


@pytest.mark.asyncio
async def test_example_lottery_config_matches_bot_message(tmp_path, monkeypatch):
    import json
    from pathlib import Path
    from pyrogram.types import User
    import tg_signer.automation.engine as engine
    from tg_signer.automation.handlers import register_builtin_handlers

    cfg_path = (
        Path(__file__).resolve().parent.parent / "lottery_config.example.json"
    )
    payload = json.loads(cfg_path.read_text(encoding="utf-8"))
    cfg, _ = AutomationConfig.load(payload)

    worker = UserAutomation(
        task_name="lottery", account="acct", workdir=tmp_path, session_dir=tmp_path
    )
    worker.config = cfg
    register_builtin_handlers()

    client = FakeCallbackClient(["✅ 成功参与本期抽奖！", "✅ 成功参与本期抽奖！"])
    worker.app = client  # type: ignore[assignment]
    sent = []

    async def fake_send_message(chat_id, text, **kwargs):
        sent.append((chat_id, text))

    worker.send_message = fake_send_message  # type: ignore[method-assign]
    monkeypatch.setattr(
        engine,
        "get_now",
        lambda: datetime(2026, 11, 29, 20, 0, 0, tzinfo=timezone(timedelta(hours=8))),
    )

    msg1 = make_lottery_message(
        chat_id=-1001111111111,
        message_id=2001,
        message_thread_id=1001,
        caption=(
            "电量大礼包\n\n抽105个电量大礼包\n\n1. 电量大礼包 × 105\n\n"
            "满 600 人开奖，最晚发布后 60 分钟\n"
            "参与人数：0 / 600  跨群统一计数\n活动 #135 · 参与中"
        ),
    )
    msg1.from_user = User(
        id=999000111, username="example_lottery_bot", first_name="抽奖机器人"
    )

    msg2 = make_lottery_message(
        chat_id=-1002222222222,
        message_id=3001,
        message_thread_id=1002,
        caption=msg1.caption,
    )
    msg2.from_user = msg1.from_user

    await worker.on_message(None, msg1)
    await worker.on_message(None, msg2)

    # 示例配置默认开启跨群活动号去重，第一群成功后第二群同活动 #135 自动跳过
    assert len(client.calls) == 1
    assert client.calls[0]["chat_id"] == -1001111111111
    assert len(sent) == 1
    assert "活动: #135" in sent[0][1]
    assert "状态: success" in sent[0][1]


@pytest.mark.asyncio
async def test_click_inline_button_captures_callback_url(tmp_path):
    class UrlClient:
        async def request_callback_answer(self, **_kwargs):
            return SimpleNamespace(
                message="", url="https://t.me/example_lottery_bot?start=join_136", alert=False
            )

    ctx = make_ctx(tmp_path, UrlClient())
    msg = make_lottery_message(caption="活动 #136")
    res = await click_inline_button(
        make_event(msg),
        ctx,
        {"button_text": "参与抽奖", "dedup_regex": r"活动\s*#(\d+)"},
    )
    assert res == "continue"
    assert ctx.vars["click_url"] == "https://t.me/example_lottery_bot?start=join_136"
    assert "https://t.me/example_lottery_bot?start=join_136" in ctx.vars["click_result"]


@pytest.mark.asyncio
async def test_click_inline_button_concurrent_cross_group_dedup(tmp_path):
    import asyncio

    class SlowClient:
        def __init__(self, outcomes):
            self.outcomes = list(outcomes)
            self.calls = []

        async def request_callback_answer(self, chat_id, message_id, callback_data, timeout=10.0):
            await asyncio.sleep(0.05)
            self.calls.append((chat_id, message_id))
            return SimpleNamespace(message=self.outcomes.pop(0), url="", alert=False)

    # Case A: 第一群成功后，并发到达的第二群应等待并跳过
    wd_a = tmp_path / "case_a"
    client_a = SlowClient(["✅ 成功参与本期抽奖！", "✅ 不应触发"])
    ctx_a1 = make_ctx(wd_a, client_a)
    ctx_a2 = make_ctx(wd_a, client_a)
    params = {"button_text": "参与抽奖", "dedup_regex": r"活动\s*#(\d+)"}

    m1 = make_lottery_message(chat_id=-1001, message_id=1, caption="活动 #136")
    m2 = make_lottery_message(chat_id=-1002, message_id=2, caption="活动 #136")
    r1, r2 = await asyncio.gather(
        click_inline_button(make_event(m1), ctx_a1, params),
        click_inline_button(make_event(m2), ctx_a2, params),
    )
    assert sorted([r1, r2]) == ["continue", "stop"]
    assert len(client_a.calls) == 1

    # Case B: 第一群失败时，第二群在等待后继续兜底点击
    wd_b = tmp_path / "case_b"
    client_b = SlowClient(["本期报名已结束。", "✅ 成功参与本期抽奖！"])
    ctx_b1 = make_ctx(wd_b, client_b)
    ctx_b2 = make_ctx(wd_b, client_b)
    r3, r4 = await asyncio.gather(
        click_inline_button(make_event(m1), ctx_b1, params),
        click_inline_button(make_event(m2), ctx_b2, params),
    )
    assert [r3, r4] == ["continue", "continue"]
    assert len(client_b.calls) == 2


def test_automation_config_poll_interval_validation():
    cfg = AutomationConfig(
        poll_interval_seconds=3.0,
        poll_max_age_seconds=120,
        rules=[],
    )
    assert cfg.poll_interval_seconds == 3.0
    assert cfg.poll_max_age_seconds == 120

    with pytest.raises(ValidationError):
        AutomationConfig(poll_interval_seconds=0.1, rules=[])
    with pytest.raises(ValidationError):
        AutomationConfig(poll_max_age_seconds=1, rules=[])


def test_configure_client_performance_disables_topics_and_unused_replies(tmp_path):
    worker = UserAutomation(
        task_name="t", account="acct", workdir=tmp_path, session_dir=tmp_path
    )
    worker.app = SimpleNamespace(fetch_topics=True, fetch_replies=True)  # type: ignore[assignment]

    cfg_no_reply = AutomationConfig(
        rules=[
            RuleConfig(
                id="r1",
                triggers=[
                    MessageTriggerConfig(
                        type="message",
                        params={"chat_id": -1001, "message_thread_id": 1001},
                    )
                ],
                handlers=[],
            )
        ]
    )
    worker._configure_client_performance(cfg_no_reply)
    assert worker.app.fetch_topics is False
    assert worker.app.fetch_replies is False

    cfg_need_reply = AutomationConfig(
        rules=[
            RuleConfig(
                id="r2",
                triggers=[
                    MessageTriggerConfig(
                        type="message",
                        params={"chat_id": -1001, "reply_to_me": True},
                    )
                ],
                handlers=[],
            )
        ]
    )
    worker._configure_client_performance(cfg_need_reply)
    assert worker.app.fetch_topics is False
    assert worker.app.fetch_replies is True


@pytest.mark.asyncio
async def test_poll_fallback_catches_missed_message_and_dedups(tmp_path, monkeypatch):
    import tg_signer.automation.engine as engine
    from tg_signer.automation.handlers import register_builtin_handlers

    tz_bj = timezone(timedelta(hours=8))
    now = datetime(2026, 12, 3, 22, 0, 4, tzinfo=tz_bj)
    monkeypatch.setattr(engine, "get_now", lambda: now)

    old_msg = make_lottery_message(
        chat_id=-1001111111111,
        message_id=2001,
        message_thread_id=1001,
        caption="电量大礼包 活动 #143",
    )
    old_msg.date = datetime(2026, 12, 3, 20, 0, 1, tzinfo=tz_bj)

    new_msg = make_lottery_message(
        chat_id=-1001111111111,
        message_id=2002,
        message_thread_id=1001,
        caption="电量小礼包 活动 #144",
    )
    new_msg.date = datetime(2026, 12, 3, 22, 0, 0, tzinfo=tz_bj)

    already_pushed_msg = make_lottery_message(
        chat_id=-1001111111111,
        message_id=2003,
        message_thread_id=1001,
        caption="电量小礼包 活动 #145",
    )
    already_pushed_msg.date = datetime(2026, 12, 3, 22, 0, 2, tzinfo=tz_bj)

    class FakePollClient(FakeCallbackClient):
        def __init__(self, outcomes, replies):
            super().__init__(outcomes)
            self._replies = replies

        async def get_discussion_replies(self, chat_id, message_id, limit=3):
            for item in self._replies[:limit]:
                yield item

    worker = UserAutomation(
        task_name="lottery", account="acct", workdir=tmp_path, session_dir=tmp_path
    )
    worker.config = AutomationConfig(
        poll_interval_seconds=3.0,
        poll_max_age_seconds=120,
        rules=[
            RuleConfig(
                id="auto_join_lottery",
                enabled=True,
                triggers=[
                    MessageTriggerConfig(
                        type="message",
                        params={"chat_id": -1001111111111, "message_thread_id": 1001},
                    )
                ],
                filters=FilterConfig(text_rule="regex", text_value="活动\\s*#"),
                handlers=[
                    HandlerConfig(
                        handler="click_inline_button",
                        params={"button_text": "参与抽奖"},
                    )
                ],
            )
        ],
    )
    register_builtin_handlers()
    client = FakePollClient(
        ["✅ 推送成功", "✅ 轮询兜底成功"],
        [already_pushed_msg, new_msg, old_msg],
    )
    worker.app = client  # type: ignore[assignment]

    # 1) 实时推送先收到 already_pushed_msg
    await worker.on_message(None, already_pushed_msg)
    assert len(client.calls) == 1
    assert client.calls[0]["message_id"] == 2003

    # 2) 轮询兜底：应忽略 old_msg（过期）和 already_pushed_msg（已推送），仅捕获漏掉的 new_msg
    dispatched = await worker._poll_target_once(
        -1001111111111, 1001, max_age_seconds=120
    )
    assert dispatched == 1
    assert len(client.calls) == 2
    assert client.calls[1]["message_id"] == 2002

    # 3) 再次轮询或延迟推送到达都不再重复触发
    assert (
        await worker._poll_target_once(-1001111111111, 1001, max_age_seconds=120) == 0
    )
    await worker.on_message(None, new_msg)
    assert len(client.calls) == 2
