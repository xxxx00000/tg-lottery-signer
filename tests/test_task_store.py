import json

import pytest

from tg_signer.storage.task_store import TaskStore, validate_task_name


def test_task_store_crud_rename_and_traversal_guard(tmp_path):
    store = TaskStore(tmp_path / ".signer")

    # create_if_missing=False must not create files implicitly
    with pytest.raises(FileNotFoundError):
        store.load("automation", "absent")
    assert not (tmp_path / ".signer" / "automations" / "absent").exists()

    saved = store.save(
        "automation",
        "alpha",
        {
            "active_windows": ["09:00-09:15"],
            "timezone": "Asia/Shanghai",
            "rules": [],
        },
    )
    assert saved["name"] == "alpha"
    assert saved["config"]["active_windows"] == ["09:00-09:15"]

    listed = store.list("automation")
    assert len(listed) == 1 and listed[0]["name"] == "alpha"

    renamed = store.rename("automation", "alpha", "beta")
    assert renamed["name"] == "beta"
    with pytest.raises(FileNotFoundError):
        store.load("automation", "alpha")
    assert store.load("automation", "beta")["config"]["timezone"] == "Asia/Shanghai"

    with pytest.raises(ValueError):
        validate_task_name("../evil")
    with pytest.raises(ValueError):
        store.save("signer", "a/b", {})

    deleted = store.delete("automation", "beta")
    assert deleted["deleted"] is True
    assert store.list("automation") == []


def test_task_store_reads_yaml_automation_and_migrates_signer_v2(tmp_path):
    yaml_mod = pytest.importorskip("yaml")
    workdir = tmp_path / ".signer"
    yaml_dir = workdir / "automations" / "yaml_job"
    yaml_dir.mkdir(parents=True)
    yaml_path = yaml_dir / "config.yaml"
    yaml_path.write_text(
        yaml_mod.safe_dump({"active_windows": ["10:00-10:30"], "rules": []}),
        encoding="utf-8",
    )

    store = TaskStore(workdir)
    items = store.list("automation")
    assert len(items) == 1
    assert items[0]["name"] == "yaml_job"
    assert items[0]["format"] == "yaml"
    assert store.resolve_config_path("automation", "yaml_job") == yaml_path

    # Signer V2 migration
    v2_dir = workdir / "signs" / "legacy_sign"
    v2_dir.mkdir(parents=True)
    (v2_dir / "config.json").write_text(
        json.dumps(
            {
                "chats": [{"chat_id": 12345, "sign_text": "/hi"}],
                "sign_at": "0 8 * * *",
            }
        ),
        encoding="utf-8",
    )
    loaded = store.load("signer", "legacy_sign")
    assert loaded["migrated"] is True
    assert loaded["config"]["chats"][0]["actions"][0]["action"] == 1
    assert loaded["config"]["chats"][0]["actions"][0]["text"] == "/hi"
