"""`suitectl status` (specs/distribution.md R96)."""

import json
from datetime import datetime, timedelta, timezone

from suitectl import backup, db, odoo, operations, paths, settings

MAX_BACKUP_AGE = timedelta(hours=26)


def _parse(moment):
    return datetime.strptime(moment, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc)


def _json_file(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return None


def gather(cfg):
    db.wait_for_server(cfg)
    exists = db.database_exists(cfg, cfg.db_name)
    profiles, pending = [], []
    if exists:
        profiles = operations.recorded_profiles(cfg)
        with settings.cli_config(cfg) as conf:
            pending = odoo.pending_updates(conf, cfg.db_name)
    db_dir = cfg.backup_dir / cfg.db_name
    backups = backup.complete_backups(db_dir)
    last = _json_file(backups[-1] / "manifest.json") if backups else None
    last_run = _json_file(db_dir / "last-run.json")
    return {
        "pins": _json_file(paths.pins_path()),
        "db_name": cfg.db_name,
        "db_exists": exists,
        "profiles": profiles,
        "pending_updates": pending,
        "last_backup": (last or {}).get("created_at"),
        "last_backup_ok": (last_run or {}).get("ok") if last_run else None,
    }


def problems(state, now=None):
    """R96 --check: what external monitoring should hear about."""
    now = now or datetime.now(timezone.utc)
    found = []
    if state.get("pending_updates"):
        found.append("pending updates: " + ", ".join(state["pending_updates"]))
    if not state.get("last_backup"):
        found.append("no backup yet")
    elif now - _parse(state["last_backup"]) > MAX_BACKUP_AGE:
        found.append(f"last backup is older than 26 hours ({state['last_backup']})")
    if state.get("last_backup_ok") is False:
        found.append("the last scheduled backup failed")
    return found
