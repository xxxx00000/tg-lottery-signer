"""Pure in-process matcher shared across automation triggers and filters."""

import logging
import re
from datetime import datetime
from typing import Iterable, Optional, Set, Union

from tg_signer.common.time_windows import is_within_time_windows
from tg_signer.config import normalize_chat_username

logger = logging.getLogger("tg-signer")


def extract_message_text(message: object) -> str:
    return getattr(message, "text", None) or getattr(message, "caption", None) or ""


def match_chat(
    chat: object,
    *,
    chat_id: Optional[Union[int, str]] = None,
    chat_ids: Optional[Iterable[Union[int, str]]] = None,
) -> bool:
    targets = []
    if chat_id is not None:
        targets.append(chat_id)
    if chat_ids:
        targets.extend(chat_ids)
    if not targets:
        return True
    actual_id = getattr(chat, "id", None)
    actual_username = getattr(chat, "username", None)
    actual_uname_norm = (
        normalize_chat_username(actual_username) if actual_username else None
    )
    for target in targets:
        if isinstance(target, int):
            if actual_id == target:
                return True
            continue
        target_str = str(target).strip()
        if not target_str:
            continue
        if target_str.startswith("@"):
            if actual_uname_norm and actual_uname_norm == normalize_chat_username(
                target_str
            ):
                return True
        else:
            try:
                if actual_id == int(target_str):
                    return True
            except ValueError:
                if actual_uname_norm and actual_uname_norm == normalize_chat_username(
                    target_str
                ):
                    return True
    return False


def match_thread(
    message: object,
    *,
    message_thread_id: Optional[int] = None,
    message_thread_ids: Optional[Iterable[int]] = None,
) -> bool:
    targets: Set[int] = set()
    if message_thread_id is not None:
        targets.add(int(message_thread_id))
    if message_thread_ids:
        targets.update(int(tid) for tid in message_thread_ids)
    if not targets:
        return True
    actual = getattr(message, "message_thread_id", None)
    return actual in targets


def match_user(
    message: object,
    from_user_ids: Optional[Iterable[Union[int, str]]] = None,
) -> bool:
    if not from_user_ids:
        return True
    user = getattr(message, "from_user", None)
    if user is None:
        return False
    user_id = getattr(user, "id", None)
    username = getattr(user, "username", None)
    uname_norm = normalize_chat_username(username) if username else None
    is_self = bool(getattr(user, "is_self", False))
    for raw in from_user_ids:
        if isinstance(raw, int):
            if user_id == raw:
                return True
            continue
        token = str(raw).strip().lower()
        if token in {"me", "self"} and is_self:
            return True
        if token.startswith("@"):
            if uname_norm and uname_norm == normalize_chat_username(token):
                return True
        else:
            try:
                if user_id == int(token):
                    return True
            except ValueError:
                if uname_norm and uname_norm == normalize_chat_username(token):
                    return True
    return False


def match_text_rule(
    text: str,
    rule: str = "all",
    value: Optional[str] = None,
    *,
    ignore_case: bool = True,
) -> bool:
    if rule == "all":
        return True
    if value is None or value == "":
        return False
    if rule == "exact":
        return text.lower() == value.lower() if ignore_case else text == value
    if rule == "contains":
        return value.lower() in text.lower() if ignore_case else value in text
    if rule == "regex":
        flags = re.IGNORECASE if ignore_case else 0
        try:
            return bool(re.search(value, text, flags=flags))
        except re.error as exc:
            logger.warning("Invalid regex pattern %r: %s", value, exc)
            return False
    return False


def match_time_window(
    now: datetime,
    time_windows: Optional[list[str]] = None,
    timezone: Optional[str] = None,
) -> bool:
    if not time_windows:
        return True
    try:
        return is_within_time_windows(now, time_windows, tz_name=timezone)
    except ValueError as exc:
        logger.warning("Invalid time window configuration %r: %s", time_windows, exc)
        return False
