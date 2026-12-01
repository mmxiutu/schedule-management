from __future__ import annotations

import requests


def send_pushover(user: str, token: str, title: str, message: str, timeout: float = 8.0) -> bool:
    if not user or not token:
        return False
    resp = requests.post(
        "https://api.pushover.net/1/messages.json",
        data={"token": token, "user": user, "title": title, "message": message},
        timeout=timeout,
    )
    return resp.ok
