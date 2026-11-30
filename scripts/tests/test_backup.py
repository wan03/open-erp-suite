"""Backups: layout, atomicity, retention and schedule (specs/distribution.md R84-R87)."""

import hashlib
import json
import tarfile
from datetime import datetime, timezone

import pytest


def _complete(path, created="2026-11-01T02:30:00Z"):
    path.mkdir(parents=True)
    (path / "manifest.json").write_text(json.dumps({"created_at": created}))


def test_retention(tmp_path):
    """R85, R86 (acceptance test 17): keep the 14 newest untagged backups and the
    3 newest pre-upgrade ones; never touch partial directories or other files."""
    from suitectl import backup

    acme = tmp_path / "acme"
    for day in range(1, 17):
        _complete(acme / f"202611{day:02d}T023000Z")
    for day in range(1, 5):
        _complete(acme / f"202611{day:02d}T010000Z-pre-upgrade")
    (acme / ".20261117T023000Z.partial").mkdir()
    (acme / "notes.txt").write_text("keep me\n")
    _complete(acme / "20261117T023000Z")

    backup.apply_retention(acme, keep=14)

    remaining = sorted(p.name for p in acme.iterdir())
    expected_plain = [f"202611{day:02d}T023000Z" for day in range(4, 18)]
    expected_pre = [f"202611{day:02d}T010000Z-pre-upgrade" for day in range(2, 5)]
    assert remaining == sorted(
        expected_plain + expected_pre + [".20261117T023000Z.partial", "notes.txt"]
    )


def test_retention_ignores_incomplete(tmp_path):
    """R86: a directory without manifest.json is not a backup and is kept."""
    from suitectl import backup

    acme = tmp_path / "acme"
    (acme / "20261101T023000Z").mkdir(parents=True)
    _complete(acme / "20261102T023000Z")
    _complete(acme / "20261103T023000Z")
    backup.apply_retention(acme, keep=1)
    assert sorted(p.name for p in acme.iterdir()) == [
        "20261101T023000Z",
        "20261103T023000Z",
    ]


class FakeDatabase:
    """Stands in for PostgreSQL in R84 tests."""

    def __init__(self):
        self.closed = False

    def server_version(self):
        return "17.6"

    def server_major(self):
        return 17

    def installed_modules(self):
        return {"base": "19.0.1.3", "web": "19.0.1.0"}

    def get_param(self, key):
        return {"suite.profiles": "base,website"}.get(key)

    def close(self):
        self.closed = True


@pytest.fixture
def backup_env(suite_env, tmp_path, monkeypatch):
    from suitectl import backup

    suite_env.setenv("SUITE_BACKUP_DIR", str(tmp_path / "backups"))
    suite_env.setenv("SUITECTL_DATA_DIR", str(tmp_path / "data"))
    pins = tmp_path / "pins.json"
    pins.write_text(json.dumps({"odoo_commit": "1" * 40}))
    suite_env.setenv("SUITECTL_PINS_PATH", str(pins))
    monkeypatch.setattr(backup, "open_database", lambda cfg, name: FakeDatabase())
    monkeypatch.setattr(backup, "pg_dump_major", lambda: 17)

    def fake_dump(cfg, target):
        target.write_bytes(b"PGDMP fake dump")

    monkeypatch.setattr(backup, "pg_dump", fake_dump)
    return tmp_path


