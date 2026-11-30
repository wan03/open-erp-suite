"""Checks of the installed addons of the profiles (specs/oca-replacements.md R12,
R13): licences of the dependency closure, and imports of Odoo's test framework
outside `tests/`."""

import argparse
import ast
from pathlib import Path

from suitectl import addons, catalogue, paths
from suitectl.console import out
from suitectl.errors import SuiteError

ALLOWED = ("AGPL-3", "LGPL-3")


def imports_test_framework(source):
    """True if Python `source` imports odoo.tests in any form."""
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            if any(
                a.name == "odoo.tests" or a.name.startswith("odoo.tests.")
                for a in node.names
            ):
                return True
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if node.module == "odoo.tests" or node.module.startswith("odoo.tests."):
                return True
            if node.module == "odoo" and any(a.name == "tests" for a in node.names):
                return True
    return False


def test_framework_imports(name, directory):
    """Files of addon `name` outside tests/ that import odoo.tests (R13)."""
    found = []
    for path in sorted(Path(directory).rglob("*.py")):
        relative = path.relative_to(directory)
        if "tests" in relative.parts[:-1]:
            continue
        if imports_test_framework(path.read_text(encoding="utf-8", errors="replace")):
            found.append(f"{name}/{relative.as_posix()}")
    return found


def run(dist_dir, addons_dirs, community_dirs, profiles=None, modules=()):
    dist = catalogue.load(dist_dir)
    dist.fail_on_problems()
    names = profiles or sorted(dist.profiles)
    roots = set(catalogue.resolve(dist, names).modules) | set(modules)
    found = addons.scan(addons_dirs)
    closure, missing = addons.closure(roots, found)
    failures = [f"R33: {name}: not found on the addons path" for name in missing]
    for name in closure:
        licence = addons.read_manifest(found[name]).get("license", "LGPL-3")
        community = addons.is_under(found[name], community_dirs)
        out(f"{name}\t{licence}\t{'community' if community else 'addon'}")
        if licence not in ALLOWED:
            failures.append(f"R12: {name} has licence {licence}")
        if not community:
            for path in test_framework_imports(name, found[name]):
                failures.append(f"R13: {path} imports odoo.tests outside tests/")
    out(f"{len(closure)} modules in the closure of {', '.join(names)}")
    for failure in failures:
        out(failure)
    return 1 if failures else 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="check-profiles",
        description="Licences and test-framework imports of the profiles' addons.",
    )
    parser.add_argument("--distribution", default=str(paths.distribution_dir()))
    parser.add_argument("--addons-path", help="comma-separated; default: the image's")
    parser.add_argument("--community-path", help="comma-separated Community dirs")
    parser.add_argument("--profile", action="append", dest="profiles")
    parser.add_argument(
        "--module",
        action="append",
        default=[],
        dest="modules",
        help="also check this addon and its dependencies",
    )
    args = parser.parse_args(argv)

    def split(value):
        return [Path(p) for p in value.split(",") if p] if value else None

    try:
        return run(
            Path(args.distribution),
            split(args.addons_path) or paths.addons_dirs(),
            split(args.community_path) or paths.community_dirs(),
            args.profiles,
            args.modules,
        )
    except SuiteError as exc:
        out(exc.message)
        return exc.code
