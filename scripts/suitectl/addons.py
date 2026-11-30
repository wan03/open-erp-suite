"""Addons on disk: lookup, manifests and dependency closures (R33, R35)."""

import ast
from pathlib import Path

from suitectl import paths


def scan(dirs=None):
    """Map each addon name to its directory, the first directory winning, as in
    Odoo's own lookup over the addons path."""
    found = {}
    for directory in dirs if dirs is not None else paths.addons_dirs():
        directory = Path(directory)
        if not directory.is_dir():
            continue
        for child in sorted(directory.iterdir()):
            if child.name not in found and (child / "__manifest__.py").is_file():
                found[child.name] = child
    return found


def image_modules():
    """The set of addon names in the image, or None outside an image (R22)."""
    if not paths.in_image():
        return None
    return set(scan())


def read_manifest(addon_dir):
    """The manifest of an addon as a dict (never executed, only parsed)."""
    text = (Path(addon_dir) / "__manifest__.py").read_text(encoding="utf-8")
    manifest = ast.literal_eval(text)
    if not isinstance(manifest, dict):
        raise ValueError(f"{addon_dir}/__manifest__.py is not a dict")
    return manifest


def closure(roots, found):
    """Every addon `roots` need through `depends`, including the roots.

    Returns (names in sorted order, missing names). `found` maps names to dirs.
    """
    seen = set()
    missing = set()
    todo = list(roots)
    while todo:
        name = todo.pop()
        if name in seen or name in missing:
            continue
        if name not in found:
            missing.add(name)
            continue
        seen.add(name)
        todo.extend(read_manifest(found[name]).get("depends", []))
    return sorted(seen), sorted(missing)


def is_under(path, directories):
    path = Path(path).resolve()
    for directory in directories:
        try:
            path.relative_to(Path(directory).resolve())
            return True
        except ValueError:
            continue
    return False
