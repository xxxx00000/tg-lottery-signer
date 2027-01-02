"""Canonical task configuration repository for automation, signer, and monitor."""

import json
import os
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Literal, Optional, Tuple, Union

from pydantic import ValidationError

from tg_signer.common.atomic_io import atomic_write_json
from tg_signer.config import (
    AutomationConfig,
    BaseJSONConfig,
    MonitorConfig,
    SignConfigV3,
)

TaskKind = Literal["automation", "signer", "monitor"]

TASK_META: Dict[str, Tuple[str, type[BaseJSONConfig]]] = {
    "automation": ("automations", AutomationConfig),
    "signer": ("signs", SignConfigV3),
    "monitor": ("monitors", MonitorConfig),
}

SAFE_TASK_NAME_RE = re.compile(r"^[A-Za-z0-9_\-\u4e00-\u9fff]{1,64}$")
_AUTOMATION_FILENAMES = ("config.json", "config.yaml", "config.yml")


def validate_task_kind(kind: str) -> TaskKind:
    if kind not in TASK_META:
        raise ValueError(
            f"不支持的任务类型: {kind!r}（仅支持 automation / signer / monitor）"
        )
    return kind  # type: ignore[return-value]


def validate_task_name(name: str) -> str:
    cleaned = (name or "").strip()
    if not cleaned or not SAFE_TASK_NAME_RE.match(cleaned):
        raise ValueError(
            "任务名称仅支持 1~64 位中文、英文、数字、下划线或短横线，且不能包含路径符号"
        )
    return cleaned


def format_validation_error(exc: ValidationError) -> str:
    parts: List[str] = []
    for err in exc.errors():
        loc = ".".join(str(item) for item in err.get("loc", ()))
        msg = err.get("msg", "校验失败")
        parts.append(f"{loc}: {msg}" if loc else str(msg))
    return "配置校验失败：\n" + "\n".join(parts)


def _read_raw_config(path: Path) -> Tuple[Any, str]:
    suffix = path.suffix.lower()
    text = path.read_text(encoding="utf-8-sig")
    if suffix in {".yaml", ".yml"}:
        try:
            import yaml  # type: ignore
        except ModuleNotFoundError as exc:
            raise ValueError(
                "读取 YAML 配置需要安装 pyyaml (pip install pyyaml)"
            ) from exc
        data = yaml.safe_load(text)
        return data, "yaml"
    return json.loads(text), "json"


