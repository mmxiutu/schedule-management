from __future__ import annotations

import os
import sys

from schedule_assistant.app_paths import data_dir
from schedule_assistant.calendar.server import CalendarServer
from schedule_assistant.calendar.service import CalendarService
from schedule_assistant.domain.clock import sync


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _acquire_lock() -> bool:
    path = data_dir() / "calendar.pid"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        try:
            old = int(path.read_text(encoding="utf-8").strip())
        except ValueError:
            old = 0
        if _pid_alive(old):
            return False
    path.write_text(str(os.getpid()), encoding="utf-8")
    return True


def main() -> None:
    if not _acquire_lock():
        print("台历已在运行。", file=sys.stderr)
        raise SystemExit(1)
    host = os.environ.get("CALENDAR_HOST", "0.0.0.0")
    port = int(os.environ.get("CALENDAR_PORT", "8787"))
    sync()
    service = CalendarService()
    service.start_scheduler()
    server = CalendarServer((host, port), service)
    print(f"台历 http://127.0.0.1:{port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        service.stop()
        server.server_close()


if __name__ == "__main__":
    main()
