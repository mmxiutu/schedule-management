from __future__ import annotations

import requests

from schedule_assistant.calendar.config import grok_settings
from schedule_assistant.domain.clock import parse_dt

USAGE_URL = "https://grok.com/dashboard/api/dashboard/v2/usage-status?scope=user"


def parse_usage(payload: dict) -> dict:
    weekly = payload.get("weeklyIncludedUsage") if isinstance(payload, dict) else None
    monthly = payload.get("monthlyUsage") if isinstance(payload, dict) else None
    if not isinstance(weekly, dict) or not isinstance(monthly, dict):
        raise ValueError("用量响应缺少周或月数据")
    used = weekly.get("usedCents")
    budget = weekly.get("budgetCents")
    if not isinstance(used, (int, float)) or not isinstance(budget, (int, float)) or budget <= 0:
        raise ValueError("周用量无效")
    reset_at = parse_dt(weekly.get("resetsAt") if isinstance(weekly.get("resetsAt"), str) else None)
    extra = monthly.get("usedCents")
    if reset_at is None or not isinstance(extra, (int, float)):
        raise ValueError("重置日或本月额外用量无效")
    percent = int(round(used / budget * 100))
    return {
        "used": f"{percent}%",
        "reset": f"{reset_at.month}月{reset_at.day}日",
        "extra": f"${extra / 100:.2f}",
    }


def fetch_quota(timeout: float = 20.0) -> dict:
    settings = grok_settings()
    if not settings["cookie"]:
        raise ValueError("未配置 Grok Cookie")
    proxies = None
    if settings["proxy"]:
        proxies = {"http": settings["proxy"], "https": settings["proxy"]}
    response = requests.get(
        USAGE_URL,
        headers={
            "Accept": "application/json",
            "Referer": "https://grok.com/dashboard/usage",
            "x-cursor-dashboard-surface": "v2",
            "Cookie": settings["cookie"],
        },
        proxies=proxies,
        timeout=timeout,
    )
    response.raise_for_status()
    return parse_usage(response.json())


def quota_view(raw: dict | None) -> dict:
    raw = raw or {}

    def cell(value) -> str:
        if value is None or value == "":
            return "未知"
        return str(value)

    return {
        "used": cell(raw.get("used")),
        "reset": cell(raw.get("reset")),
        "extra": cell(raw.get("extra")),
    }
