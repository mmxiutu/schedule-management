from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote, urlparse

from schedule_assistant.calendar.service import CalendarError, CalendarService

_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.css": ("app.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
}


def web_dir():
    from pathlib import Path

    return Path(__file__).resolve().parent.parent / "web"


class CalendarServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], service: CalendarService):
        self.service = service
        super().__init__(address, CalendarHandler)


class CalendarHandler(BaseHTTPRequestHandler):
    server: CalendarServer

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/board":
            try:
                payload = self.server.service.board()
            except Exception as exc:
                self._json(500, {"error": str(exc)})
                return
            self._json(200, payload)
            return
        spec = _FILES.get(path)
        if spec is None:
            self._json(404, {"error": "没有这个页面"})
            return
        name, content_type = spec
        file_path = web_dir() / name
        if not file_path.is_file():
            self._json(404, {"error": "页面文件缺失"})
            return
        body = file_path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length") or "0")
        if length > 8192:
            self._json(413, {"error": "内容太长"})
            return
        raw = self.rfile.read(length) if length else b""
        try:
            if path == "/ingest/dates":
                self._json(200, self.server.service.ingest(self._line(raw), self._token()))
                return
            prefix = "/api/tasks/"
            if path.startswith(prefix) and path.endswith("/done"):
                task_id = unquote(path[len(prefix) : -len("/done")])
                self._json(200, self.server.service.mark_done(task_id))
                return
        except CalendarError as exc:
            self._json(exc.status, {"error": str(exc)})
            return
        self._json(404, {"error": "没有这个接口"})

    def log_message(self, fmt: str, *args) -> None:
        return

    def _token(self) -> str:
        header = self.headers.get("Authorization") or ""
        if header.lower().startswith("bearer "):
            return header[7:].strip()
        return (self.headers.get("X-Calendar-Token") or "").strip()

    def _line(self, raw: bytes) -> str:
        text = raw.decode("utf-8", errors="replace").strip()
        if text.startswith("{"):
            try:
                payload = json.loads(text)
            except json.JSONDecodeError as exc:
                raise CalendarError("内容不是有效的 JSON", 400) from exc
            if not isinstance(payload, dict):
                raise CalendarError("内容格式无效", 400)
            return str(payload.get("text") or "")
        return text

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)
