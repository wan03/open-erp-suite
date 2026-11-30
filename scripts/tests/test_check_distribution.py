"""Static checks of scripts/check-distribution (specs/distribution.md R100).

Also the profile check R9 of specs/oca-replacements.md (mutually exclusive groups).
"""

import subprocess
import sys

import pytest
from conftest import SCRIPTS

SUITE_PROBE_MANIFEST = """{
    "name": "Suite probe (test fixture)",
    "version": "19.0.1.0.0",
    "license": "LGPL-3",
    "depends": ["base"],
    "installable": True,
}
"""

COMMIT = "050bdd1dbf24dd07ba8b0382182dd88e3ad8e210"
PIN = (
    "odoo-addon-automation_oca @ git+https://github.com/OCA/automation@"
    f"{COMMIT}#subdirectory=automation_oca"
)
HASH = "f" * 64


@pytest.fixture
def repo(fixture_copy):
    path = fixture_copy("repo")
    (path / "suite_probe").mkdir()
    (path / "suite_probe" / "__manifest__.py").write_text(SUITE_PROBE_MANIFEST)
    return path


def check(root):
    """Run the script as CI and pre-commit do. Returns (exit code, output)."""
    proc = subprocess.run(
        [sys.executable, str(SCRIPTS / "check-distribution"), "--root", str(root)],
        capture_output=True,
        text=True,
        check=False,
    )
    return proc.returncode, proc.stdout + proc.stderr


def edit(path, old, new):
    text = path.read_text()
    assert old in text, f"{old!r} not in {path}"
    path.write_text(text.replace(old, new))


def test_fixture_passes(repo):
    """R100: a consistent repository passes every check."""
    code, out = check(repo)
    assert code == 0, out


def test_missing_hash(repo):
    """R5 (acceptance test 9): a lock line without a hash fails, with its line."""
    lock = repo / "distribution" / "requirements.txt"
    lines = lock.read_text().splitlines(keepends=True)
    index = next(
        i for i, line in enumerate(lines) if line.startswith("odoo-addon-mis-builder")
    )
    lines[index] = "odoo-addon-mis-builder==19.0.1.2.2.3\n"
    del lines[index + 1]  # its --hash line
    lock.write_text("".join(lines))
    code, out = check(repo)
    assert code == 1
    assert (
        f"distribution/requirements.txt:{index + 1}: "
        "R5: odoo-addon-mis-builder has no sha256 hash"
    ) in out


def test_wrong_series(repo):
    """R6 (acceptance test 10): a 20.0 addon version fails."""
    lock = repo / "distribution" / "requirements.txt"
    edit(
        lock,
        "odoo-addon-mis-builder==19.0.1.2.2.3",
        "odoo-addon-queue-job==20.0.1.0.0.5",
    )
    code, out = check(repo)
    assert code == 1
    assert "R6: odoo-addon-queue-job==20.0.1.0.0.5 is not a 19.0 version" in out


def test_odoo_pin_differs(repo):
    """R6 (acceptance test 10): a package Odoo pins must keep Odoo's version."""
    edit(repo / "distribution" / "requirements.txt", "lxml==5.2.1", "lxml==6.1.3")
    code, out = check(repo)
    assert code == 1
    assert "R6: lxml==6.1.3 differs from Odoo's pin 5.2.1" in out


def test_forbidden_packages_in_lock(repo):
    """R5: odoo, suite modules and unreleased packages must not be in the lock."""
    lock = repo / "distribution" / "requirements.txt"
    lock.write_text(
        lock.read_text()
        + f"odoo-addon-suite-probe==19.0.1.0.0 \\\n    --hash=sha256:{HASH}\n"
    )
    code, out = check(repo)
    assert code == 1
    assert "R5: odoo-addon-suite-probe must not be in the lock" in out


def test_duplicate_in_lock(repo):
    """R5: no name appears twice."""
    lock = repo / "distribution" / "requirements.txt"
    lock.write_text(lock.read_text() + f"LXML==5.2.1 \\\n    --hash=sha256:{HASH}\n")
    code, out = check(repo)
    assert code == 1
    assert "R5: lxml appears twice" in out


