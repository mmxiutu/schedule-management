from __future__ import annotations

import threading
import time as time_mod
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from schedule_assistant.domain.ntp import query_first

TZ = ZoneInfo("Asia/Shanghai")
WEEKDAYS_CN = ("星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日")
SYNC_EVERY = 30 * 60

_guard = threading.Lock()
_offset = 0.0
_synced = False
_last_success = 0.0
_last_attempt = 0.0


def is_synced() -> bool:
    with _guard:
        return _synced


def set_offset(offset: float) -> None:
    global _offset, _synced, _last_success
    with _guard:
        _offset = float(offset)
        _synced = True
        _last_success = time_mod.monotonic()


def clear_sync() -> None:
    global _offset, _synced, _last_success, _last_attempt
    with _guard:
        _offset = 0.0
        _synced = False
        _last_success = 0.0
        _last_attempt = 0.0


def now() -> datetime:
    with _guard:
        offset = _offset if _synced else 0.0
    return datetime.fromtimestamp(time_mod.time() + offset, TZ)


def sync() -> bool:
    global _last_attempt
    with _guard:
        _last_attempt = time_mod.monotonic()
    try:
        offset = query_first()
    except OSError:
        return False
    set_offset(offset)
    return True


def sync_if_due() -> bool:
    with _guard:
        synced = _synced
        last_success = _last_success
        last_attempt = _last_attempt
    mono = time_mod.monotonic()
    if synced and mono - last_success < SYNC_EVERY:
        return True
    if not synced and last_attempt and mono - last_attempt < 20:
        return False
    return sync()


def today() -> date:
    return now().date()


def day_start(d: date | None = None) -> datetime:
    d = d or today()
    return datetime.combine(d, time.min, tzinfo=TZ)


def day_end_exclusive(d: date | None = None) -> datetime:
    return day_start(d) + timedelta(days=1)


def parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip()
    if not text:
        return None
    if len(text) == 10 and text[4] == "-":
        d = date.fromisoformat(text)
        return datetime.combine(d, time.min, tzinfo=TZ)
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    dt = datetime.fromisoformat(text)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def parse_date(value: str | None) -> date | None:
    dt = parse_dt(value)
    return dt.date() if dt else None


def iso_dt(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ).isoformat(timespec="seconds")


def iso_date(d: date | None) -> str | None:
    return d.isoformat() if d else None


def weekday_cn(d: date) -> str:
    return WEEKDAYS_CN[d.weekday()]


def parse_user_dt(text: str | None) -> datetime | None:
    raw = (text or "").strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=TZ)
        except ValueError:
            continue
    return parse_dt(raw)


def parse_user_date(text: str | None) -> date | None:
    dt = parse_user_dt(text)
    return dt.date() if dt else None
