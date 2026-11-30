"""`suitectl backup` and `suitectl backup-scheduler` (specs/distribution.md R84-R87)."""

import hashlib
import json
import re
import shutil
import subprocess
import tarfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

from suitectl import db, paths
from suitectl.console import log, out
from suitectl.errors import ODOO_ERROR, USAGE, SuiteError

FORMAT = "suite-backup-1"
NAME = re.compile(r"^\d{8}T\d{6}Z(-[a-z0-9-]+)?$")
TAG = re.compile(r"^[a-z0-9-]+$")
PRE_UPGRADE = "pre-upgrade"
KEEP_PRE_UPGRADE = 3


def utcnow():
    return datetime.now(timezone.utc)


def iso(moment):
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256_of(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def open_database(cfg, name):
    return db.open_database(cfg, name)


def pg_dump_major():
    output = subprocess.run(
        ["pg_dump", "--version"], capture_output=True, text=True, check=True
    ).stdout
    match = re.search(r"\(PostgreSQL\)\s+(\d+)", output)
    if not match:
        raise SuiteError(ODOO_ERROR, f"cannot read the pg_dump version: {output!r}")
    return int(match.group(1))


def pg_dump(cfg, target):
    """R84: custom format, without owner and privileges."""
    proc = subprocess.run(
        [
            "pg_dump",
            "--format=custom",
            "--no-owner",
            "--no-acl",
            f"--file={target}",
            f"--dbname={cfg.db_name}",
        ],
        env=cfg.pg_environ(),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise SuiteError(ODOO_ERROR, f"pg_dump failed: {proc.stderr.strip()}")


def _tar_filestore(source, target):
    with tarfile.open(target, "w:gz") as tar:
        if source.is_dir():
            for child in sorted(source.iterdir()):
                tar.add(child, arcname=child.name)


def _read_pins():
    try:
        return json.loads(paths.pins_path().read_text())
    except (OSError, ValueError):
        return None


def is_complete(path):
    """R86: a backup has a backup name and a manifest.json."""
    return (
        path.is_dir()
        and NAME.match(path.name) is not None
        and (path / "manifest.json").is_file()
    )


def complete_backups(db_dir):
    if not db_dir.is_dir():
        return []
    return sorted(p for p in db_dir.iterdir() if is_complete(p))


def apply_retention(db_dir, keep, keep_pre_upgrade=KEEP_PRE_UPGRADE):
    """R86: delete the oldest complete backups beyond `keep`; pre-upgrade backups
    are counted on their own and keep their newest three."""
    backups = complete_backups(Path(db_dir))
    pre = [p for p in backups if p.name.endswith("-" + PRE_UPGRADE)]
    rest = [p for p in backups if p not in pre]
    doomed = (
        rest[: max(0, len(rest) - keep)] + pre[: max(0, len(pre) - keep_pre_upgrade)]
    )
    for path in doomed:
        log(f"retention: removing {path}")
        shutil.rmtree(path)
    return doomed


def run_backup(cfg, tag=None, now=None):
    """R84, R85: write one backup directory atomically and apply retention."""
    if tag is not None and not TAG.match(tag):
        raise SuiteError(USAGE, f"backup tag must match [a-z0-9-]+, not {tag!r}")
    now = now or utcnow()
    database = open_database(cfg, cfg.db_name)
    try:
        server_major = database.server_major()
        server_version = database.server_version()
        modules = database.installed_modules()
        profiles = database.get_param("suite.profiles")
    finally:
        database.close()
    dump_major = pg_dump_major()
    if dump_major < server_major:
        raise SuiteError(
            USAGE,
            f"pg_dump {dump_major} is older than the PostgreSQL {server_major} server",
        )
    db_dir = cfg.backup_dir / cfg.db_name
    db_dir.mkdir(parents=True, exist_ok=True)
    name = now.strftime("%Y%m%dT%H%M%SZ") + (f"-{tag}" if tag else "")
    final = db_dir / name
    if final.exists():
        raise SuiteError(ODOO_ERROR, f"backup {final} already exists")
    partial = db_dir / f".{name}.partial"
    if partial.exists():
        shutil.rmtree(partial)
    partial.mkdir()
    try:
        pg_dump(cfg, partial / "db.dump")
        _tar_filestore(
            paths.data_dir() / "filestore" / cfg.db_name, partial / "filestore.tar.gz"
        )
        files = {
            file_name: {
                "sha256": sha256_of(partial / file_name),
                "bytes": (partial / file_name).stat().st_size,
            }
            for file_name in ("db.dump", "filestore.tar.gz")
        }
        manifest = {
            "format": FORMAT,
            "db_name": cfg.db_name,
            "created_at": iso(now),
            "odoo_major_version": paths.ODOO_MAJOR,
            "pins": _read_pins(),
            "profiles": [p for p in (profiles or "").split(",") if p],
            "modules": modules,
            "pg_server_version": server_version,
            "files": files,
        }
        (partial / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
        partial.rename(final)
    except BaseException:
        shutil.rmtree(partial, ignore_errors=True)
        raise
    apply_retention(db_dir, cfg.backup_keep)
    out(f"backup written to {final}")
    return final


def next_run(now, hhmm):
    """R87: the next HH:MM UTC strictly after `now`."""
    hour, minute = (int(part) for part in hhmm.split(":"))
    candidate = now.astimezone(timezone.utc).replace(
        hour=hour, minute=minute, second=0, microsecond=0
    )
    if candidate <= now:
        candidate += timedelta(days=1)
    return candidate


def scheduled_run(cfg):
    """R87: one scheduled backup; the result goes to last-run.json."""
    path = error = None
    try:
        path = run_backup(cfg)
        ok = True
    except Exception as exc:  # keep the schedule whatever happened
        ok = False
        error = str(exc) or exc.__class__.__name__
        log(f"scheduled backup failed: {error}")
    db_dir = cfg.backup_dir / cfg.db_name
    db_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "finished_at": iso(utcnow()),
        "ok": ok,
        "path": str(path) if path else None,
        "error": error,
    }
    (db_dir / "last-run.json").write_text(json.dumps(record, indent=2) + "\n")
    return record


def scheduler(cfg):
    """R87: run forever, one backup a day at SUITE_BACKUP_TIME UTC."""
    while True:
        moment = next_run(utcnow(), cfg.backup_time)
        log(f"next backup at {iso(moment)}")
        while (remaining := (moment - utcnow()).total_seconds()) > 0:
            time.sleep(min(remaining, 300))
        scheduled_run(cfg)
