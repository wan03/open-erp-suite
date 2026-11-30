"""Build-time checks of the image (specs/distribution.md R14, R20, R33, R35), with
the image's directories replaced by temporary ones."""

import json

import pytest
from conftest import make_addons

CATALOGUE = """
[module.base]
source = "community"
licence = "LGPL-3"

[module.mis_builder]
source = "oca"
repo = "OCA/mis-builder"
licence = "AGPL-3"

[module.l10n_probe]
source = "suite"
licence = "LGPL-3"
"""


@pytest.fixture
def image(tmp_path, monkeypatch):
    dist = tmp_path / "distribution"
    (dist / "profiles").mkdir(parents=True)
    (dist / "modules.toml").write_text(CATALOGUE)
    (dist / "profiles" / "base.toml").write_text(
        'name = "base"\ntitle = "Base"\ndescription = "x"\nmodules = ["base"]\n'
    )
    (dist / "requirements.txt").write_text("lock\n")
    (dist / "requirements-unreleased.txt").write_text("unreleased\n")
    community = make_addons(tmp_path / "odoo-addons", ["base"])
    oca = tmp_path / "site-packages" / "odoo" / "addons"
    suite = tmp_path / "suite-addons"
    for directory, name, licence in (
        (oca, "mis_builder", "AGPL-3"),
        (suite, "l10n_probe", "LGPL-3"),
    ):
        (directory / name).mkdir(parents=True)
        (directory / name / "__manifest__.py").write_text(
            f"{{'name': 'x', 'version': '19.0.1.0.0', 'license': {licence!r}}}\n"
        )
    monkeypatch.setenv("SUITECTL_DISTRIBUTION_DIR", str(dist))
    monkeypatch.setenv("SUITECTL_ADDONS_PATH", f"{suite},{community},{oca}")
    monkeypatch.setenv("SUITECTL_COMMUNITY_PATH", str(community))
    found = {
        "base": community / "base",
        "mis_builder": oca / "mis_builder",
        "l10n_probe": suite / "l10n_probe",
    }
    return tmp_path, found


def _lookup(found):
    return lambda names: {n: str(found[n]) if n in found else None for n in names}


def test_catalogue_matches_image(image):
    """R33: every catalogue module is in the image, and nothing else is."""
    from suitectl import catalogue, paths
    from suitectl import image as image_module

    root, found = image
    dist = catalogue.load(paths.distribution_dir())
    assert image_module.check_catalogue(dist, lookup=_lookup(found)) == []


def test_catalogue_module_missing(image):
    """R33: a catalogue module that Odoo cannot find fails the build."""
    from suitectl import catalogue, paths
    from suitectl import image as image_module

    root, found = image
    del found["mis_builder"]
    dist = catalogue.load(paths.distribution_dir())
    problems = image_module.check_catalogue(dist, lookup=_lookup(found))
    assert "R33: mis_builder: in the catalogue but not in the image" in problems


def test_addon_without_catalogue_entry(image):
    """R33: a non-Community addon in the image needs a catalogue entry."""
    from suitectl import catalogue, paths
    from suitectl import image as image_module

    root, found = image
    extra = root / "site-packages" / "odoo" / "addons" / "stray_addon"
    extra.mkdir()
    (extra / "__manifest__.py").write_text("{'name': 'x', 'license': 'AGPL-3'}\n")
    dist = catalogue.load(paths.distribution_dir())
    problems = image_module.check_catalogue(dist, lookup=_lookup(found))
    assert "R33: stray_addon: in the image but not in the catalogue" in problems


def test_manifest_licence_differs(image):
    """R20: the build fails if a manifest's licence differs from the catalogue's."""
    from suitectl import catalogue, paths
    from suitectl import image as image_module

    root, found = image
    (found["mis_builder"] / "__manifest__.py").write_text(
        "{'name': 'x', 'license': 'LGPL-3'}\n"
    )
    dist = catalogue.load(paths.distribution_dir())
    problems = image_module.check_catalogue(dist, lookup=_lookup(found))
    assert any(p.startswith("R20: mis_builder") for p in problems), problems


def test_pins_and_licences(image):
    """R14, R35: pins.json and LICENSES.json list the non-Community addons; an
    addon licence outside standards/licences.md fails."""
    from suitectl import catalogue, paths
    from suitectl import image as image_module

    root, found = image
    pins = image_module.write_pins("a" * 40, "b" * 40, target=root / "pins.json")
    assert set(pins) == {
        "odoo_commit",
        "suite_commit",
        "lock_sha256",
        "unreleased_sha256",
        "addons",
        "python",
        "built_at",
    }
    assert set(pins["addons"]) == {"mis_builder", "l10n_probe"}
    assert json.loads((root / "pins.json").read_text())["odoo_commit"] == "a" * 40
    dist = catalogue.load(paths.distribution_dir())
    assert image_module.write_licences(dist, "b" * 40, target=root / "L.json") == []
    listed = json.loads((root / "L.json").read_text())
    assert {a["name"] for a in listed["addons"]} == {"mis_builder", "l10n_probe"}
    assert listed["python"], "the virtualenv's distributions are listed"
    (found["l10n_probe"] / "__manifest__.py").write_text(
        "{'name': 'x', 'license': 'GPL-2'}\n"
    )
    problems = image_module.write_licences(dist, "b" * 40, target=root / "L.json")
    assert problems == ["R35: l10n_probe: licence GPL-2 is not allowed"]
