"""Deep client lifecycle manager with loop-scoped locks and FloodWait throttling."""

import asyncio
from collections import defaultdict
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional, TypeVar, Union
from weakref import WeakKeyDictionary

from pyrogram import errors

T = TypeVar("T")


class LoopLockRegistry:
    """Stores asyncio.Lock instances keyed by `(running_loop, account_key)`.

    Using WeakKeyDictionary prevents both closed-loop lock leakage and `id(loop)`
    reuse bugs when callers like GUI dialog queries spin up temporary event loops.
    """

    def __init__(self) -> None:
        self._by_loop: WeakKeyDictionary[
            asyncio.AbstractEventLoop, Dict[str, asyncio.Lock]
        ] = WeakKeyDictionary()

    def get(self, key: str) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        bucket = self._by_loop.get(loop)
        if bucket is None:
            bucket = {}
            self._by_loop[loop] = bucket
        lock = bucket.get(key)
        if lock is None:
            lock = asyncio.Lock()
            bucket[key] = lock
        return lock

    def clear(self) -> None:
        self._by_loop.clear()


def get_or_create_loop_lock(legacy_store: Dict[str, Any], key: str) -> asyncio.Lock:
    """Loop-safe lock lookup compatible with existing dict-shaped global stores.

    If `legacy_store[key]` already holds a Lock bound to a different loop (or a closed
    loop), it is replaced cleanly with a fresh lock for the running loop.
    """
    loop = asyncio.get_running_loop()
    entry = legacy_store.get(key)
    if isinstance(entry, WeakKeyDictionary):
        lock = entry.get(loop)
        if lock is None:
            lock = asyncio.Lock()
            entry[loop] = lock
        return lock
    bucket: WeakKeyDictionary[asyncio.AbstractEventLoop, asyncio.Lock] = (
        WeakKeyDictionary()
    )
    lock = asyncio.Lock()
    bucket[loop] = lock
    legacy_store[key] = bucket
    return lock


async def rate_limited_api_call(
    *,
    operation: str,
    call: Callable[[], Awaitable[T]],
    lock: asyncio.Lock,
    last_call_map: Dict[str, float],
    key: str,
    min_interval_seconds: float = 0.35,
    floodwait_padding_seconds: float = 0.5,
    max_floodwait_retries: int = 2,
    retry_on_floodwait: bool = True,
    log_fn: Optional[Callable[[str, str], None]] = None,
) -> T:
    """Execute one Telegram RPC serialized per account key with FloodWait backoff."""
    retries_left = max_floodwait_retries
    while True:
        async with lock:
            loop = asyncio.get_running_loop()
            last_called_at = last_call_map.get(key)
            if last_called_at is not None:
                wait_for = min_interval_seconds - (loop.time() - last_called_at)
                if wait_for > 0:
                    await asyncio.sleep(wait_for)
            try:
                result = await call()
                last_call_map[key] = loop.time()
                return result
            except errors.FloodWait as exc:
                last_call_map[key] = loop.time()
                if not retry_on_floodwait or retries_left <= 0:
                    raise
                retries_left -= 1
                wait_seconds = (
                    max(float(getattr(exc, "value", 0) or 0), 0.0)
                    + floodwait_padding_seconds
                )
                if log_fn is not None:
                    log_fn(
                        f"{operation} 触发 FloodWait，等待 {wait_seconds:.1f}s 后重试（剩余重试 {retries_left} 次）",
                        "WARNING",
                    )
                await asyncio.sleep(wait_seconds)


class ClientManager:
    """Explicit, injectable manager owning client instances, locks, and rate limits."""

    def __init__(
        self,
        *,
        min_interval_seconds: float = 0.35,
        floodwait_padding_seconds: float = 0.5,
        max_floodwait_retries: int = 2,
    ) -> None:
        self.instances: Dict[str, Any] = {}
        self.refs: defaultdict[str, int] = defaultdict(int)
        self.client_locks = LoopLockRegistry()
        self.login_locks = LoopLockRegistry()
        self.login_users: Dict[str, Any] = {}
        self.api_locks = LoopLockRegistry()
        self.api_last_call_at: Dict[str, float] = {}
        self.min_interval_seconds = min_interval_seconds
        self.floodwait_padding_seconds = floodwait_padding_seconds
        self.max_floodwait_retries = max_floodwait_retries

    def clear(self) -> None:
        self.instances.clear()
        self.refs.clear()
        self.client_locks.clear()
        self.login_locks.clear()
        self.login_users.clear()
        self.api_locks.clear()
        self.api_last_call_at.clear()

    async def call_api(
        self,
        key: str,
        operation: str,
        call: Callable[[], Awaitable[T]],
        *,
        retry_on_floodwait: bool = True,
        log_fn: Optional[Callable[[str, str], None]] = None,
    ) -> T:
        return await rate_limited_api_call(
            operation=operation,
            call=call,
            lock=self.api_locks.get(key),
            last_call_map=self.api_last_call_at,
            key=key,
            min_interval_seconds=self.min_interval_seconds,
            floodwait_padding_seconds=self.floodwait_padding_seconds,
            max_floodwait_retries=self.max_floodwait_retries,
            retry_on_floodwait=retry_on_floodwait,
            log_fn=log_fn,
        )

    def fetch_dialogs_readonly(
        self,
        *,
        api_id: int,
        api_hash: str,
        account: str,
        session_dir: Union[str, Path],
        proxy: Optional[Dict[str, Any]] = None,
        session_string: Optional[str] = None,
        limit: int = 40,
        topic_limit: int = 30,
        client_factory: Optional[Callable[..., Any]] = None,
    ) -> List[Dict[str, Any]]:
        """Read-only dialog & forum topic query on an isolated temporary event loop."""
        from tg_signer.core import Client as TgClient
        from tg_signer.core import chat_has_forum_topics

        safe_limit = max(1, min(int(limit or 40), 100))
        factory = client_factory or TgClient

        async def _query() -> List[Dict[str, Any]]:
            kwargs: Dict[str, Any] = {
                "api_id": api_id,
                "api_hash": api_hash,
                "proxy": proxy,
                "no_updates": True,
            }
            if session_string:
                kwargs["session_string"] = session_string
                kwargs["in_memory"] = True
                client_name = f"{account}_gui_readonly"
            else:
                kwargs["workdir"] = Path(session_dir)
                client_name = account

            app = factory(client_name, **kwargs)
            results: List[Dict[str, Any]] = []
            async with app:
                async for dialog in app.get_dialogs(limit=safe_limit):
                    chat = dialog.chat
                    is_forum = chat_has_forum_topics(chat)
                    topics: List[Dict[str, Any]] = []
                    if is_forum:
                        try:
                            async for topic in app.get_forum_topics(
                                chat.id, limit=topic_limit
                            ):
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