class TaskStore:
    """Deep repository encapsulating safe paths, JSON/YAML reads, migrations, and atomic writes."""

    def __init__(self, workdir: Union[str, Path]) -> None:
        self.workdir = Path(workdir)

    def kind_dir(self, kind: str) -> Path:
        valid_kind = validate_task_kind(kind)
        folder_name, _ = TASK_META[valid_kind]
        return self.workdir / folder_name

    def task_dir(self, kind: str, name: str) -> Path:
        return self.kind_dir(kind) / validate_task_name(name)

    def resolve_config_path(self, kind: str, name: str) -> Path:
        valid_kind = validate_task_kind(kind)
        directory = self.task_dir(valid_kind, name)
        if valid_kind == "automation":
            for fname in _AUTOMATION_FILENAMES:
                candidate = directory / fname
                if candidate.is_file():
                    return candidate
        return directory / "config.json"

    def validate(
        self, kind: str, payload: Union[Dict[str, Any], str]
    ) -> Tuple[BaseJSONConfig, bool]:
        valid_kind = validate_task_kind(kind)
        data = json.loads(payload) if isinstance(payload, str) else payload
        if not isinstance(data, dict):
            raise ValueError("配置顶层必须是 JSON 对象")
        _, cfg_cls = TASK_META[valid_kind]
        try:
            loaded = cfg_cls.load(data)
            if loaded is None:
                cfg_cls.model_validate(data)
                raise ValueError("配置校验失败：未匹配到有效配置版本")
            cfg, migrated = loaded
            return cfg, migrated
        except ValidationError as exc:
            raise ValueError(format_validation_error(exc)) from exc

    def summarize(
        self,
        kind: TaskKind,
        name: str,
        path: Path,
        payload: Optional[Dict[str, Any]],
        *,
        running_pid_fn: Optional[Callable[[Path, str], Optional[int]]] = None,
    ) -> Dict[str, Any]:
        stat = path.stat()
        fmt = "yaml" if path.suffix.lower() in {".yaml", ".yml"} else "json"
        summary: Dict[str, Any] = {
            "kind": kind,
            "name": name,
            "path": str(path),
            "format": fmt,
            "updated_at": datetime.fromtimestamp(stat.st_mtime).strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
            "valid": payload is not None,
            "meta": "",
        }
        if not isinstance(payload, dict):
            summary["valid"] = False
            summary["meta"] = "配置解析异常"
            return summary
        if kind == "automation":
            rules = payload.get("rules") or []
            enabled_count = sum(
                1 for r in rules if isinstance(r, dict) and r.get("enabled", True)
            )
            windows = payload.get("active_windows") or []
            win_text = ", ".join(windows) if windows else "全天候"
            poll = payload.get("poll_interval_seconds")
            poll_text = f" · 轮询 {poll}s" if poll else ""
            summary["meta"] = (
                f"{enabled_count}/{len(rules)} 条启用规则 · 窗口: {win_text}{poll_text}"
            )
            if running_pid_fn is not None:
                summary["running_pid"] = running_pid_fn(self.workdir, name)
        elif kind == "signer":
            chats = payload.get("chats") or []
            sign_at = payload.get("sign_at") or "-"
            summary["meta"] = f"{len(chats)} 个目标 · 定时: {sign_at}"
        elif kind == "monitor":
            matches = payload.get("match_cfgs") or []
            summary["meta"] = f"{len(matches)} 条监控规则"
        return summary

    def list(
        self,
        kind: Optional[str] = None,
        *,
        running_pid_fn: Optional[Callable[[Path, str], Optional[int]]] = None,
    ) -> List[Dict[str, Any]]:
        kinds: List[TaskKind] = (
            [validate_task_kind(kind)] if kind else ["automation", "signer", "monitor"]
        )
        items: List[Dict[str, Any]] = []
        for k in kinds:
            root = self.kind_dir(k)
            if not root.is_dir():
                continue
            for entry in sorted(root.iterdir(), key=lambda p: p.name.lower()):
                if not entry.is_dir():
                    continue
                cfg_file = self.resolve_config_path(k, entry.name)
                if not cfg_file.is_file():
                    continue
                payload: Optional[Dict[str, Any]] = None
                try:
                    raw, _ = _read_raw_config(cfg_file)
                    payload = raw if isinstance(raw, dict) else None
                except Exception:  # noqa: BLE001
                    payload = None
                items.append(
                    self.summarize(
                        k,
                        entry.name,
                        cfg_file,
                        payload,
                        running_pid_fn=running_pid_fn,
                    )
                )
        return items

    def load(
        self,
        kind: str,
        name: str,
        *,
        create_if_missing: bool = False,
        default_factory: Optional[Callable[[], BaseJSONConfig]] = None,
        persist_migration: bool = False,
    ) -> Dict[str, Any]:
        valid_kind = validate_task_kind(kind)
        valid_name = validate_task_name(name)
        cfg_file = self.resolve_config_path(valid_kind, valid_name)
        if not cfg_file.is_file():
            if create_if_missing and default_factory is not None:
                cfg = default_factory()
                return self.save(valid_kind, valid_name, cfg.to_jsonable())
            raise FileNotFoundError(f"任务配置不存在: {valid_kind}/{valid_name}")
        raw, fmt = _read_raw_config(cfg_file)
        cfg, migrated = self.validate(valid_kind, raw)
        normalized = cfg.to_jsonable()
        if migrated and persist_migration and fmt == "json":
            atomic_write_json(cfg_file, normalized)
        return {
            "kind": valid_kind,
            "name": valid_name,
            "path": str(cfg_file),
            "format": fmt,
            "migrated": migrated,
            "config": normalized,
        }

    def save(
        self,
        kind: str,
        name: str,
        payload: Union[Dict[str, Any], str, BaseJSONConfig],
    ) -> Dict[str, Any]:
        valid_kind = validate_task_kind(kind)
        valid_name = validate_task_name(name)
        raw = payload.to_jsonable() if isinstance(payload, BaseJSONConfig) else payload
        cfg, migrated = self.validate(valid_kind, raw)
        normalized = cfg.to_jsonable()
        cfg_file = self.task_dir(valid_kind, valid_name) / "config.json"
        atomic_write_json(cfg_file, normalized)
        return {
            "kind": valid_kind,
            "name": valid_name,
            "path": str(cfg_file),
            "format": "json",
            "migrated": migrated,
            "config": normalized,
        }

    def rename(self, kind: str, old_name: str, new_name: str) -> Dict[str, Any]:
        valid_kind = validate_task_kind(kind)
        src_name = validate_task_name(old_name)
        dst_name = validate_task_name(new_name)
        if src_name == dst_name:
            return self.load(valid_kind, src_name)
        src_dir = self.task_dir(valid_kind, src_name)
        dst_dir = self.task_dir(valid_kind, dst_name)
        if (
            not src_dir.is_dir()
            or not self.resolve_config_path(valid_kind, src_name).is_file()
        ):
            raise FileNotFoundError(f"任务配置不存在: {valid_kind}/{src_name}")
        if dst_dir.exists():
            raise ValueError(f"目标任务已存在: {valid_kind}/{dst_name}")
        os.replace(src_dir, dst_dir)
        return self.load(valid_kind, dst_name)

    def delete(self, kind: str, name: str) -> Dict[str, Any]:
        valid_kind = validate_task_kind(kind)
        valid_name = validate_task_name(name)
        cfg_file = self.resolve_config_path(valid_kind, valid_name)
        if not cfg_file.is_file():
            raise FileNotFoundError(f"任务配置不存在: {valid_kind}/{valid_name}")
        cfg_file.unlink()
        try:
            next(cfg_file.parent.iterdir())
        except StopIteration:
            cfg_file.parent.rmdir()
        return {"kind": valid_kind, "name": valid_name, "deleted": True}

    def export_text(self, kind: str, name: str) -> str:
        loaded = self.load(kind, name)
        return json.dumps(loaded["config"], ensure_ascii=False, indent=2) + "\n"

    def import_text(self, kind: str, name: str, raw_text: str) -> Dict[str, Any]:
        return self.save(kind, name, raw_text)
