"""Shared time-window parsing, validation, and schedule calculation."""

import re
from datetime import datetime, timedelta, timezone
from datetime import time as dt_time
from typing import List, Optional, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from tg_signer.utils import get_now

TIME_WINDOW_RE = re.compile(r"^\s*(\d{1,2}):(\d{2})\s*-\s*(\d{1,2}):(\d{2})\s*$")
UTC8_FALLBACK_TZS = {
    "Asia/Shanghai",
    "Asia/Chongqing",
    "Asia/Harbin",
    "Asia/Urumqi",
    "PRC",
}


def parse_time_window(spec: str) -> Tuple[dt_time, dt_time]:
    match = TIME_WINDOW_RE.match(spec)
    if not match:
        raise ValueError(
            f"时间窗口格式无效: {spec!r}，请使用 'HH:MM-HH:MM'，如 '09:00-09:15'"
        )
    sh, sm, eh, em = (int(g) for g in match.groups())
    if not (0 <= sh <= 23 and 0 <= sm <= 59 and 0 <= eh <= 23 and 0 <= em <= 59):
        raise ValueError(f"时间窗口小时或分钟越界: {spec!r}")
    return dt_time(sh, sm), dt_time(eh, em)


def validate_time_windows(
    windows: Optional[List[str]],
) -> Optional[List[str]]:
    if windows is None:
        return None
    normalized: List[str] = []
    for item in windows:
        if not isinstance(item, str):
            raise ValueError(f"时间窗口必须是字符串，如 '09:00-09:15'，收到: {item!r}")
        start_t, end_t = parse_time_window(item)
        normalized.append(
            f"{start_t.hour:02d}:{start_t.minute:02d}-{end_t.hour:02d}:{end_t.minute:02d}"
        )
    return normalized


def get_now_in_timezone(
    tz_name: Optional[str] = None, now: Optional[datetime] = None
) -> datetime:
    current = now if now is not None else get_now()
    if not tz_name:
        return current
    try:
        tz = ZoneInfo(tz_name)
    except ZoneInfoNotFoundError as exc:
        if tz_name in UTC8_FALLBACK_TZS:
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
