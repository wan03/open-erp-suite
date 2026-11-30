"""Configuration rendering from the environment (specs/distribution.md R41-R44)."""

import stat

import pytest


@pytest.fixture
def env(suite_env):
    return suite_env


def _options(text):
    """Return the `key = value` lines of a rendered file as a dict."""
    result = {}
    for line in text.splitlines():
        if " = " in line:
            key, value = line.split(" = ", 1)
            result[key.strip()] = value
    return result


def test_rendered_file(env, tmp_path, suitectl):
    """R41, R42, R44 (acceptance test 5): the rendered file and its masked print."""
    code, out, err = suitectl("config")
    assert code == 0, err
    path = tmp_path / "etc" / "odoo.conf"
    text = path.read_text()
    assert text.startswith("[options]\n")
    options = _options(text)
    assert options["db_password"] == "pg-secret-1"
    assert options["db_name"] == "acme.prod"
    assert options["dbfilter"] == r"^acme\.prod$"
    assert options["workers"] == "3"
    assert options["proxy_mode"] == "True"
    assert options["list_db"] == "False"
    assert options["gevent_port"] == "8072"
    assert options["with_demo"] == "False"
    assert options["data_dir"] == "/var/lib/odoo"
    assert options["addons_path"] == "/opt/suite/addons,/opt/odoo/addons"
    assert options["http_interface"] == "0.0.0.0"
    assert options["http_port"] == "8069"
    assert options["db_host"] == "db"
    assert options["db_user"] == "odoo"
    assert options["limit_time_cpu"] == "600"
    assert "smtp_server" not in options
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    printed = _options(out)
    assert printed["db_password"] == "***"
    assert printed["admin_passwd"] == "***"
    assert "pg-secret-1" not in out
    assert "master-pass-123456" not in out


def test_workers_auto(env, suitectl, monkeypatch, tmp_path):
    """R44 (acceptance test 6): `auto` is 2 x CPUs + 1, at most 16."""
    from suitectl import settings

    env.setenv("SUITE_WORKERS", "auto")
    monkeypatch.setattr(settings, "available_cpus", lambda: 2)
    assert suitectl("config")[0] == 0
    path = tmp_path / "etc" / "odoo.conf"
    assert _options(path.read_text())["workers"] == "5"
    monkeypatch.setattr(settings, "available_cpus", lambda: 12)
    assert suitectl("config")[0] == 0
    assert _options(path.read_text())["workers"] == "16"


def test_workers_too_few(env, suitectl):
    """R44 (acceptance test 6): SUITE_WORKERS=1 exits 2."""
    env.setenv("SUITE_WORKERS", "1")
    code, out, err = suitectl("config")
    assert code == 2
    assert "SUITE_WORKERS must be at least 2" in err


def test_secret_from_file(env, suitectl, tmp_path):
    """R44 (acceptance test 7): X_FILE gives the value without trailing newlines."""
    secret = tmp_path / "pg"
    secret.write_text("from-file\n")
    env.delenv("PGPASSWORD")
    env.setenv("PGPASSWORD_FILE", str(secret))
    assert suitectl("config")[0] == 0
    text = (tmp_path / "etc" / "odoo.conf").read_text()
    assert _options(text)["db_password"] == "from-file"


def test_secret_twice(env, suitectl, tmp_path):
    """R44 (acceptance test 7): both X and X_FILE set exits 2."""
    secret = tmp_path / "pg"
    secret.write_text("from-file\n")
    env.setenv("PGPASSWORD", "x")
    env.setenv("PGPASSWORD_FILE", str(secret))
    code, out, err = suitectl("config")
    assert code == 2
    assert "set only one of PGPASSWORD and PGPASSWORD_FILE" in err


def test_postgres_user_refused(env, suitectl):
    """R44 (acceptance test 7): PGUSER=postgres exits 2."""
    env.setenv("PGUSER", "postgres")
    code, out, err = suitectl("config")
    assert code == 2
    assert "PGUSER" in err


def test_missing_required(env, suitectl):
    """R44: a missing required setting exits 2 and names it."""
    env.delenv("SUITE_DOMAIN")
    code, out, err = suitectl("config")
    assert code == 2
    assert "missing required setting SUITE_DOMAIN" in err