def test_lock_header(repo):
    """R5: the lock keeps the tool's header naming the command."""
    lock = repo / "distribution" / "requirements.txt"
    lock.write_text("\n".join(lock.read_text().splitlines()[2:]) + "\n")
    code, out = check(repo)
    assert code == 1
    assert "R5:" in out and "header" in out


def test_unreleased_branch(repo):
    """R8 (acceptance test 11): a branch name instead of a full commit fails."""
    edit(
        repo / "distribution" / "requirements-unreleased.txt",
        f"automation@{COMMIT}#",
        "automation@19.0#",
    )
    code, out = check(repo)
    assert code == 1
    assert "R8: not a full commit" in out


@pytest.mark.parametrize("ref", ["050bdd1", "v19.0.1.0.0"])
def test_unreleased_short_sha_or_tag(repo, ref):
    """R8: short SHAs and tags are rejected too."""
    edit(
        repo / "distribution" / "requirements-unreleased.txt",
        f"automation@{COMMIT}#",
        f"automation@{ref}#",
    )
    code, out = check(repo)
    assert code == 1
    assert "R8: not a full commit" in out


def test_unreleased_without_comment(repo):
    """R8 (acceptance test 11): the line needs a comment naming the upstream PR."""
    path = repo / "distribution" / "requirements-unreleased.txt"
    path.write_text(PIN + "\n")
    code, out = check(repo)
    assert code == 1
    assert "R8: no upstream pull request named" in out


def test_unreleased_without_removal_note(repo):
    """R8: the comment must also say "remove when released"."""
    edit(
        repo / "distribution" / "requirements-unreleased.txt",
        "# remove when released\n",
        "",
    )
    code, out = check(repo)
    assert code == 1
    assert 'R8: no "remove when released" note' in out


def test_unreleased_differs_from_tests(repo):
    """R9 (acceptance test 12): tests and distribution pin the same commit."""
    edit(repo / "test-requirements-unreleased.txt", COMMIT, "0" * 39 + "1")
    code, out = check(repo)
    assert code == 1
    assert (
        "R9: odoo-addon-automation_oca pinned differently for tests and distribution"
    ) in out


def test_requirements_in_stale(repo):
    """R4: requirements.in must equal what scripts/lock --dry-run writes."""
    edit(
        repo / "distribution" / "requirements.in",
        "odoo-addon-date_range==19.0.*\n",
        "",
    )
    code, out = check(repo)
    assert code == 1
    assert "R4:" in out


def test_requirements_in_order(repo):
    """R4: the generated input follows the order of R4."""
    from suitectl import catalogue, lockinput

    cat = catalogue.load_catalogue(repo / "distribution")
    text = lockinput.render_requirements_in(cat)
    lines = [line for line in text.splitlines() if not line.startswith("#")]
    assert lines == [
        "-c odoo-requirements.txt",
        "odoo-addon-date_range==19.0.*",
        "odoo-addon-mis_builder==19.0.*",
        "./suite_probe",
        "-r requirements-unreleased.txt",
        f"click-odoo-contrib=={lockinput.CLICK_ODOO_CONTRIB}",
    ]


def test_base_image_without_digest(repo):
    """R13: FROM lines need a digest."""
    path = repo / "distribution" / "Dockerfile"
    text = path.read_text()
    path.write_text(text.replace("ubuntu:24.04@sha256:" + "e" * 64, "ubuntu:24.04", 1))
    code, out = check(repo)
    assert code == 1
    assert "distribution/Dockerfile:2: R13:" in out


def test_compose_image_without_digest(repo):
    """R13: compose images other than the suite image need a digest."""
    edit(
        repo / "distribution" / "compose.yaml",
        "caddy:2.10@sha256:" + "e" * 64,
        "caddy:2.10",
    )
    code, out = check(repo)
    assert code == 1
    assert "distribution/compose.yaml" in out and "R13:" in out


