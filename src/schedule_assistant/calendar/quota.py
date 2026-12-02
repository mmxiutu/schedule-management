from __future__ import annotations


def fetch_quota() -> dict:
    """Grok Premium weekly pool.

    The usage page shows used amount, reset date, and prepaid credit, but there
    is no stable public request for that trio yet. This module is the only
    place that should learn how to read them.
    """
    return {"used": None, "reset": None, "credit": None}


def quota_view(raw: dict | None) -> dict:
    raw = raw or {}

    def cell(value) -> str:
        if value is None or value == "":
            return "未知"
        return str(value)

    return {
        "used": cell(raw.get("used")),
        "reset": cell(raw.get("reset")),
        "credit": cell(raw.get("credit")),
    }
