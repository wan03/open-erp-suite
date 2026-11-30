"""Profile checks on installed addons (specs/oca-replacements.md R12, R13)."""

import subprocess
import sys

import pytest

from conftest import SCRIPTS

CATALOGUE = """
[module.base]
source = "community"
licence = "LGPL-3"

[module.web]
source = "community"
licence = "LGPL-3"

[module.alpha_oca]
source = "oca"
repo = "OCA/x"
licence = "AGPL-3"

[module.beta_dep]
source = "oca"
repo = "OCA/x"
licence = "LGPL-3"
dependency_only = true

[module.website_sale_resource_booking]
source = "oca"
repo = "OCA/e-commerce"
licence = "AGPL-3"
"""


def manifest(licence, depends):
    return "{'name': 'x', 'license': %r, 'depends': %r}\n" % (licence, depends)


@pytest.fixture
def layout(tmp_path):
    """A distribution with one profile, a Community dir and an OCA dir."""
    dist = tmp_path / "distribution"
    (dist / "profiles").mkdir(parents=True)
    (dist / "modules.toml").write_text(CATALOGUE)
    (dist / "profiles" / "base.toml").write_text(
        'name = "base"\ntitle = "Base"\ndescription = "x"\nmodules = ["base", "web"]\n'
    )
    (dist / "profiles" / "extra.toml").write_text(
        'name = "extra"\ntitle = "Extra"\ndescription = "x"\nmodules = ["alpha_oca"]\n'
    )
    community = tmp_path / "community"
    oca = tmp_path / "oca"
    addons = {
        community / "base": manifest("LGPL-3", []),
        community / "web": manifest("LGPL-3", ["base"]),
        oca / "alpha_oca": manifest("AGPL-3", ["web", "beta_dep"]),
        oca / "beta_dep": manifest("LGPL-3", ["base"]),
    }
    for path, text in addons.items():
        path.mkdir(parents=True)
        (path / "__manifest__.py").write_text(text)
    booking = oca / "website_sale_resource_booking"
    for sub in ("models", "controllers", "tests"):
        (booking / sub).mkdir(parents=True)
    (booking / "__manifest__.py").write_text(manifest("AGPL-3", ["web"]))
    (booking / "models" / "resource_booking.py").write_text(
        "from odoo.tests import Form\n"
    )
    (booking / "controllers" / "main.py").write_text(
        "from odoo import http\nfrom odoo.tests.common import Form\n"
    )
    (booking / "models" / "clean.py").write_text("from odoo import models\n")
    (booking / "tests" / "test_x.py").write_text("from odoo.tests import Form\n")
    return tmp_path


def run(layout, *extra):
    proc = subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "check-profiles"),
            "--distribution",
            str(layout / "distribution"),
            "--addons-path",
            f"{layout / 'oca'},{layout / 'community'}",
            "--community-path",
            str(layout / "community"),
            *extra,
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout + proc.stderr


def test_licences_of_closure(layout):
    """oca-replacements R12 (acceptance test 6): the closure is printed with each
    licence, and every licence is AGPL-3 or LGPL-3."""
    code, out = run(layout)
    assert code == 0, out
    for line in ("alpha_oca\tAGPL-3", "beta_dep\tLGPL-3", "base\tLGPL-3"):
        assert line in out


def test_other_licence_fails(layout):
    """oca-replacements R12 (acceptance test 6): a GPL-2 manifest fails, named."""
    (layout / "oca" / "beta_dep" / "__manifest__.py").write_text(
        manifest("GPL-2", ["base"])
    )
    code, out = run(layout)
    assert code == 1
    assert "R12: beta_dep has licence GPL-2" in out


def test_missing_dependency(layout):
    """R33: a module of the closure must be on the addons path."""
    (layout / "oca" / "beta_dep" / "__manifest__.py").unlink()
    code, out = run(layout)
    assert code == 1
    assert "beta_dep" in out and "not found" in out


def test_test_framework_import_reported(layout):
    """oca-replacements R13 (acceptance test 7): imports of odoo.tests outside
    tests/ are reported, file by file."""
    code, out = run(layout, "--module", "website_sale_resource_booking")
    assert code == 1
    assert "website_sale_resource_booking/models/resource_booking.py" in out
    assert "website_sale_resource_booking/controllers/main.py" in out
    assert "clean.py" not in out
    assert "tests/test_x.py" not in out


def test_profiles_clean(layout):
    """oca-replacements R13 (acceptance test 7): the profiles report nothing."""
    code, out = run(layout)
    assert code == 0, out
    assert "R13" not in out


@pytest.mark.parametrize(
    "source",
    [
        "import odoo.tests\n",
        "from odoo import tests\n",
        "from odoo.tests.common import TransactionCase\n",
        "def f():\n    from odoo.tests import tagged\n",
    ],
)
def test_import_forms(layout, source):
    """oca-replacements R13: every import form of the test framework counts."""
    (layout / "oca" / "alpha_oca" / "hooks.py").write_text(source)
    code, out = run(layout)
    assert code == 1
    assert "alpha_oca/hooks.py" in out
