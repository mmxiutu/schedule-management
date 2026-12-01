from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from schedule_assistant.db.models import TYPE_IMPORTANT
from schedule_assistant.db.repo import delete_important, save_important

_LINE = re.compile(
    r"^(\d{4}-\d{1,2}-\d{1,2}|\d{1,2}-\d{1,2})\s+(?:(每年)\s+)?(\S.*?)\s*$"
)


@dataclass(frozen=True)
class DateLine:
    cancel: bool
    yearly: bool
    year: int | None
    month: int
    day: int
    title: str

    def concrete(self, today: date) -> date:
        year = self.year or today.year
        return date(year, self.month, self.day)


def parse_date_line(line: str, today: date) -> DateLine:
    text = (line or "").strip()
    if not text:
        raise ValueError("内容是空的")
    cancel = False
    if text.startswith("取消"):
        cancel = True
        text = text[2:].strip()
    yearly = False
    if text.startswith("每年"):
        yearly = True
        text = text[2:].strip()
    match = _LINE.match(text)
    if not match:
        raise ValueError("认不出这一行。示例：2026-12-25 圣诞，或 12-25 每年 妈妈生日")
    raw_date, yearly_word, title = match.group(1), match.group(2), match.group(3).strip()
    if yearly_word:
        yearly = True
    if not title:
        raise ValueError("缺少标题")
    parts = [int(piece) for piece in raw_date.split("-")]
    if len(parts) == 3:
        year, month, day = parts
    else:
        year, month, day = None, parts[0], parts[1]
    try:
        date(year or today.year, month, day)
    except ValueError as exc:
        raise ValueError("日期无效") from exc
    return DateLine(cancel=cancel, yearly=yearly, year=year, month=month, day=day, title=title)


def _same(doc: dict, parsed: DateLine, today: date) -> bool:
    if doc.get("type") != TYPE_IMPORTANT:
        return False
    if (doc.get("title") or "") != parsed.title:
        return False
    if bool(doc.get("yearly")) != parsed.yearly:
        return False
    if int(doc.get("month") or 0) != parsed.month or int(doc.get("day") or 0) != parsed.day:
        return False
    if not parsed.yearly and doc.get("date") != parsed.concrete(today).isoformat():
        return False
    return True


def apply_date_line(client, docs: list[dict], parsed: DateLine, today: date) -> dict:
    found = next((doc for doc in docs if _same(doc, parsed, today)), None)
    when = parsed.concrete(today)
    label = f"{when.month}月{when.day}日 {parsed.title}"
    if parsed.yearly:
        label = "每年" + label
    if parsed.cancel:
        if found is None:
            raise LookupError("没有这一条重要日期")
        delete_important(client, found)
        return {"action": "deleted", "title": parsed.title, "label": label, "date": when.isoformat()}
    doc = dict(found or {})
    doc.update(
        {
            "title": parsed.title,
            "yearly": parsed.yearly,
            "month": parsed.month,
            "day": parsed.day,
            "year": when.year,
            "date": when.isoformat(),
        }
    )
    saved = save_important(client, doc)
    return {
        "action": "saved",
        "title": parsed.title,
        "label": label,
        "date": when.isoformat(),
        "id": saved.get("_id"),
    }


def pins_on(day: date, docs: list[dict]) -> list[str]:
    found: list[str] = []
    for doc in docs:
        if doc.get("type") != TYPE_IMPORTANT:
            continue
        title = (doc.get("title") or "").strip()
        if not title:
            continue
        try:
            month = int(doc.get("month"))
            day_no = int(doc.get("day"))
        except (TypeError, ValueError):
            continue
        if month != day.month or day_no != day.day:
            continue
        if doc.get("yearly"):
            found.append(title)
            continue
        if doc.get("date") == day.isoformat():
            found.append(title)
    return found
