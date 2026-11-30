"""`suitectl install`, `upgrade` and `serve` (specs/distribution.md R43, R70-R81)."""

import os
import sys

from suitectl import addons, catalogue, db, odoo, paths, settings
from suitectl.console import log, out
from suitectl.errors import DB_MISSING, NOT_INSTALLED, USAGE, SuiteError

PROFILES_PARAM = "suite.profiles"


def _distribution():
    dist = catalogue.load(paths.distribution_dir())
    dist.fail_on_problems()
    return dist


def _query(cfg, method, *args):
    database = db.Database(db.connect(cfg, cfg.db_name))
    try:
        return getattr(database, method)(*args)
    finally:
        database.close()


def recorded_profiles(cfg):
    value = _query(cfg, "get_param", PROFILES_PARAM) or ""
    return [p for p in value.split(",") if p]


def _check_installed(cfg, modules):
    """R72: `module install` skips unknown names silently, so read the states."""
    states = _query(cfg, "module_states", modules)
    missing = [m for m in modules if states.get(m) != "installed"]
    if missing:
        raise SuiteError(NOT_INSTALLED, "not installed: " + ", ".join(missing))


def install(cfg, profiles, country=None, lang="en_US", with_demo=False):
    """R70-R76."""
    resolution = catalogue.resolve(
        _distribution(), profiles, available=addons.image_modules()
    )
    db.wait_for_server(cfg)
    exists = db.database_exists(cfg, cfg.db_name)
    if exists and with_demo:
        raise SuiteError(USAGE, "--with-demo is accepted only for a new database")
    settings.write_config(cfg)
    with settings.cli_config(cfg) as conf:
        pending_before = []
        if not exists:
            args = [
                "db",
                "-c",
                str(conf),
                "init",
                cfg.db_name,
                "--language",
                lang,
                "--username",
                cfg.admin_login,
                "--password",
                cfg.admin_password,
            ]
            country = country or resolution.country
            if country:
                args += ["--country", country.lower()]
            if with_demo:
                args.append("--with-demo")
            odoo.check(odoo.run("create the database", odoo.odoo_cmd(*args)))
        else:
            pending_before = odoo.pending_updates(conf, cfg.db_name)
        states = _query(cfg, "module_states", resolution.modules)
        missing = [m for m in resolution.modules if states.get(m) != "installed"]
        if missing:
            odoo.install_modules(conf, cfg.db_name, missing)
        else:
            log("every module of the profiles is installed already")
        _check_installed(cfg, resolution.modules)
        names = sorted(set(recorded_profiles(cfg)) | set(resolution.profiles))
        odoo.set_params(
            conf,
            cfg.db_name,
            {
                "web.base.url": f"https://{cfg.domain}",
                "web.base.url.freeze": "True",
                "report.url": "http://127.0.0.1:8069",
                PROFILES_PARAM: ",".join(names),
            },
        )
        if pending_before:
            # Storing hashes now would hide those updates from `upgrade`.
            log(
                "WARNING: updates are pending ("
                + ", ".join(pending_before)
                + "); run: suitectl upgrade"
            )
        else:
            odoo.compute_hashes(conf, cfg.db_name)
    out(f"installed profiles: {','.join(names)}")
    return 0


def expected_modules(roots, graph):
    """Installed modules the profiles explain: their dependencies and the
    auto-install modules those dependencies trigger (R81 step 4)."""
    expected = set()
    todo = [m for m in roots if m in graph]
    while True:
        while todo:
            name = todo.pop()
            if name in expected or name not in graph:
                continue
            expected.add(name)
            todo.extend(graph[name][1])
        triggered = [
            name
            for name, (auto, deps) in graph.items()
            if auto and name not in expected and all(d in expected for d in deps)
        ]
        if not triggered:
            return expected
        todo.extend(triggered)


def _report_extras(cfg, resolution):
    graph = _query(cfg, "installed_graph")
    extras = sorted(set(graph) - expected_modules(resolution.modules, graph))
    if extras:
        log(
            "WARNING: installed but in no recorded profile (not uninstalled): "
            + ", ".join(extras)
        )


def upgrade(cfg, no_backup=False, update_all=False, list_only=False):
    """R81."""
    from suitectl import backup

    db.wait_for_server(cfg)
    if not db.database_exists(cfg, cfg.db_name):
        raise SuiteError(DB_MISSING, f"database {cfg.db_name} does not exist")
    with settings.cli_config(cfg) as conf:
        pending = odoo.pending_updates(conf, cfg.db_name)
        if list_only:
            for name in pending:
                out(name)
            return 0
        profiles = recorded_profiles(cfg) or ["base"]
        resolution = catalogue.resolve(
            _distribution(), profiles, available=addons.image_modules()
        )
        states = _query(cfg, "module_states", resolution.modules)
        missing = [m for m in resolution.modules if states.get(m) != "installed"]
        if not (pending or missing or update_all):
            log("nothing to upgrade")
            _report_extras(cfg, resolution)
            return 0
        backup_path = None
        if not no_backup and cfg.backup_before_upgrade:
            backup_path = backup.run_backup(cfg, tag=backup.PRE_UPGRADE)
        try:
            args = ["--update-all"] if update_all else []
            odoo.check(
                odoo.run("update modules", odoo.update_cmd(conf, cfg.db_name, *args))
            )
            if missing:
                odoo.install_modules(conf, cfg.db_name, missing)
                _check_installed(cfg, resolution.modules)
        except SuiteError:
            if backup_path:
                out(f"upgrade failed; the pre-upgrade backup is {backup_path}")
            else:
                out("upgrade failed; no pre-upgrade backup was made")
            raise
        _report_extras(cfg, resolution)
    out("upgrade done")
    return 0


def serve(cfg):
    """R43: check the database, upgrade if asked, then become the Odoo server."""
    path = settings.write_config(cfg)
    db.wait_for_server(cfg)
    if not db.database_exists(cfg, cfg.db_name):
        raise SuiteError(
            DB_MISSING,
            f"database {cfg.db_name} does not exist; "
            "run: suitectl install --profile <name>",
        )
    if cfg.auto_upgrade:
        upgrade(cfg)
    argv = odoo.odoo_cmd("server", "-c", str(path))
    log("starting: " + " ".join(argv))
    sys.stdout.flush()
    os.execv(argv[0], argv)