def test_odoo_commit_not_full(repo):
    """R1: ODOO_COMMIT must be one full 40-hex commit."""
    edit(repo / "distribution" / "Dockerfile", "1" * 40, "19.0")
    code, out = check(repo)
    assert code == 1
    assert "R1:" in out


def test_odoo_requirements_other_commit(repo):
    """R1, R6: the copy of Odoo's requirements must be from ODOO_COMMIT."""
    edit(repo / "distribution" / "odoo-requirements.txt", "1" * 40, "2" * 40)
    code, out = check(repo)
    assert code == 1
    assert "R6:" in out and "ODOO_COMMIT" in out


def test_enterprise_url(repo):
    """R2: no file of distribution/ may name odoo/enterprise."""
    path = repo / "distribution" / "notes.md"
    path.write_text("See https://github.com/odoo/enterprise for nothing.\n")
    code, out = check(repo)
    assert code == 1
    assert "distribution/notes.md:1: R2:" in out


def test_url_outside_allow_list(repo):
    """R2: URLs must stay within the allow-list."""
    path = repo / "distribution" / "notes.md"
    path.write_text(
        "ok: https://pypi.org/project/x and https://github.com/OCA/web\n"
        "ok: https://erp.example.com and http://127.0.0.1:8069\n"
        "bad: https://downloads.example.org.evil.net/x\n"
    )
    code, out = check(repo)
    assert code == 1
    assert "distribution/notes.md:3: R2:" in out
    assert "notes.md:1:" not in out and "notes.md:2:" not in out


def test_catalogue_bad_licence(repo):
    """R20: a licence outside the list is an error."""
    edit(
        repo / "distribution" / "modules.toml",
        'licence = "AGPL-3"',
        'licence = "GPL-2"',
    )
    code, out = check(repo)
    assert code == 1
    assert "R20:" in out and "GPL-2" in out


def test_catalogue_missing_entry_for_lock_addon(repo):
    """R20: every OCA addon of the lock needs a catalogue entry."""
    edit(
        repo / "distribution" / "modules.toml",
        '[module.date_range]\nsource = "oca"\nrepo = "OCA/server-ux"\n'
        'licence = "LGPL-3"\ndependency_only = true\n',
        "",
    )
    edit(
        repo / "distribution" / "requirements.in",
        "odoo-addon-date_range==19.0.*\n",
        "",
    )
    code, out = check(repo)
    assert code == 1
    assert "R20: odoo-addon-date-range has no catalogue entry" in out


def test_profile_module_missing_from_lock(repo):
    """R100, oca-replacements R3: a profile's OCA module must be in the lock."""
    cat = repo / "distribution" / "modules.toml"
    cat.write_text(
        cat.read_text()
        + '\n[module.sale_rental]\nsource = "oca"\nrepo = "OCA/vertical-rental"\n'
        'licence = "AGPL-3"\n'
    )
    edit(
        repo / "distribution" / "requirements.in",
        "odoo-addon-mis_builder==19.0.*\n",
        "odoo-addon-mis_builder==19.0.*\nodoo-addon-sale_rental==19.0.*\n",
    )
    edit(
        repo / "distribution" / "profiles" / "accounting.toml",
        '"suite_probe"]',
        '"suite_probe", "sale_rental"]',
    )
    code, out = check(repo)
    assert code == 1
    assert "sale_rental: not released for 19.0 (not in the lock)" in out


def test_suite_licence_matches_manifest(repo):
    """R20: a suite module's catalogue licence equals its manifest's."""
    edit(
        repo / "distribution" / "modules.toml",
        '[module.suite_probe]\nsource = "suite"\nlicence = "LGPL-3"',
        '[module.suite_probe]\nsource = "suite"\nlicence = "AGPL-3"',
    )
    code, out = check(repo)
    assert code == 1
    assert "R20:" in out and "suite_probe" in out


def test_profile_cycle_fails(repo):
    """R100, R22: every profile must resolve."""
    edit(
        repo / "distribution" / "profiles" / "accounting.toml",
        'country = "DO"',
        'country = "DO"\nrequires = ["accounting"]',
    )
    code, out = check(repo)
    assert code == 1
    assert "cycle: accounting -> accounting" in out


