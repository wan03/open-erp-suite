"""`suitectl health` (specs/distribution.md R95)."""

import json
import urllib.error
import urllib.request

from suitectl.console import out

TIMEOUT = 5


def get_json(url, timeout):
    """GET `url`; returns (HTTP status or None, decoded JSON body or None)."""
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status, body = response.status, response.read()
    except urllib.error.HTTPError as exc:
        status, body = exc.code, exc.read()
    except (urllib.error.URLError, OSError) as exc:
        return None, {"error": str(exc)}
    try:
        return status, json.loads(body)
    except ValueError:
        return status, None


def check(local=False, url=None):
    """Both health routes; returns the exit code (0 or 1)."""
    if local:
        web, websocket = "http://127.0.0.1:8069", "http://127.0.0.1:8072"
    else:
        web = websocket = url.rstrip("/")
    failures = []
    status, data = get_json(f"{web}/web/health?db_server_status=1", TIMEOUT)
    data = data or {}
    if status == 200 and data.get("status") == "pass" and data.get("db_server_status"):
        out("ok web_health")
    elif data.get("db_server_status") is False:
        failures.append(
            f"db_server_status: the server cannot reach PostgreSQL ({status})"
        )
    else:
        failures.append(f"web_health: status {status}, body {data}")
    status, data = get_json(f"{websocket}/websocket/health", TIMEOUT)
    data = data or {}
    if status == 200 and data.get("status") == "pass":
        out("ok websocket_health")
    else:
        failures.append(f"websocket_health: status {status}, body {data}")
    for failure in failures:
        out(f"FAIL {failure}")
    return 1 if failures else 0
