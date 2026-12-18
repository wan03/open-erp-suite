"""Profile resolution and `suitectl profiles` (specs/distribution.md R21-R23)."""

import json

import pytest


@pytest.fixture
def dist(fixture_copy, monkeypatch):
    path = fixture_copy("profiles_basic")
    monkeypatch.setenv("SUITECTL_DISTRIBUTION_DIR", str(path))
    return path


def test_resolution_order(dist, suitectl):
    """R21, R22, R23 (acceptance test 1): `profiles show sales` prints the closure
    under `requires`, plus base, sorted by name."""
    code, out, err = suitectl("profiles", "show", "sales")
    assert code == 0, err
    assert out == "base\nsale_management\nstock\nweb\n"


def test_cycle(dist, suitectl):
    """R22 (acceptance test 2): a cycle in `requires` exits 2 and names the cycle."""
    path = dist / "profiles" / "inventory.toml"
    path.write_text(path.read_text() + 'requires = ["sales"]\n')
    code, out, err = suitectl("profiles", "show", "sales")
    assert code == 2
    assert "cycle: sales -> inventory -> sales" in err
    assert out == ""


def test_unknown_module(dist, suitectl):
    """R22 (acceptance test 3): a module without a catalogue entry exits 2."""
    (dist / "profiles" / "x.toml").write_text(
        'name = "x"\ntitle = "X"\ndescription = "X."\nmodules = ["no_such_module"]\n'
    )
    code, out, err = suitectl("profiles", "show", "x")
    assert code == 2
    assert "no catalogue entry: no_such_module" in err


def test_conflicting_country(dist, suitectl):
    """R22 (acceptance test 3): two profiles with different countries exit 2."""
    for name, country in (("a", "DO"), ("b", "MX")):
        (dist / "profiles" / f"{name}.toml").write_text(
            f'name = "{name}"\ntitle = "{name}"\ndescription = "{name}."\n'
            f'country = "{country}"\nmodules = ["web"]\n'
        )
    code, out, err = suitectl("profiles", "show", "a", "b")
    assert code == 2
    assert "conflicting country: a=DO, b=MX" in err


def test_unknown_profile(dist, suitectl):
    """R22: an unknown profile name exits 2 and names it."""
    code, out, err = suitectl("profiles", "show", "nope")
    assert code == 2
    assert "unknown profile: nope" in err


def test_list_json(dist, suitectl):
    """R23 (acceptance test 4): `profiles list --json` prints the sorted names."""
    code, out, err = suitectl("profiles", "list", "--json")
    assert code == 0, err
    assert out.strip() == '["base","inventory","sales"]'
    assert json.loads(out) == ["base", "inventory", "sales"]


def test_list_text(dist, suitectl):
    """R23: `profiles list` prints `<name>\\t<title>` sorted by name."""
    code, out, err = suitectl("profiles", "list")
    assert code == 0, err
    assert out == "base\tBase\ninventory\tInventory\nsales\tSales\n"


def test_name_must_match_file(dist, suitectl):
    """R21: the `name` key must equal the file name."""
    path = dist / "profiles" / "inventory.toml"
    path.write_text(path.read_text().replace('name = "inventory"', 'name = "stock"'))
    code, out, err = suitectl("profiles", "show", "inventory")
    assert code == 2
    assert "inventory.toml" in err and "name" in err


def test_dependency_only_not_allowed_in_profile(dist, suitectl):
    """R21: a profile module must not be a `dependency_only` catalogue entry."""
    cat = dist / "modules.toml"
    cat.write_text(
        cat.read_text()
        + '\n[module.date_range]\nsource = "oca"\nrepo = "OCA/server-ux"\n'
        'licence = "LGPL-3"\ndependency_only = true\n'
    )
    path = dist / "profiles" / "inventory.toml"
    path.write_text(path.read_text().replace('["stock"]', '["stock", "date_range"]'))
    code, out, err = suitectl("profiles", "show", "inventory")
    assert code == 2
    assert "date_range" in err and "dependency_only" in err


def test_module_missing_from_image(dist, suitectl, tmp_path, monkeypatch):
    """R22, R33: in an image, a catalogue module that the image lacks exits 2."""
    addons = tmp_path / "addons"
    for name in ("base", "web", "stock"):
        (addons / name).mkdir(parents=True)
        (addons / name / "__manifest__.py").write_text("{'name': 'x'}\n")
    monkeypatch.setenv("SUITECTL_ADDONS_PATH", str(addons))
    code, out, err = suitectl("profiles", "show", "sales")
    assert code == 2
    assert "not in the image: sale_management" in err