def _sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_backup_layout(backup_env):
    """R84: one directory with db.dump, filestore.tar.gz and manifest.json."""
    from suitectl import backup, settings

    store = backup_env / "data" / "filestore" / "acme.prod" / "ab"
    store.mkdir(parents=True)
    (store / "abcdef").write_bytes(b"hello suite")
    now = datetime(2026, 11, 17, 2, 30, tzinfo=timezone.utc)

    path = backup.run_backup(settings.load(), tag="manual", now=now)

    assert path == backup_env / "backups" / "acme.prod" / "20261117T023000Z-manual"
    assert sorted(p.name for p in path.iterdir()) == [
        "db.dump",
        "filestore.tar.gz",
        "manifest.json",
    ]
    manifest = json.loads((path / "manifest.json").read_text())
    assert manifest["format"] == "suite-backup-1"
    assert manifest["db_name"] == "acme.prod"
    assert manifest["created_at"] == "2026-11-17T02:30:00Z"
    assert manifest["odoo_major_version"] == "19.0"
    assert manifest["pins"] == {"odoo_commit": "1" * 40}
    assert manifest["profiles"] == ["base", "website"]
    assert manifest["modules"] == {"base": "19.0.1.3", "web": "19.0.1.0"}
    assert manifest["pg_server_version"] == "17.6"
    for name in ("db.dump", "filestore.tar.gz"):
        assert manifest["files"][name] == {
            "sha256": _sha(path / name),
            "bytes": (path / name).stat().st_size,
        }
    with tarfile.open(path / "filestore.tar.gz") as tar:
        assert "ab/abcdef" in tar.getnames()
        assert tar.extractfile("ab/abcdef").read() == b"hello suite"
    assert not [p for p in path.parent.iterdir() if p.name.startswith(".")]


def test_backup_without_filestore(backup_env):
    """R84: the filestore archive is empty when the directory does not exist."""
    from suitectl import backup, settings

    path = backup.run_backup(settings.load())
    with tarfile.open(path / "filestore.tar.gz") as tar:
        assert tar.getnames() == []


def test_backup_failure_removes_partial(backup_env, monkeypatch):
    """R85: a failed backup removes its partial directory and fails."""
    from suitectl import backup, settings
    from suitectl.errors import SuiteError

    def broken_dump(cfg, target):
        target.write_bytes(b"half")
        raise SuiteError(1, "pg_dump failed")

    monkeypatch.setattr(backup, "pg_dump", broken_dump)
    with pytest.raises(SuiteError):
        backup.run_backup(settings.load())
    db_dir = backup_env / "backups" / "acme.prod"
    assert list(db_dir.iterdir()) == []


def test_old_pg_dump_refused(backup_env, monkeypatch):
    """R54: backup refuses with exit 2 when pg_dump is older than the server."""
    from suitectl import backup, settings
    from suitectl.errors import SuiteError

    monkeypatch.setattr(backup, "pg_dump_major", lambda: 16)
    with pytest.raises(SuiteError) as caught:
        backup.run_backup(settings.load())
    assert caught.value.code == 2


def test_bad_tag_refused(backup_env):
    """R84, R86: a tag is a lower-case word, so that the name stays a backup name."""
    from suitectl import backup, settings
    from suitectl.errors import SuiteError

    with pytest.raises(SuiteError) as caught:
        backup.run_backup(settings.load(), tag="Bad Tag")
    assert caught.value.code == 2


def test_next_run():
    """R87: the scheduler runs once a day at SUITE_BACKUP_TIME, UTC."""
    from suitectl import backup

    before = datetime(2026, 11, 17, 1, 0, tzinfo=timezone.utc)
    after = datetime(2026, 11, 17, 2, 30, tzinfo=timezone.utc)
    assert backup.next_run(before, "02:30") == datetime(
        2026, 11, 17, 2, 30, tzinfo=timezone.utc
    )
    assert backup.next_run(after, "02:30") == datetime(
        2026, 11, 18, 2, 30, tzinfo=timezone.utc
    )


def test_scheduler_records_runs(backup_env, monkeypatch):
    """R87: each run writes last-run.json, and a failure keeps the schedule."""
    from suitectl import backup, settings
    from suitectl.errors import SuiteError

    cfg = settings.load()
    calls = []

    def flaky(cfg, tag=None, now=None):
        calls.append(1)
        if len(calls) == 1:
            raise SuiteError(1, "disk full")
        return backup_env / "backups" / "acme.prod" / "x"

    monkeypatch.setattr(backup, "run_backup", flaky)
    backup.scheduled_run(cfg)
    last = json.loads(
        (backup_env / "backups" / "acme.prod" / "last-run.json").read_text()
    )
    assert last["ok"] is False and "disk full" in last["error"]
    backup.scheduled_run(cfg)
    last = json.loads(
        (backup_env / "backups" / "acme.prod" / "last-run.json").read_text()
    )
    assert last["ok"] is True and last["error"] is None
    assert last["path"].endswith("/x")
