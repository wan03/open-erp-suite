"""Restore guards that run before any change (specs/distribution.md R88-R91)."""

import hashlib
import io
import json
import subprocess
import tarfile
import zipfile

import pytest

from conftest import make_addons


@pytest.fixture
def no_side_effects(monkeypatch):
    """Fail the test if a subprocess starts or PostgreSQL is contacted."""
    from suitectl import db

    def forbidden(*args, **kwargs):
        raise AssertionError(f"unexpected call: {args!r}")

    for name in ("Popen", "run", "call", "check_call", "check_output"):
        monkeypatch.setattr(subprocess, name, forbidden)
    monkeypatch.setattr(db, "connect", forbidden)


@pytest.fixture
def image(suite_env, tmp_path):
    """An image whose addons are base, web and contacts."""
    addons = make_addons(tmp_path / "image-addons", ["base", "web", "contacts"])
    suite_env.setenv("SUITECTL_ADDONS_PATH", str(addons))
    return suite_env


def make_backup(path, **overrides):
    """Write a valid suite backup directory (R84) and return its path."""
    path.mkdir(parents=True)
    (path / "db.dump").write_bytes(b"PGDMP fixture dump")
    buffer = io.BytesIO()
    with tarfile.open(fileobj=buffer, mode="w:gz"):
        pass
    (path / "filestore.tar.gz").write_bytes(buffer.getvalue())
    files = {}
    for name in ("db.dump", "filestore.tar.gz"):
        data = (path / name).read_bytes()
        files[name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
    manifest = {
        "format": "suite-backup-1",
        "db_name": "acme.prod",
        "created_at": "2026-11-17T02:30:00Z",
        "odoo_major_version": "19.0",
        "pins": {},
        "profiles": ["base"],
        "modules": {"base": "19.0.1.3", "web": "19.0.1.0"},
        "pg_server_version": "17.6",
        "files": files,
    }
    manifest.update(overrides)
    (path / "manifest.json").write_text(json.dumps(manifest))
    return path


def test_tampered_backup(image, tmp_path, suitectl, no_side_effects):
    """R88 step 1 (acceptance test 19): one changed byte exits 4 before any
    PostgreSQL command."""
    backup = make_backup(tmp_path / "20261117T023000Z")
    dump = backup / "db.dump"
    data = bytearray(dump.read_bytes())
    data[0] ^= 0x01
    dump.write_bytes(bytes(data))
    code, out, err = suitectl("restore", str(backup))
    assert code == 4
    assert "sha256 mismatch: db.dump" in err


def test_missing_file(image, tmp_path, suitectl, no_side_effects):
    """R88 step 1: a file named in the manifest must exist."""
    backup = make_backup(tmp_path / "20261117T023000Z")
    (backup / "filestore.tar.gz").unlink()
    code, out, err = suitectl("restore", str(backup))
    assert code == 4
    assert "missing file: filestore.tar.gz" in err


def test_size_mismatch(image, tmp_path, suitectl, no_side_effects):
    """R88 step 1: the size must match too."""
    backup = make_backup(tmp_path / "20261117T023000Z")
    with open(backup / "db.dump", "ab") as handle:
        handle.write(b"x")
    code, out, err = suitectl("restore", str(backup))
    assert code == 4
    assert "db.dump" in err


def test_missing_manifest(image, tmp_path, suitectl, no_side_effects):
    """R88 step 1: a directory without manifest.json is not a backup."""
    backup = make_backup(tmp_path / "20261117T023000Z")
    (backup / "manifest.json").unlink()
    code, out, err = suitectl("restore", str(backup))
    assert code == 4
    assert "missing file: manifest.json" in err


def test_version_guard(image, tmp_path, suitectl, no_side_effects):
    """R89 (acceptance test 20): a backup from 18.0 exits 5."""
    backup = make_backup(tmp_path / "b", odoo_major_version="18.0")
    code, out, err = suitectl("restore", str(backup))
    assert code == 5
    assert "backup is from 18.0; this image runs 19.0" in err


def test_module_guard(image, tmp_path, suitectl, no_side_effects):
    """R90 (acceptance test 21): modules the image lacks exit 6, sorted."""
    backup = make_backup(
        tmp_path / "b",
        modules={"base": "1", "zz_missing_one": "1", "aa_missing_two": "1"},
    )
    code, out, err = suitectl("restore", str(backup))
    assert code == 6
    assert "modules missing from this image: aa_missing_two, zz_missing_one" in err


def make_odoo_zip(path, **manifest):
    """An Odoo-format dump (R91): dump.sql plus a manifest with odoo_dump "1"."""
    content = {
        "odoo_dump": "1",
        "db_name": "acme",
        "version": "19.0",
        "major_version": "19.0",
        "pg_version": "17.6",
        "modules": {"base": "19.0.1.3"},
    }
    content.update(manifest)
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("dump.sql", "-- fixture\n")
        archive.writestr("manifest.json", json.dumps(content))
    return path


def test_odoo_zip_version_guard(image, tmp_path, suitectl, no_side_effects):
    """R91, R89: an Odoo-format zip from 18.0 exits 5."""
    path = make_odoo_zip(tmp_path / "acme.zip", major_version="18.0")
    code, out, err = suitectl("restore", str(path))
    assert code == 5
    assert "backup is from 18.0; this image runs 19.0" in err


def test_odoo_zip_module_guard(image, tmp_path, suitectl, no_side_effects):
    """R91, R90: an Odoo-format zip gets the module guard from its manifest."""
    path = make_odoo_zip(
        tmp_path / "acme.zip", modules={"base": "1", "web_studio_like": "1"}
    )
    code, out, err = suitectl("restore", str(path))
    assert code == 6
    assert "modules missing from this image: web_studio_like" in err


def test_unreadable_zip(image, tmp_path, suitectl, no_side_effects):
    """R91: step 1 checks that the zip is readable."""
    path = tmp_path / "broken.zip"
    path.write_bytes(b"PK\x03\x04 not really a zip")
    code, out, err = suitectl("restore", str(path))
    assert code == 4


def test_zip_without_odoo_manifest(image, tmp_path, suitectl, no_side_effects):
    """R91: a zip without dump.sql and an odoo_dump manifest is refused."""
    path = tmp_path / "other.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("readme.txt", "x")
    code, out, err = suitectl("restore", str(path))
    assert code == 4
