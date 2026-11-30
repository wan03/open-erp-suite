"""Install and upgrade flows with PostgreSQL and Odoo replaced by fakes
(specs/distribution.md R70, R81). The real runs are in CI (R103, R105)."""

from pathlib import Path

import pytest


@pytest.fixture
def no_database(monkeypatch):
    from suitectl import db

    def forbidden(*args, **kwargs):
        raise AssertionError("PostgreSQL must not be contacted")

    monkeypatch.setattr(db, "wait_for_server", forbidden)
    monkeypatch.setattr(db, "connect", forbidden)


def test_install_resolves_first(suite_env, fixture_copy, suitectl, no_database):
    """R70: profiles are resolved before PostgreSQL is touched; an error exits 2."""
    suite_env.setenv("SUITECTL_DISTRIBUTION_DIR", str(fixture_copy("profiles_basic")))
    suite_env.setenv("SUITE_ADMIN_LOGIN", "boss@example.com")
    suite_env.setenv("SUITE_ADMIN_PASSWORD", "a-long-enough-pass")
    code, out, err = suitectl("install", "--profile", "nope")
    assert code == 2
    assert "unknown profile: nope" in err


def test_install_needs_admin(suite_env, fixture_copy, suitectl, no_database):
    """R44: install requires SUITE_ADMIN_LOGIN and SUITE_ADMIN_PASSWORD."""
    suite_env.setenv("SUITECTL_DISTRIBUTION_DIR", str(fixture_copy("profiles_basic")))
    code, out, err = suitectl("install", "--profile", "base")
    assert code == 2
    assert "missing required setting SUITE_ADMIN_LOGIN" in err


@pytest.fixture
def fake_instance(suite_env, fixture_copy, monkeypatch, tmp_path):
    """An existing database with one pending update, Odoo runs recorded."""
    from suitectl import backup, db, odoo, operations

    suite_env.setenv("SUITECTL_DISTRIBUTION_DIR", str(fixture_copy("profiles_basic")))
    calls = []
    monkeypatch.setattr(db, "wait_for_server", lambda cfg: None)
    monkeypatch.setattr(db, "database_exists", lambda cfg, name: True)
    monkeypatch.setattr(odoo, "pending_updates", lambda conf, name: ["web"])
    monkeypatch.setattr(operations, "recorded_profiles", lambda cfg: ["base"])

    def query(cfg, method, *args):
        if method == "module_states":
            return {name: "installed" for name in args[0]}
        if method == "installed_graph":
            return {"base": (False, []), "web": (False, ["base"])}
        raise AssertionError(method)

    monkeypatch.setattr(operations, "_query", query)
    backup_dir = tmp_path / "backups" / "acme.prod" / "20261130T020000Z-pre-upgrade"

    def fake_backup(cfg, tag=None, now=None):
        calls.append(("backup", tag))
        return backup_dir

    monkeypatch.setattr(backup, "run_backup", fake_backup)
    return calls, backup_dir


def test_failed_upgrade_names_backup(fake_instance, monkeypatch, suitectl):
    """R81 steps 1 and 5 (acceptance test 23): a failed update exits 1 and names
    the pre-upgrade backup."""
    from suitectl import odoo

    calls, backup_dir = fake_instance
    monkeypatch.setattr(
        odoo,
        "run",
        lambda what, argv, **kw: odoo.Run(what, 0, 1, 0, ["ERROR in post_init_hook"]),
    )
    code, out, err = suitectl("upgrade")
    assert code == 1
    assert calls == [("backup", "pre-upgrade")]
    assert f"upgrade failed; the pre-upgrade backup is {backup_dir}" in out


def test_upgrade_backup_failure_changes_nothing(fake_instance, monkeypatch, suitectl):
    """R81 step 1: if the backup fails, stop with its code and run no update."""
    from suitectl import backup, odoo
    from suitectl.errors import SuiteError

    def broken(cfg, tag=None, now=None):
        raise SuiteError(2, "pg_dump 16 is older than the PostgreSQL 17 server")

    monkeypatch.setattr(backup, "run_backup", broken)
    monkeypatch.setattr(
        odoo,
        "run",
        lambda *a, **k: pytest.fail("no update may run after a failed backup"),
    )
    code, out, err = suitectl("upgrade")
    assert code == 2


def test_upgrade_no_backup(fake_instance, monkeypatch, suitectl):
    """R81: --no-backup skips step 1; a successful update exits 0."""
    from suitectl import odoo

    calls, _ = fake_instance
    ran = []
    monkeypatch.setattr(
        odoo,
        "run",
        lambda what, argv, **kw: ran.append(argv) or odoo.Run(what, 0, 0, 0, []),
    )
    code, out, err = suitectl("upgrade", "--no-backup")
    assert code == 0, err
    assert calls == []
    assert len(ran) == 1 and Path(ran[0][0]).name == "click-odoo-update"


def test_list_only_changes_nothing(fake_instance, monkeypatch, suitectl):
    """R81: --list-only prints the modules and makes no backup."""
    from suitectl import odoo

    calls, _ = fake_instance
    monkeypatch.setattr(odoo, "run", lambda *a, **k: pytest.fail("nothing may run"))
    code, out, err = suitectl("upgrade", "--list-only")
    assert code == 0
    assert out == "web\n"
    assert calls == []


def test_expected_modules_follow_auto_install():
    """R81 step 4: dependencies and triggered auto-install modules are explained
    by the profiles; anything else is reported."""
    from suitectl import operations

    graph = {
        "base": (False, []),
        "web": (False, ["base"]),
        "sale": (False, ["web"]),
        "stock": (False, ["web"]),
        "sale_stock": (True, ["sale", "stock"]),
        "board": (False, ["web"]),
    }
    expected = operations.expected_modules(["sale", "stock"], graph)
    assert expected == {"base", "web", "sale", "stock", "sale_stock"}
    assert set(graph) - expected == {"board"}
