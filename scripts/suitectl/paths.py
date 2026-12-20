"""Fixed paths of the suite image (specs/distribution.md R11, R32, R41, R42).

The SUITECTL_* variables exist only so that the unit tests and a development checkout
can point suitectl at other directories. They are not settings for operators (those
are in settings.py, R44).
"""

import os
import sys
from pathlib import Path

ODOO_DIR = "/opt/odoo"
SUITE_ADDONS = "/opt/suite/addons"
ADDONS_PATH = f"{SUITE_ADDONS},{ODOO_DIR}/addons"
DATA_DIR = "/var/lib/odoo"
CONFIG_PATH = "/etc/suite/odoo.conf"
PINS_PATH = "/opt/suite/pins.json"
LICENSES_PATH = "/opt/suite/LICENSES.json"
ODOO_MAJOR = "19.0"

# scripts/suitectl/paths.py -> scripts/ -> repository root (or /opt/suite in the image)
_ROOT = Path(__file__).resolve().parents[2]


def env_path(name, default):
    return Path(os.environ.get(name) or default)


def distribution_dir():
    """The catalogue and profiles: /opt/suite/distribution in the image."""
    return env_path("SUITECTL_DISTRIBUTION_DIR", _ROOT / "distribution")


def config_path():
    return env_path("SUITECTL_CONFIG_PATH", CONFIG_PATH)


def pins_path():
    return env_path("SUITECTL_PINS_PATH", PINS_PATH)


def data_dir():
    return env_path("SUITECTL_DATA_DIR", DATA_DIR)


def odoo_dir():
    return env_path("SUITECTL_ODOO_DIR", ODOO_DIR)


def odoo_bin():
    return odoo_dir() / "odoo-bin"


def venv_bin(name):
    """An executable of the virtualenv suitectl runs in (/opt/venv/bin)."""
    return str(Path(sys.executable).parent / name)


def in_image():
    """True inside the suite image, or when a test names the image's addons."""
    return bool(os.environ.get("SUITECTL_ADDONS_PATH")) or Path(PINS_PATH).exists()


def addons_dirs():
    """Directories where the image's addons live, in Odoo's lookup order: the
    addons path, Odoo's base addons, then the `odoo.addons` namespace of the
    virtualenv, where OCA wheels install (R33)."""
    override = os.environ.get("SUITECTL_ADDONS_PATH")
    if override:
        return [Path(p) for p in override.split(",") if p]
    dirs = [Path(p) for p in ADDONS_PATH.split(",")]
    dirs.append(odoo_dir() / "odoo" / "addons")
    for entry in sys.path:
        candidate = Path(entry) / "odoo" / "addons"
        if entry and candidate.is_dir() and candidate not in dirs:
            dirs.append(candidate)
    return dirs


def community_dirs():
    """Directories of Community's own addons."""
    override = os.environ.get("SUITECTL_COMMUNITY_PATH")
    if override:
        return [Path(p) for p in override.split(",") if p]
    return [odoo_dir() / "addons", odoo_dir() / "odoo" / "addons"]