def _add_oca(repo, name, version, profile="accounting"):
    cat = repo / "distribution" / "modules.toml"
    cat.write_text(
        cat.read_text()
        + f'\n[module.{name}]\nsource = "oca"\nrepo = "OCA/x"\nlicence = "AGPL-3"\n'
    )
    req_in = repo / "distribution" / "requirements.in"
    lines = req_in.read_text().splitlines()
    oca = sorted(
        [line for line in lines if line.startswith("odoo-addon-")]
        + [f"odoo-addon-{name}==19.0.*"]
    )
    rest = [line for line in lines if not line.startswith("odoo-addon-")]
    index = rest.index("-c odoo-requirements.txt") + 1
    req_in.write_text("\n".join(rest[:index] + oca + rest[index:]) + "\n")
    lock = repo / "distribution" / "requirements.txt"
    dist = "odoo-addon-" + name.replace("_", "-")
    lock.write_text(
        lock.read_text() + f"{dist}=={version} \\\n    --hash=sha256:{HASH}\n"
    )
    path = repo / "distribution" / "profiles" / f"{profile}.toml"
    edit(path, '"suite_probe"]', f'"suite_probe", "{name}"]')


def test_exclusive_groups(repo):
    """oca-replacements R9 (its acceptance test 3): no combination of profiles
    holds both modules of a mutually exclusive pair."""
    _add_oca(repo, "account_payment_batch_oca", "19.0.2.2.0.3")
    assert check(repo)[0] == 0
    (repo / "distribution" / "profiles" / "payments.toml").write_text(
        'name = "payments"\ntitle = "Payments"\ndescription = "x"\n'
        'modules = ["suite_probe"]\n'
    )
    _add_oca(repo, "account_payment_order", "19.0.1.0.8", profile="payments")
    code, out = check(repo)
    assert code == 1
    assert "account_payment_batch_oca" in out and "account_payment_order" in out
    assert "mutually exclusive" in out


def test_empty_modules_only_for_base(repo):
    """R21: an empty module list is allowed only for base."""
    (repo / "distribution" / "profiles" / "empty.toml").write_text(
        'name = "empty"\ntitle = "Empty"\ndescription = "x"\nmodules = []\n'
    )
    code, out = check(repo)
    assert code == 1
    assert "empty.toml" in out and "R21:" in out


README = """# Guide

<!-- profiles:start (generated from distribution/profiles; R120) -->

- **`base`** (Base): old text.

<!-- profiles:end -->

## Requirements
"""


def test_readme_profile_list(repo):
    """R120 item 1: the README's profile list is generated from the profile files;
    a stale list fails, and --write-readme rewrites it."""
    readme = repo / "distribution" / "README.md"
    readme.write_text(README)
    code, out = check(repo)
    assert code == 1
    assert "R120: the profile list is out of date" in out
    subprocess.run(
        [
            sys.executable,
            str(SCRIPTS / "check-distribution"),
            "--root",
            str(repo),
            "--write-readme",
        ],
        check=True,
    )
    text = readme.read_text()
    assert "- **`accounting`** (Accounting): Fixture accounting profile." in text
    assert "- **`base`** (Base): Fixture base profile." in text
    assert text.endswith("<!-- profiles:end -->\n\n## Requirements\n")
    assert check(repo)[0] == 0


def test_uninstallable_vendored_addon_needs_no_entry(repo):
    """R20: code vendored for porting ("installable": False) needs no catalogue
    entry; the same addon once installable does."""
    vendored = repo / "vendored_probe"
    vendored.mkdir()
    (vendored / "__manifest__.py").write_text(
        '{"name": "Vendored probe", "license": "AGPL-3", "installable": False}\n'
    )
    code, out = check(repo)
    assert code == 0, out
    (vendored / "__manifest__.py").write_text(
        '{"name": "Vendored probe", "license": "AGPL-3"}\n'
    )
    code, out = check(repo)
    assert code == 1
    assert "vendored_probe: suite module without a catalogue entry" in out
