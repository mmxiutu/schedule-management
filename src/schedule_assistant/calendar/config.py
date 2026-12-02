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


def proxy_url(scheme: str, host: str, port: int) -> str | None:
    kind = (scheme or "").strip().lower()
    address = (host or "").strip()
    if kind not in {"http", "socks5"} or not address or port <= 0:
        return None
    return f"{kind}://{address}:{port}"


def grok_settings(directory: Path | None = None) -> dict:
    data = read_json((directory or config_dir()) / "grok.json")
    try:
        port = int(data.get("proxyPort") or 0)
    except (TypeError, ValueError):
        port = 0
    return {
        "cookie": str(data.get("cookie") or "").strip(),
        "proxy": proxy_url(str(data.get("proxyScheme") or ""), str(data.get("proxyHost") or ""), port),
    }