@pytest.mark.parametrize(
    "name,value",
    [
        ("SUITE_DB_NAME", "-bad"),
        ("SUITE_ADMIN_PASSWD", "short"),
        ("SUITE_DOMAIN", "https://erp.example.com"),
        ("SUITE_AUTO_UPGRADE", "maybe"),
        ("SUITE_LOG_LEVEL", "verbose"),
        ("SUITE_BACKUP_KEEP", "0"),
        ("SUITE_BACKUP_TIME", "25:00"),
        ("SUITE_WORKERS", "65"),
    ],
)
def test_invalid_values(env, suitectl, name, value):
    """R44: values outside the documented forms exit 2 and name the setting."""
    env.setenv(name, value)
    code, out, err = suitectl("config")
    assert code == 2
    assert name in err


def test_booleans(env, suitectl):
    """R44: booleans accept true, false, 1 and 0 in any case."""
    from suitectl import settings

    for value, expected in (("TRUE", True), ("0", False), ("False", False)):
        env.setenv("SUITE_AUTO_UPGRADE", value)
        assert settings.load().auto_upgrade is expected


def test_extra_options_forbidden_key(env, suitectl, tmp_path):
    """R44 (acceptance test 8): the escape hatch may not override R42 keys."""
    extra = tmp_path / "extra.conf"
    extra.write_text("[options]\nlist_db = True\n")
    env.setenv("SUITE_EXTRA_OPTIONS_FILE", str(extra))
    code, out, err = suitectl("config")
    assert code == 2
    assert "SUITE_EXTRA_OPTIONS_FILE may not set list_db" in err


def test_extra_options_merged(env, suitectl, tmp_path):
    """R44 (acceptance test 8): other keys of the escape hatch are merged."""
    extra = tmp_path / "extra.conf"
    extra.write_text("[options]\nlimit_time_real_cron = 3600\n")
    env.setenv("SUITE_EXTRA_OPTIONS_FILE", str(extra))
    assert suitectl("config")[0] == 0
    text = (tmp_path / "etc" / "odoo.conf").read_text()
    assert "limit_time_real_cron = 3600" in text


def test_smtp(env, suitectl, tmp_path):
    """R44: SMTP keys are written only when SMTP_HOST is set; password masked."""
    env.setenv("SMTP_HOST", "smtp.example.com")
    env.setenv("SMTP_USER", "mailer")
    env.setenv("SMTP_PASSWORD", "smtp-secret")
    code, out, err = suitectl("config")
    assert code == 0, err
    options = _options((tmp_path / "etc" / "odoo.conf").read_text())
    assert options["smtp_server"] == "smtp.example.com"
    assert options["smtp_port"] == "587"
    assert options["smtp_ssl"] == "False"
    assert options["smtp_password"] == "smtp-secret"
    assert _options(out)["smtp_password"] == "***"


def test_cli_config_lists_databases(env):
    """R42: one-off commands use a separate file that sets list_db = True."""
    from suitectl import settings

    text = settings.render(settings.load(), list_db=True)
    assert _options(text)["list_db"] == "True"
    assert _options(settings.render(settings.load()))["list_db"] == "False"


def test_install_admin_password_rules(env):
    """R44: SUITE_ADMIN_PASSWORD needs 12 characters, not the login, not admin."""
    from suitectl import settings
    from suitectl.errors import SuiteError

    env.setenv("SUITE_ADMIN_LOGIN", "boss@example.com")
    for bad in ("short", "boss@example.com", "admin"):
        env.setenv("SUITE_ADMIN_PASSWORD", bad)
        with pytest.raises(SuiteError) as caught:
            settings.load(for_install=True)
        assert caught.value.code == 2
    env.setenv("SUITE_ADMIN_PASSWORD", "a-long-enough-pass")
    assert settings.load(for_install=True).admin_password == "a-long-enough-pass"


def test_environment_matches_file(env, suitectl, monkeypatch):
    """R44: Odoo 19 lets PGHOST, PGPORT, PGUSER, PGPASSWORD, PGSSLMODE and
    PGDATABASE override its configuration file, so every Odoo that suitectl starts
    sees the same values as the file: a stray PGDATABASE cannot pick another
    database."""
    import os

    monkeypatch.setenv("PGDATABASE", "some_other_db")
    monkeypatch.setenv("PGHOST_REPLICA", "elsewhere")
    assert suitectl("config")[0] == 0
    assert os.environ["PGDATABASE"] == "acme.prod"
    assert os.environ["PGHOST"] == "db"
    assert os.environ["PGUSER"] == "odoo"
    assert os.environ["PGPASSWORD"] == "pg-secret-1"
    assert os.environ["PGSSLMODE"] == "prefer"
    assert "PGHOST_REPLICA" not in os.environ
