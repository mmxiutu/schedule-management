from __future__ import annotations

from datetime import date, datetime, timedelta

from schedule_assistant.calendar.dates import pins_on
from schedule_assistant.calendar.quota import quota_view
from schedule_assistant.db.models import STATUS_DONE
from schedule_assistant.domain.clock import TZ, iso_dt, parse_dt, weekday_cn
from schedule_assistant.domain.holidays import day_kind
from schedule_assistant.domain.lunar import lunar_label
from schedule_assistant.domain.time_filters import monday_of, overdue_tasks

WEEK_LIMIT = 3
OVERDUE_LIMIT = 3
_WEEKDAYS = ["一", "二", "三", "四", "五", "六", "日"]


def has_clock(value: str | None) -> bool:
    text = (value or "").strip()
    return "T" in text or " " in text


def _anchor(task: dict) -> tuple[datetime | None, str]:
    due_raw = task.get("dueAt") or ""
    start_raw = task.get("startAt") or ""
    if due_raw:
        return parse_dt(due_raw), str(due_raw)
    if start_raw:
        return parse_dt(start_raw), str(start_raw)
    return None, ""


def _item(task: dict, at: datetime | None) -> dict:
    anchor, raw = _anchor(task)
    clock = None
    if anchor is not None and has_clock(raw):
        local = anchor.astimezone(TZ)
        clock = local.strftime("%H:%M")
    return {"id": task.get("_id") or "", "title": task.get("title") or "未命名", "time": clock}


def day_items(tasks: list[dict], day: date) -> tuple[list[dict], list[dict]]:
    schedule: list[tuple[datetime, dict]] = []
    todos: list[dict] = []
    for task in tasks:
        if task.get("status") == STATUS_DONE:
            continue
        anchor, raw = _anchor(task)
        if anchor is None or anchor.astimezone(TZ).date() != day:
            continue
        item = _item(task, anchor)
        if has_clock(raw):
            schedule.append((anchor, item))
        else:
            todos.append(item)
    schedule.sort(key=lambda pair: pair[0])
    return [item for _, item in schedule], todos


def _day_core(tasks: list[dict], docs: list[dict], day: date) -> dict:
    kind, holiday = day_kind(day)
    schedule, todos = day_items(tasks, day)
    return {
        "date": day.isoformat(),
        "day": day.day,
        "weekday": weekday_cn(day),
        "lunar": lunar_label(day),
        "kind": kind,
        "holiday": holiday,
        "pins": pins_on(day, docs),
        "schedule": schedule,
        "todos": todos,
    }


def _overdue(tasks: list[dict], at: datetime) -> dict:
    late = overdue_tasks(tasks, at)
    late.sort(key=lambda task: _anchor(task)[0] or at)
    return {
        "count": len(late),
        "items": [_item(task, at) for task in late[:OVERDUE_LIMIT]],
    }


def month_cells(tasks: list[dict], docs: list[dict], year: int, month: int, today: date) -> list[dict]:
    first = date(year, month, 1)
    start = monday_of(first)
    cells = []
    for offset in range(42):
        day = start + timedelta(days=offset)
        core = _day_core(tasks, docs, day)
        core["inMonth"] = day.month == month
        core["isToday"] = day == today
        cells.append(core)
    return cells


def build_board(
    docs: list[dict],
    at: datetime,
    weather: str,
    quota: dict | None,
    database: str,
) -> dict:
    if at.tzinfo is None:
        at = at.replace(tzinfo=TZ)
    else:
        at = at.astimezone(TZ)
    today = at.date()
    tasks = [doc for doc in docs if doc.get("type") == "task"]
    today_core = _day_core(tasks, docs, today)
    today_core["isToday"] = True
    today_core["weather"] = weather
    today_core["quota"] = quota_view(quota)
    today_core["overdue"] = _overdue(tasks, at)

    week_start = monday_of(today)
    week_days = []
    for offset in range(7):
        day = week_start + timedelta(days=offset)
        core = _day_core(tasks, docs, day)
        combined = core["schedule"] + core["todos"]
        core["isToday"] = day == today
        core["items"] = combined[:WEEK_LIMIT]
        core["more"] = max(0, len(combined) - WEEK_LIMIT)
        week_days.append(core)

    return {
        "now": iso_dt(at),
        "timezone": "Asia/Shanghai",
        "database": database,
        "day": today_core,
        "week": {
            "start": week_start.isoformat(),
            "end": (week_start + timedelta(days=6)).isoformat(),
            "days": week_days,
        },
        "month": {
            "year": today.year,
            "month": today.month,
            "label": f"{today.year}年{today.month}月",
            "weekdays": _WEEKDAYS,
            "cells": month_cells(tasks, docs, today.year, today.month, today),
        },
    }
