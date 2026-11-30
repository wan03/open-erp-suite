"""Shared helpers for the tests of scripts/ (specs/distribution.md R110)."""

import shutil
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))


@pytest.fixture
def fixture_copy(tmp_path):
    """Copy a fixture directory into tmp_path and return the copy."""

    def _copy(name):
        dest = tmp_path / name
        shutil.copytree(FIXTURES / name, dest)
        return dest

    return _copy


@pytest.fixture
def suitectl(monkeypatch, capsys):
    """Run suitectl in-process: returns (exit code, stdout, stderr)."""
    from suitectl import cli

    def _run(*argv):
        code = cli.main(list(argv))
        out, err = capsys.readouterr()
        return code, out, err

    return _run


@pytest.fixture
def clean_env(monkeypatch):
    """Remove every setting of R44 from the environment."""
    from suitectl import settings

    extra = ("PGDATABASE", "PGHOST_REPLICA", "PGPORT_REPLICA", "ODOO_RC")
    names = [*settings.ALL_VARIABLES, *(n + "_FILE" for n in settings.ALL_VARIABLES)]
    for name in names + list(extra):
        # Set, then delete: monkeypatch then restores the original state, even
        # after suitectl itself changed os.environ.
        monkeypatch.setenv(name, "x")
        monkeypatch.delenv(name)
    return monkeypatch


@pytest.fixture
def suite_env(clean_env, tmp_path):
    """The settings of acceptance test 5, with the configuration in tmp_path."""
    clean_env.setenv("SUITECTL_CONFIG_PATH", str(tmp_path / "etc" / "odoo.conf"))
    clean_env.setenv("PGPASSWORD", "pg-secret-1")
    clean_env.setenv("SUITE_DB_NAME", "acme.prod")
    clean_env.setenv("SUITE_ADMIN_PASSWD", "master-pass-123456")
    clean_env.setenv("SUITE_DOMAIN", "erp.example.com")
    clean_env.setenv("SUITE_WORKERS", "3")
    return clean_env


def make_addons(root, names):
    """Create minimal addon directories (generated, so no fixture manifests are
    committed for pre-commit's addon hooks to pick up)."""
    root.mkdir(parents=True, exist_ok=True)
    for name in names:
        (root / name).mkdir(exist_ok=True)
        (root / name / "__manifest__.py").write_text(
            f"{{'name': {name!r}, 'license': 'LGPL-3', 'depends': []}}\n"
        )
    return root
