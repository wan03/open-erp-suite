"""`suitectl restore` (specs/distribution.md R88-R91).

Every check that can refuse a backup (integrity, version, modules) runs before
PostgreSQL is contacted or any file is changed.
"""

import json
import os
import subprocess
import tarfile
import zipfile
from pathlib import Path

from suitectl import addons, backup, db, odoo, paths, settings
from suitectl.console import log, out
from suitectl.errors import (
    BACKUP_INTEGRITY,
    BACKUP_MODULES,
    BACKUP_VERSION,
    DB_EXISTS,
    ODOO_ERROR,
    SuiteError,
)


def verify_directory(path):
    """R88 step 1: every file of the manifest exists with its size and sha256."""
    manifest_path = path / "manifest.json"
    if not manifest_path.is_file():
        raise SuiteError(BACKUP_INTEGRITY, "missing file: manifest.json")
    try:
        manifest = json.loads(manifest_path.read_text())
        files = manifest["files"]
    except (ValueError, KeyError, TypeError) as exc:
        raise SuiteError(BACKUP_INTEGRITY, f"unreadable manifest.json: {exc}") from exc
    for name in ("db.dump", "filestore.tar.gz"):
        if name not in files:
            raise SuiteError(BACKUP_INTEGRITY, f"manifest.json does not list {name}")
    for name, expected in sorted(files.items()):
        target = path / name
        if Path(name).name != name or not target.is_file():
            raise SuiteError(BACKUP_INTEGRITY, f"missing file: {name}")
        if target.stat().st_size != expected.get("bytes"):
            raise SuiteError(BACKUP_INTEGRITY, f"size mismatch: {name}")
        if backup.sha256_of(target) != expected.get("sha256"):
            raise SuiteError(BACKUP_INTEGRITY, f"sha256 mismatch: {name}")
    return manifest


def read_odoo_zip(path):
    """R91: an Odoo dump zip, checked only for readability."""
    try:
        with zipfile.ZipFile(path) as archive:
            names = set(archive.namelist())
            if "dump.sql" not in names or "manifest.json" not in names:
                raise SuiteError(
                    BACKUP_INTEGRITY, f"{path} has no dump.sql and manifest.json"
                )
            bad = archive.testzip()
            if bad:
                raise SuiteError(BACKUP_INTEGRITY, f"{path}: damaged member {bad}")
            manifest = json.loads(archive.read("manifest.json"))
    except (zipfile.BadZipFile, OSError, ValueError) as exc:
        raise SuiteError(BACKUP_INTEGRITY, f"cannot read {path}: {exc}") from exc
    if not isinstance(manifest, dict) or str(manifest.get("odoo_dump")) != "1":
        raise SuiteError(BACKUP_INTEGRITY, f"{path} is not an Odoo dump (odoo_dump)")
    return manifest


def check_guards(major, modules):
    """R89 and R90."""
    if major != paths.ODOO_MAJOR:
        raise SuiteError(
            BACKUP_VERSION,
            f"backup is from {major}; this image runs {paths.ODOO_MAJOR}",
        )
    available = addons.image_modules()
    if available is None:
        available = set(addons.scan())
    missing = sorted(set(modules or ()) - available)
    if missing:
        raise SuiteError(
            BACKUP_MODULES, "modules missing from this image: " + ", ".join(missing)
        )


def _set_aside(path):
    """R88 step 4: an existing filestore is renamed, never deleted."""
    if path.exists():
        stamp = backup.utcnow().strftime("%Y%m%dT%H%M%SZ")
        moved = path.with_name(f"{path.name}.replaced-{stamp}")
        path.rename(moved)
        log(f"existing filestore moved to {moved}")


def restore(cfg, source, force=False, copy=False, neutralize=False, no_upgrade=False):
    """R88-R91."""
    from suitectl import operations

    source = Path(source)
    is_zip = source.is_file() and source.suffix.lower() == ".zip"
    if is_zip:
        manifest = read_odoo_zip(source)
        check_guards(str(manifest.get("major_version")), manifest.get("modules"))
    elif source.is_dir():
        manifest = verify_directory(source)
        check_guards(str(manifest.get("odoo_major_version")), manifest.get("modules"))
    else:
        raise SuiteError(BACKUP_INTEGRITY, f"missing file: {source}")

    db.wait_for_server(cfg)
    if db.database_exists(cfg, cfg.db_name):
        if not force:
            raise SuiteError(
                DB_EXISTS, f"database {cfg.db_name} exists; use --force to replace it"
            )
        log(f"dropping database {cfg.db_name} (--force)")
        db.drop_database(cfg, cfg.db_name)
    filestore = paths.data_dir() / "filestore" / cfg.db_name
    _set_aside(filestore)
    settings.write_config(cfg)
    with settings.cli_config(cfg) as conf:
        if is_zip:
            args = ["db", "-c", str(conf), "load"]
            if neutralize:
                args.append("--neutralize")
            if not copy:
                args.append("--move")
            args += [cfg.db_name, str(source)]
            odoo.check(odoo.run("load the Odoo dump", odoo.odoo_cmd(*args)))
        else:
            db.create_database(cfg, cfg.db_name)
            jobs = str(max(1, len(os.sched_getaffinity(0))))
            proc = subprocess.run(
                [
                    "pg_restore",
                    "--no-owner",
                    "--no-acl",
                    "--exit-on-error",
                    f"--jobs={jobs}",
                    f"--dbname={cfg.db_name}",
                    str(source / "db.dump"),
                ],
                env=cfg.pg_environ(),
                check=False,
            )
            if proc.returncode != 0:
                raise SuiteError(ODOO_ERROR, "pg_restore failed")
            filestore.mkdir(parents=True)
            with tarfile.open(source / "filestore.tar.gz") as tar:
                tar.extractall(filestore, filter="data")
            if copy:
                odoo.shell(
                    conf,
                    cfg.db_name,
                    'env["ir.config_parameter"].init(force=True)\nenv.cr.commit()\n',
                    "give the copy a new identity",
                )
            if neutralize:
                odoo.check(
                    odoo.run(
                        "neutralize",
                        odoo.odoo_cmd("neutralize", "-c", str(conf), "-d", cfg.db_name),
                    )
                )
    if not no_upgrade:
        operations.upgrade(cfg, no_backup=True)
    out(f"restored {source} into {cfg.db_name}")
    return 0
