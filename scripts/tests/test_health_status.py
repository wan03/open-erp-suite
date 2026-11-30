"""`suitectl health` and `suitectl status --check` (specs/distribution.md R95, R96)."""

from datetime import datetime, timedelta, timezone

import pytest


@pytest.fixture
def responses(monkeypatch):
    from suitectl import health

    answers = {}
    seen = []

    def fake_get(url, timeout, **kwargs):
        seen.append((url, timeout))
        return answers[
            url.split("?")[0].rsplit("/", 2)[-2] + "/" + url.rsplit("/", 1)[1]
        ]

    monkeypatch.setattr(health, "get_json", fake_get)
    return answers, seen


def test_local_health_ok(responses, suitectl):
    """R95: both routes answer 200 with status pass: exit 0, 5-second timeouts."""
    answers, seen = responses
    answers["web/health?db_server_status=1"] = (
        200,
        {"status": "pass", "db_server_status": True},
    )
    answers["websocket/health"] = (200, {"status": "pass"})
    code, out, err = suitectl("health", "--local")
    assert code == 0, out + err
    assert seen == [
        ("http://127.0.0.1:8069/web/health?db_server_status=1", 5),
        ("http://127.0.0.1:8072/websocket/health", 5),
    ]


def test_local_health_db_down(responses, suitectl):
    """R95 (acceptance test 27): a database outage exits 1 and names the check."""
    answers, seen = responses
    answers["web/health?db_server_status=1"] = (
        500,
        {"status": "fail", "db_server_status": False},
    )
    answers["websocket/health"] = (200, {"status": "pass"})
    code, out, err = suitectl("health", "--local")
    assert code == 1
    assert "db_server_status" in out + err


def test_url_health(responses, suitectl):
    """R95: --url runs the same two checks through the proxy."""
    answers, seen = responses
    answers["web/health?db_server_status=1"] = (
        200,
        {"status": "pass", "db_server_status": True},
    )
    answers["websocket/health"] = (200, {"status": "pass"})
    code, out, err = suitectl("health", "--url", "https://erp.example.com")
    assert code == 0, out + err
    assert [url for url, _ in seen] == [
        "https://erp.example.com/web/health?db_server_status=1",
        "https://erp.example.com/websocket/health",
    ]


NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)


def _state(**overrides):
    state = {
        "pending_updates": [],
        "last_backup": (NOW - timedelta(hours=3)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "last_backup_ok": True,
    }
    state.update(overrides)
    return state


@pytest.mark.parametrize(
    "overrides,ok",
    [
        ({}, True),
        ({"pending_updates": ["sale"]}, False),
        ({"last_backup": None}, False),
        ({"last_backup": "2026-11-29T09:00:00Z"}, False),
        ({"last_backup_ok": False}, False),
        ({"last_backup_ok": None}, True),
    ],
)
def test_status_check(overrides, ok):
    """R96 (acceptance test 27): --check fails on pending updates, a backup older
    than 26 hours (or none), or a failed last run."""
    from suitectl import status

    problems = status.problems(_state(**overrides), now=NOW)
    assert (problems == []) is ok, problems
