"""Reading Odoo's output (specs/distribution.md R73, R81)."""

import sys


def test_pending_updates_parsed(monkeypatch):
    """R81, R96: the module names click-odoo-update --list-only logs, as it logs
    them (with a trailing space after the full stop)."""
    from suitectl import odoo

    line = (
        "2026-11-30 09:05:08,172 1465 INFO suite_it click_odoo_contrib.update: "
        "Updating addons for their hash changed: contacts,web. \n"
    )
    script = f"import sys; sys.stdout.write({line!r})"
    monkeypatch.setattr(
        odoo, "update_cmd", lambda conf, db, *args: [sys.executable, "-c", script]
    )
    assert odoo.pending_updates("conf", "db") == ["contacts", "web"]


def test_error_records_fail(capsys):
    """R73: an ERROR record fails the run even when the process exits 0."""
    from suitectl import odoo
    from suitectl.errors import SuiteError

    script = (
        "print('2026-11-30 09:05:08,172 1 WARNING db x: careful')\n"
        "print('2026-11-30 09:05:08,173 1 ERROR db x: broken')\n"
    )
    result = odoo.run("probe", [sys.executable, "-c", script])
    assert result.returncode == 0
    assert (result.errors, result.warnings) == (1, 1)
    try:
        odoo.check(result)
    except SuiteError as exc:
        assert exc.code == 1
    else:
        raise AssertionError("an ERROR record must fail the command")


def test_password_not_echoed(capsys):
    """R71: the admin password given to `db init` is not printed."""
    from suitectl import odoo

    odoo.run("probe", [sys.executable, "-c", "pass", "--password", "s3cret-value"])
    out, err = capsys.readouterr()
    assert "s3cret-value" not in out + err
