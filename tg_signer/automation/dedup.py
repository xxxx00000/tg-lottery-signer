"""Instance-scoped bounded deduplication store for automation handlers."""

import asyncio
from collections import OrderedDict
from typing import Any, Dict, Iterable, Optional
from weakref import WeakKeyDictionary


class ActivityDedupStore:
    """Tracks completed message keys and cross-group activity IDs with bounded LRU size.

    Locks are scoped per running event loop via WeakKeyDictionary so loops can be
    garbage-collected cleanly without `id(loop)` reuse hazards.
    """

    def __init__(self, max_entries: int = 500) -> None:
        self.max_entries = max(1, int(max_entries))
        self._completed_activities: OrderedDict[str, str] = OrderedDict()
        self._activity_locks: WeakKeyDictionary[
            asyncio.AbstractEventLoop, Dict[str, asyncio.Lock]
        ] = WeakKeyDictionary()

    def lock_for(self, key: str) -> asyncio.Lock:
        loop = asyncio.get_running_loop()
        per_loop = self._activity_locks.get(loop)
        if per_loop is None:
            per_loop = {}
            self._activity_locks[loop] = per_loop
        lock = per_loop.get(key)
        if lock is None:
            if len(per_loop) >= self.max_entries * 2:
                # Evict unlocked entries to keep lock map bounded.
                for old_key in list(per_loop.keys()):
                    if not per_loop[old_key].locked():
                        per_loop.pop(old_key, None)
                    if len(per_loop) < self.max_entries:
                        break
            lock = asyncio.Lock()
            per_loop[key] = lock
        return lock

    def is_activity_done(
        self, activity_id: str, persisted: Optional[Iterable[str]] = None
    ) -> bool:
        if activity_id in self._completed_activities:
            self._completed_activities.move_to_end(activity_id)
            return True
        if persisted and activity_id in persisted:
            self.mark_activity_done(activity_id)
            return True
        return False

    def mark_activity_done(self, activity_id: str, status: str = "completed") -> None:
        self._completed_activities[activity_id] = status
        self._completed_activities.move_to_end(activity_id)
        while len(self._completed_activities) > self.max_entries:
            self._completed_activities.popitem(last=False)

    def snapshot_activities(self) -> Dict[str, str]:
        return dict(self._completed_activities)

    def clear(self) -> None:
        self._completed_activities.clear()


def append_bounded_dict(
    mapping: Dict[str, Any], key: str, value: Any, *, max_entries: int = 500
) -> Dict[str, Any]:
    """Return a copy/updated dict keeping at most `max_entries` newest keys."""
    if key in mapping:
        del mapping[key]
    mapping[key] = value
    while len(mapping) > max_entries:
        first_key = next(iter(mapping))
        del mapping[first_key]
    return mapping
