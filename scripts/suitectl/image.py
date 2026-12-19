"""Build-time records and checks of the suite image (specs/distribution.md R14,
R20, R33, R35). Run by the Dockerfile through `suitectl build-metadata` and by
`suitectl doctor`."""

import hashlib
import importlib.metadata
import json
import platform
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from suitectl import addons, catalogue, paths

LOOKUP = """
import json, sys
from odoo.tools import config
config.parse_config(["--addons-path", sys.argv[1]], setup_logging=False)
from odoo.modules.module import get_module_path, initialize_sys_path
initialize_sys_path()
names = json.loads(sys.argv[2])
print(json.dumps({n: get_module_path(n, display_warning=False) for n in names}))
"""
ALLOWED_ADDON_LICENCES = set(catalogue.LICENCES)


def odoo_lookup(names):
    """Resolve addon names with Odoo's own lookup over the image's addons path."""
    proc = subprocess.run(
        [sys.executable, "-c", LOOKUP, paths.ADDONS_PATH, json.dumps(sorted(names))],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(proc.stdout.strip().splitlines()[-1])


def non_community_addons():
    """Addons in the image that are not Community's own: name -> directory."""
    community = paths.community_dirs()
    return {
        name: path
        for name, path in addons.scan().items()
        if not addons.is_under(path, community)
    }


def check_catalogue(dist, lookup=odoo_lookup):
    """R33 and the manifest half of R20. Returns a list of problems."""
    problems = []
    located = lookup(dist.modules)
    for name in sorted(dist.modules):
        if not located.get(name):
            problems.append(f"R33: {name}: in the catalogue but not in the image")
    extra = non_community_addons()
    for name in sorted(extra):
        entry = dist.modules.get(name)
        if entry is None:
            problems.append(f"R33: {name}: in the image but not in the catalogue")
            continue
        licence = addons.read_manifest(extra[name]).get("license", "LGPL-3")
        if licence != entry.licence:
            problems.append(
                f"R20: {name}: manifest licence {licence} differs from the "
                f"catalogue's {entry.licence}"
            )
        if entry.source == "community":
            problems.append(
                f"R20: {name}: catalogue says community, found {extra[name]}"
            )
    for name, entry in sorted(dist.modules.items()):
        if entry.source != "community" and located.get(name):
            if addons.is_under(located[name], paths.community_dirs()):
                problems.append(
                    f"R20: {name}: catalogue says {entry.source}, but it is "
                    "a Community addon"
                )
    return problems


def _sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _addon_version(name, path):
    try:
        return importlib.metadata.version(f"odoo-addon-{name}")
    except importlib.metadata.PackageNotFoundError:
        return addons.read_manifest(path).get("version")


def write_pins(odoo_commit, suite_commit, target=None):
    """R14: /opt/suite/pins.json."""
    dist_dir = paths.distribution_dir()
    pins = {
        "odoo_commit": odoo_commit,
        "suite_commit": suite_commit,
        "lock_sha256": _sha256(dist_dir / "requirements.txt"),
        "unreleased_sha256": _sha256(dist_dir / "requirements-unreleased.txt"),
        "addons": {
            name: _addon_version(name, path)
            for name, path in sorted(non_community_addons().items())
        },
        "python": platform.python_version(),
        "built_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    target = Path(target or paths.PINS_PATH)
    target.write_text(json.dumps(pins, indent=2, sort_keys=True) + "\n")
    return pins


def _source_url(entry, version, suite_commit):
    if entry.source == "oca":
        return f"https://pypi.org/project/odoo-addon-{entry.name}/{version}/"
    if entry.source == "oca-unreleased":
        return f"https://github.com/{entry.repo}"
    return f"https://github.com/wan03/open-erp-suite/tree/{suite_commit}/{entry.name}"


def _python_licence(meta):
    for key in ("License-Expression", "License"):
        value = meta.get(key)
        if value and value.strip() and value.strip().upper() != "UNKNOWN":
            return value.strip().splitlines()[0]
    classifiers = [
        c.split(" :: ")[-1]
        for c in meta.get_all("Classifier") or []
        if c.startswith("License ::")
    ]
    return "; ".join(classifiers) or None


def write_licences(dist, suite_commit, target=None):
    """R35: /opt/suite/LICENSES.json. Returns the problems that fail the build."""
    problems = []
    records = []
    for name, path in sorted(non_community_addons().items()):
        licence = addons.read_manifest(path).get("license", "LGPL-3")
        if licence not in ALLOWED_ADDON_LICENCES:
            problems.append(f"R35: {name}: licence {licence} is not allowed")
        entry = dist.modules.get(name)
        version = _addon_version(name, path)
        records.append(
            {
                "name": name,
                "version": version,
                "licence": licence,
                "source": _source_url(entry, version, suite_commit) if entry else None,
            }
        )
    python = []
    for distribution in importlib.metadata.distributions():
        meta = distribution.metadata
        python.append(
            {
                "name": meta["Name"],
                "version": distribution.version,
                "licence": _python_licence(meta),
            }
        )
    python.sort(key=lambda item: (item["name"] or "").lower())
    target = Path(target or paths.LICENSES_PATH)
    target.write_text(
        json.dumps({"addons": records, "python": python}, indent=2) + "\n"
    )
    return problems
