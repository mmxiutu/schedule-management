import json
import threading
from datetime import datetime
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from schedule_assistant.calendar.board import build_board
from schedule_assistant.calendar.dates import apply_date_line, parse_date_line
from schedule_assistant.calendar.server import CalendarServer
from schedule_assistant.calendar.service import CalendarService
from schedule_assistant.db.models import TYPE_IMPORTANT, TYPE_TASK
from schedule_assistant.domain.clock import TZ, clear_sync
from schedule_assistant.domain.lunar import lunar_label

AT = datetime(2026, 12, 1, 8, 5, tzinfo=TZ)


def task(**kwargs):
    base = {"type": TYPE_TASK, "title": "t", "status": "not_started"}
    base.update(kwargs)
    return base


class MemoryClient:
    def __init__(self):
        self.docs = {}

    def get(self, doc_id):
        doc = self.docs.get(doc_id)
        return dict(doc) if doc else None

    def save(self, doc):
        stored = dict(doc)
        stored["_rev"] = "2"
        self.docs[stored["_id"]] = stored
        return dict(stored)

    def delete(self, doc):
        self.docs.pop(doc["_id"], None)


class FakeWorkspace:
    def __init__(self, client=None, error=None):
        self.client = client
        self.docs = list(client.docs.values()) if client else []
        self.last_error = error

    def connect(self):
        if self.client is None:
            self.last_error = "未连接"
            return False
        self.last_error = None
        self.reload()
        return True

    def reload(self):
        if self.client is not None:
            self.docs = [dict(doc) for doc in self.client.docs.values()]


def service(tmp_path, client=None, **kwargs):
    config = tmp_path / "config"
    data = tmp_path / "data"
    config.mkdir()
    return CalendarService(
        workspace=kwargs.pop("workspace", FakeWorkspace(client)),
        config_directory=config,
        data_directory=data,
        weather_fetch=kwargs.pop("weather_fetch", lambda: {"text": "上海  晴  12°C"}),
        quota_fetch=kwargs.pop("quota_fetch", lambda: {"used": None, "reset": None, "extra": None}),
        pushover_send=kwargs.pop("pushover_send", lambda *args: True),
    )


def test_lunar_new_year():
    assert lunar_label(datetime(2026, 2, 17).date()) == "正月初一"


def test_board_splits_schedule_and_month_pin():
    docs = [
        task(_id="a", title="开会", dueAt="2026-12-01T09:30:00+08:00"),
        task(_id="b", title="买菜", dueAt="2026-12-01"),
        task(_id="c", title="旧事", dueAt="2026-11-01T09:00:00+08:00"),
        {
            "type": TYPE_IMPORTANT,
            "title": "圣诞",
            "yearly": True,
            "month": 12,
            "day": 25,
        },
    ]
    payload = build_board(docs, AT, "上海  晴  12°C", {}, "ok")
    assert payload["day"]["schedule"] == [{"id": "a", "title": "开会", "time": "09:30"}]
    assert payload["day"]["todos"] == [{"id": "b", "title": "买菜", "time": None}]
    assert payload["day"]["overdue"]["count"] == 1
    assert payload["day"]["quota"] == {"used": "未知", "reset": "未知", "extra": "未知"}
    cell = next(item for item in payload["month"]["cells"] if item["date"] == "2026-12-25")
    assert cell["pins"] == ["圣诞"]
    assert "开会" not in cell["pins"]


def test_week_folds_extra_items():
    docs = [task(_id=str(i), title=f"事{i}", dueAt="2026-12-01") for i in range(5)]
    payload = build_board(docs, AT, "天气暂不可用", {}, "ok")
    tuesday = next(day for day in payload["week"]["days"] if day["date"] == "2026-12-01")
    assert len(tuesday["items"]) == 3
    assert tuesday["more"] == 2


