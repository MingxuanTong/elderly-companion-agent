from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo


UTC8 = ZoneInfo("Asia/Shanghai")


def to_utc8(value: datetime | str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00")) if isinstance(value, str) else value
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(UTC8)


def isoformat_utc8(value: datetime | str | None) -> str | None:
    if value is None:
        return None
    return to_utc8(value).isoformat()


def format_utc8(value: datetime | str | None, format_string: str = "%Y-%m-%d %H:%M") -> str:
    if value is None:
        return ""
    return to_utc8(value).strftime(format_string)
