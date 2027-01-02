import json
from types import SimpleNamespace

import httpx
import pytest

from tg_signer.ai_tools import OpenAIConfigManager
from tg_signer.automation.dedup import ActivityDedupStore
from tg_signer.automation.matcher import match_chat, match_text_rule, match_user
from tg_signer.config import HttpCallback, MatchConfig
from tg_signer.integrations.forwarders import (
    http_api_callback,
    serialize_message_payload,
)


def test_openai_config_manager_has_config_uses_or(tmp_path, monkeypatch):
    mgr = OpenAIConfigManager(tmp_path)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    assert mgr.has_config() is False

    # Env only
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-env")
    assert mgr.has_config() is True

    # File only
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    mgr.save_config(api_key="sk-test-file", model="gpt-4o-mini")
    assert mgr.has_config() is True


@pytest.mark.asyncio
async def test_http_api_callback_does_not_mutate_headers_and_sends_valid_json():
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["headers"] = dict(request.headers)
        captured["body"] = request.content.decode("utf-8")
        return httpx.Response(200, json={"ok": True})

    target = HttpCallback(
        url="https://webhook.example.com/hook",
        headers={"X-Custom": "1"},
    )
    original_headers = dict(target.headers)
    msg = SimpleNamespace(
        id=99, text="hello", __str__=lambda self: "PyroMessage(id=99)"
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        resp = await http_api_callback(target, msg, client=client)

    assert resp.status_code == 200
    assert target.headers == original_headers
    assert "content-type" not in {k.lower() for k in target.headers}
    parsed = json.loads(captured["body"])
    assert parsed["id"] == 99 and parsed["text"] == "hello"

    # Valid JSON string passes through directly
    raw_json = serialize_message_payload('{"a": 1}')
    assert json.loads(raw_json.decode("utf-8")) == {"a": 1}


def test_matcher_case_insensitive_username_none_user_and_bad_regex():
    chat = SimpleNamespace(id=-100123, username="MyGroupName")
    assert match_chat(chat, chat_id="@mygroupname") is True
    assert match_chat(chat, chat_ids=["@OTHER", "@mygroupname"]) is True

    anon_msg = SimpleNamespace(from_user=None)
    assert match_user(anon_msg, from_user_ids=[12345]) is False
    assert match_user(anon_msg, from_user_ids=None) is True

    assert match_text_rule("hello", rule="regex", value="[invalid(") is False
    assert match_text_rule("hello", rule="contains", value=None) is False
    assert match_text_rule("hello", rule="all", value=None) is True

    mc = MatchConfig(chat_id=-1001, rule="regex", rule_value="[invalid(")
    assert mc.match_text("hello") is False
    mc_none = MatchConfig(chat_id=-1001, rule="contains", rule_value=None)
    assert mc_none.match_text("hello") is False


def test_activity_dedup_store_is_bounded():
    store = ActivityDedupStore(max_entries=3)
    store.mark_activity_done("a1")
    store.mark_activity_done("a2")
    store.mark_activity_done("a3")
    store.mark_activity_done("a4")
    assert store.is_activity_done("a1") is False
    assert store.is_activity_done("a2") is True
    assert len(store.snapshot_activities()) == 3
