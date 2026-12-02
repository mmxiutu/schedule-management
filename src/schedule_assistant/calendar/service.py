from __future__ import annotations

import hmac
import threading
from datetime import datetime, timedelta
from pathlib import Path

from schedule_assistant.app_paths import config_dir, data_dir
from schedule_assistant.calendar.board import build_board, has_clock
from schedule_assistant.calendar.config import ingest_token, pushover_settings
from schedule_assistant.calendar.dates import apply_date_line, parse_date_line
from schedule_assistant.calendar.pushover import send_pushover
from schedule_assistant.calendar.quota import fetch_quota, quota_view
from schedule_assistant.calendar.state import StateStore
from schedule_assistant.db.client import CouchError
from schedule_assistant.db.models import STATUS_DONE, TYPE_TASK
from schedule_assistant.db.repo import save_task
from schedule_assistant.domain.clock import TZ, is_synced, iso_dt, now, parse_dt, sync_if_due
from schedule_assistant.services.weather import fetch_weather_report
from schedule_assistant.workspace import Workspace

WEATHER_EVERY = timedelta(minutes=30)
QUOTA_EVERY = timedelta(minutes=30)
REMIND_BEFORE = timedelta(minutes=15)
REMIND_LATE = timedelta(minutes=1)


class CalendarError(Exception):
    def __init__(self, message: str, status: int):
        super().__init__(message)
        self.status = status