def test_parse_and_upsert_date_line():
    today = AT.date()
    parsed = parse_date_line("12-25 每年 妈妈生日", today)
    assert parsed.yearly and parsed.title == "妈妈生日" and parsed.month == 12
    client = MemoryClient()
    saved = apply_date_line(client, [], parsed, today)
    assert saved["action"] == "saved"
    again = apply_date_line(client, list(client.docs.values()), parsed, today)
    assert again["id"] == saved["id"]
    assert len(client.docs) == 1
    cancelled = parse_date_line("取消 每年 12-25 妈妈生日", today)
    result = apply_date_line(client, list(client.docs.values()), cancelled, today)
    assert result["action"] == "deleted"
    assert client.docs == {}


def test_bad_date_line():
    try:
        parse_date_line("明天吃饭", AT.date())
    except ValueError as exc:
        assert "示例" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_mark_done_and_ingest_token(tmp_path):
    client = MemoryClient()
    client.docs["task:1"] = task(_id="task:1", title="买菜", dueAt="2026-12-01")
    app = service(tmp_path, client)
    (tmp_path / "config" / "ingest.json").write_text(
        json.dumps({"token": "secret-token"}), encoding="utf-8"
    )
    sent = []
    app.pushover_send = lambda user, token, title, message: sent.append(message) or True
    (tmp_path / "config" / "pushover.json").write_text(
        json.dumps({"user": "u", "token": "t", "morningHour": 8}), encoding="utf-8"
    )
    done = app.mark_done("task:1", AT)
    assert done["ok"]
    assert client.docs["task:1"]["status"] == "done"
    try:
        app.ingest("2026-12-25 圣诞", "nope", AT)
    except Exception as exc:
        assert exc.status == 401
    else:
        raise AssertionError("expected 401")
    result = app.ingest("2026-12-25 圣诞", "secret-token", AT)
    assert result["action"] == "saved"
    assert sent == ["已记下 12月25日 圣诞"]
    assert any(doc.get("title") == "圣诞" for doc in client.docs.values())


def test_pushover_dedupe(tmp_path):
    client = MemoryClient()
    client.docs["task:1"] = task(_id="task:1", title="写信", dueAt="2026-12-01")
    client.docs["task:2"] = task(_id="task:2", title="开会", dueAt="2026-12-01T08:10:00+08:00")
    sent = []
    app = service(tmp_path, client, pushover_send=lambda *args: sent.append(args) or True)
    (tmp_path / "config" / "pushover.json").write_text(
        json.dumps({"user": "u", "token": "t", "morningHour": 8}), encoding="utf-8"
    )
    app.tick(AT)
    app.tick(AT)
    titles = [item[2] for item in sent]
    assert titles.count("早安") == 1
    assert titles.count("即将开始") == 1


def test_unsynced_hides_now_and_skips_push(tmp_path):
    clear_sync()
    sent = []
    app = service(tmp_path, pushover_send=lambda *args: sent.append(args) or True)
    (tmp_path / "config" / "pushover.json").write_text(
        json.dumps({"user": "u", "token": "t", "morningHour": 8}), encoding="utf-8"
    )
    app.tick()
    assert sent == []
    payload = app.board()
    assert payload["timeSynced"] is False
    assert payload["now"] is None
    assert payload["day"]["quota"]["used"] == "未知"


def test_http_board_and_rejected_ingest(tmp_path):
    app = service(tmp_path)
    httpd = CalendarServer(("127.0.0.1", 0), app)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    port = httpd.server_address[1]
    try:
        page = urlopen(f"http://127.0.0.1:{port}/").read().decode("utf-8")
        assert "台历" in page
        board = json.loads(urlopen(f"http://127.0.0.1:{port}/api/board").read().decode("utf-8"))
        assert board["day"]["quota"]["used"] == "未知"
        request = Request(
            f"http://127.0.0.1:{port}/ingest/dates",
            data="2026-12-25 圣诞".encode("utf-8"),
            method="POST",
        )
        try:
            urlopen(request)
        except HTTPError as exc:
            assert exc.code == 503
        else:
            raise AssertionError("expected 503")
    finally:
        httpd.shutdown()
        httpd.server_close()
