from schedule_assistant.calendar.config import proxy_url
from schedule_assistant.calendar.quota import parse_usage

SAMPLE = {
    "monthlyUsage": {
        "usedCents": 0,
        "resetsAt": "2027-01-01T00:00:00.000Z",
    },
    "weeklyIncludedUsage": {
        "usedCents": 287,
        "budgetCents": 4615,
        "resetsAt": "2026-12-08T13:09:53.854Z",
    },
}


def test_parse_usage_matches_dashboard():
    got = parse_usage(SAMPLE)
    assert got == {"used": "6%", "reset": "12月8日", "extra": "$0.00"}


def test_parse_usage_rejects_missing_budget():
    payload = {
        "monthlyUsage": {"usedCents": 150},
        "weeklyIncludedUsage": {"usedCents": 10, "budgetCents": 0, "resetsAt": "2026-12-08T13:09:53.854Z"},
    }
    try:
        parse_usage(payload)
    except ValueError as exc:
        assert "周用量" in str(exc)
    else:
        raise AssertionError("expected ValueError")


def test_proxy_url():
    assert proxy_url("socks5", "127.0.0.1", 7890) == "socks5://127.0.0.1:7890"
    assert proxy_url("HTTP", "10.0.0.1", 8080) == "http://10.0.0.1:8080"
    assert proxy_url("http", "", 7890) is None
    assert proxy_url("ftp", "127.0.0.1", 1) is None
    assert proxy_url("socks5", "127.0.0.1", 0) is None
