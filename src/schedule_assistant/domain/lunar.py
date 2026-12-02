from __future__ import annotations

from datetime import date, datetime

_MONTHS = ("正月", "二月", "三月", "四月", "五月", "六月", "七月", "八月", "九月", "十月", "冬月", "腊月")
_DIGITS = "十一二三四五六七八九"


def lunar_day_name(day: int) -> str:
    if day <= 10:
        return "初" + ("十" if day == 10 else _DIGITS[day])
    if day < 20:
        return "十" + _DIGITS[day - 10]
    if day == 20:
        return "二十"
    if day < 30:
        return "廿" + _DIGITS[day - 20]
    return "三十"


def lunar_label(d: date) -> str:
    """Short lunar text for a cell, such as 正月初一."""
    try:
        from zhdate import ZhDate

        lunar = ZhDate.from_datetime(datetime(d.year, d.month, d.day))
        month = _MONTHS[lunar.lunar_month - 1]
        if lunar.leap_month:
            month = "闰" + month
        return month + lunar_day_name(lunar.lunar_day)
    except Exception:
        return ""
