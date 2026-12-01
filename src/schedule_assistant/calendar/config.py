from __future__ import annotations

import json
from pathlib import Path

from schedule_assistant.app_paths import config_dir


def read_json(path: Path) -> dict:
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def ingest_token(directory: Path | None = None) -> str:
    data = read_json((directory or config_dir()) / "ingest.json")
    return str(data.get("token") or "").strip()


def pushover_settings(directory: Path | None = None) -> dict:
    data = read_json((directory or config_dir()) / "pushover.json")
    user = str(data.get("user") or "").strip()
    token = str(data.get("token") or "").strip()
    try:
        hour = int(data.get("morningHour", 8))
    except (TypeError, ValueError):
        hour = 8
    hour = min(23, max(0, hour))
    return {"user": user, "token": token, "morningHour": hour, "enabled": bool(user and token)}


def credit_threshold(directory: Path | None = None) -> float | None:
    data = read_json((directory or config_dir()) / "grok.json")
    raw = data.get("creditThreshold")
    if raw is None or raw == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None