class CalendarService:
    def __init__(
        self,
        workspace: Workspace | None = None,
        config_directory: Path | None = None,
        data_directory: Path | None = None,
        weather_fetch=None,
        quota_fetch=None,
        pushover_send=None,
    ):
        self.workspace = workspace if workspace is not None else Workspace()
        self.config_directory = config_directory or config_dir()
        self.state = StateStore((data_directory or data_dir()) / "calendar-state.json")
        self.weather_fetch = weather_fetch if weather_fetch is not None else fetch_weather_report
        self.quota_fetch = quota_fetch if quota_fetch is not None else fetch_quota
        self.pushover_send = pushover_send if pushover_send is not None else send_pushover
        self._stop = threading.Event()

    def refresh(self) -> None:
        ws = self.workspace
        try:
            if ws.client is None or ws.last_error:
                ws.connect()
            else:
                ws.reload()
        except (CouchError, OSError) as exc:
            ws.last_error = str(exc)

    def _moment(self, at: datetime | None) -> datetime:
        if at is not None:
            return at
        if not is_synced():
            raise CalendarError("时间尚未校准", 503)
        return now()

    def board(self, at: datetime | None = None) -> dict:
        if at is None and not is_synced():
            return self._unsynced_board()
        at = at or now()
        self.refresh()
        weather = self._weather_text()
        quota = self.state.get("quota") or {}
        connected = not self.workspace.last_error and self.workspace.client is not None
        if connected:
            payload = build_board(self.workspace.docs, at, weather, quota, "ok")
            payload["timeSynced"] = True
            self.state.set("lastBoard", payload)
            return payload
        cached = self.state.get("lastBoard")
        if isinstance(cached, dict):
            stale = dict(cached)
            stale["now"] = iso_dt(at)
            stale["timeSynced"] = True
            stale["database"] = "未连接"
            if isinstance(stale.get("day"), dict):
                day = dict(stale["day"])
                day["weather"] = weather
                day["quota"] = build_board([], at, weather, quota, "未连接")["day"]["quota"]
                stale["day"] = day
            return stale
        payload = build_board([], at, weather, quota, "未连接")
        payload["timeSynced"] = True
        return payload

    def _unsynced_board(self) -> dict:
        self.refresh()
        weather = self._weather_text()
        quota = self.state.get("quota") or {}
        cached = self.state.get("lastBoard")
        if isinstance(cached, dict) and isinstance(cached.get("day"), dict) and cached["day"].get("date"):
            stale = dict(cached)
            stale["timeSynced"] = False
            stale["now"] = None
            if self.workspace.last_error or self.workspace.client is None:
                stale["database"] = "未连接"
            day = dict(cached["day"])
            day["weather"] = weather
            stale["day"] = day
            return stale
        database = "未连接" if self.workspace.last_error or self.workspace.client is None else "ok"
        return {
            "now": None,
            "timeSynced": False,
            "timezone": "Asia/Shanghai",
            "database": database,
            "day": {"date": None, "weather": weather, "quota": quota_view(quota)},
            "week": None,
            "month": None,
        }

    def mark_done(self, task_id: str, at: datetime | None = None) -> dict:
        at = self._moment(at)
        if not task_id or "/" in task_id or task_id.startswith("_"):
            raise CalendarError("任务不存在", 404)
        self.refresh()
        if self.workspace.last_error or self.workspace.client is None:
            raise CalendarError("数据库未连接", 503)
        doc = next((item for item in self.workspace.docs if item.get("_id") == task_id), None)
        if doc is None:
            try:
                doc = self.workspace.client.get(task_id)
            except CouchError as exc:
                raise CalendarError(str(exc), 502) from exc
        if not doc or doc.get("type") != TYPE_TASK:
            raise CalendarError("任务不存在", 404)
        doc["status"] = STATUS_DONE
        doc["completedAt"] = iso_dt(at)
        try:
            saved = save_task(self.workspace.client, doc)
        except CouchError as exc:
            raise CalendarError(str(exc), 502) from exc
        self.refresh()
        return {"ok": True, "id": saved.get("_id")}

    def ingest(self, line: str, token: str, at: datetime | None = None) -> dict:
        at = self._moment(at)
        expected = ingest_token(self.config_directory)
        if not expected:
            raise CalendarError("未配置重要日期令牌", 503)
        if not token or not hmac.compare_digest(token, expected):
            raise CalendarError("令牌不正确", 401)
        try:
            parsed = parse_date_line(line, at.date())
        except ValueError as exc:
            raise CalendarError(str(exc), 400) from exc
        self.refresh()
        if self.workspace.last_error or self.workspace.client is None:
            raise CalendarError("数据库未连接", 503)
        try:
            result = apply_date_line(self.workspace.client, self.workspace.docs, parsed, at.date())
        except LookupError as exc:
            raise CalendarError(str(exc), 404) from exc
        except CouchError as exc:
            raise CalendarError(str(exc), 502) from exc
        self.refresh()
        verb = "已取消" if result["action"] == "deleted" else "已记下"
        pushed = self._notify("重要日期", f"{verb} {result['label']}")
        result["pushed"] = pushed
        return result

    def tick(self, at: datetime | None = None) -> None:
        if at is None and not is_synced():
            return
        at = at or now()
        self._refresh_weather(at)
        self._refresh_quota(at)
        self.refresh()
        self._morning(at)
        self._reminders(at)

    def start_scheduler(self) -> None:
        thread = threading.Thread(target=self._loop, name="calendar-scheduler", daemon=True)
        thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                sync_if_due()
                self.tick()
            except Exception:
                pass
            self._stop.wait(20)

    def _weather_text(self) -> str:
        cached = self.state.get("weather") or {}
        text = cached.get("text") if isinstance(cached, dict) else None
        return text or "天气暂不可用"

    def _refresh_weather(self, at: datetime) -> None:
        cached = self.state.get("weather") or {}
        previous = parse_dt(cached.get("at")) if isinstance(cached, dict) else None
        if previous is not None and at - previous < WEATHER_EVERY:
            return
        try:
            report = self.weather_fetch()
        except Exception:
            return
        text = report.get("text") if isinstance(report, dict) else str(report)
        if text:
            self.state.set("weather", {"text": text, "at": iso_dt(at)})

    def _refresh_quota(self, at: datetime) -> None:
        cached = self.state.get("quota") or {}
        previous = parse_dt(cached.get("at")) if isinstance(cached, dict) else None
        if previous is not None and at - previous < QUOTA_EVERY:
            return
        try:
            raw = dict(self.quota_fetch() or {})
        except Exception:
            return
        raw["at"] = iso_dt(at)
        self.state.set("quota", raw)

    def _morning(self, at: datetime) -> None:
        settings = pushover_settings(self.config_directory)
        if not settings["enabled"]:
            return
        if at.hour != settings["morningHour"]:
            return
        key = f"digest:{at.date().isoformat()}"
        if self.state.seen(key):
            return
        docs = self.workspace.docs if not self.workspace.last_error else []
        payload = build_board(docs, at, self._weather_text(), self.state.get("quota") or {}, "ok")
        day = payload["day"]
        items = day["schedule"] + day["todos"]
        if items:
            first = items[0]
            prefix = f"{first['time']} " if first.get("time") else ""
            body = f"今天 {len(items)} 件。第一件：{prefix}{first['title']}"
        else:
            body = "今天没有待办。"
        if day.get("holiday"):
            body = f"{day['holiday']}。{body}"
        if self._notify("早安", body):
            self.state.remember(key, at)

    def _reminders(self, at: datetime) -> None:
        settings = pushover_settings(self.config_directory)
        if not settings["enabled"]:
            return
        if self.workspace.last_error:
            return
        for task in self.workspace.docs:
            if task.get("type") != TYPE_TASK or task.get("status") == STATUS_DONE:
                continue
            raw = task.get("dueAt") or ""
            if not has_clock(raw):
                continue
            due = parse_dt(raw)
            if due is None:
                continue
            if not (due - REMIND_BEFORE <= at < due + REMIND_LATE):
                continue
            key = f"remind:{task.get('_id')}:{iso_dt(due)}"
            if self.state.seen(key):
                continue
            local = due.astimezone(TZ)
            body = f"{local.strftime('%H:%M')} {task.get('title') or '日程'}"
            if self._notify("即将开始", body):
                self.state.remember(key, at)

    def _notify(self, title: str, message: str) -> bool:
        settings = pushover_settings(self.config_directory)
        if not settings["enabled"]:
            return False
        try:
            return bool(self.pushover_send(settings["user"], settings["token"], title, message))
        except Exception:
            return False
