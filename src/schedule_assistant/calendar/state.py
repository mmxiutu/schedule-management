from __future__ import annotations

import json
import threading
from datetime import datetime, timedelta
from pathlib import Path

from schedule_assistant.domain.clock import TZ, iso_dt, parse_dt


class StateStore:
    def __init__(self, path: Path):
        self.path = path
        self._lock = threading.Lock()
        self.data = self._load()

    def _load(self) -> dict:
        try:
            loaded = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return loaded if isinstance(loaded, dict) else {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def get(self, key: str, default=None):
        with self._lock:
            return self.data.get(key, default)

    def set(self, key: str, value) -> None:
        with self._lock:
            self.data[key] = value
            self.save()

    def seen(self, key: str) -> bool:
        with self._lock:
            return key in (self.data.get("sent") or {})

    def remember(self, key: str, at: datetime) -> None:
        with self._lock:
            sent = self.data.setdefault("sent", {})
            sent[key] = iso_dt(at)
            cutoff = at - timedelta(days=40)
            stale = []
            for name, stamp in sent.items():
                parsed = parse_dt(stamp) if isinstance(stamp, str) else None
                if parsed is not None and parsed < cutoff:
                    stale.append(name)
            for name in stale:
                sent.pop(name, None)
            self.save()


def ensure_aware(at: datetime) -> datetime:
    if at.tzinfo is None:
        return at.replace(tzinfo=TZ)
    return at
