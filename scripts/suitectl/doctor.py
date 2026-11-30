"""`suitectl doctor`: the image's self-check (specs/distribution.md R34)."""

import json
import re
import subprocess
import sys

from suitectl import catalogue, image, odoo, paths
from suitectl.console import out


def _output(argv):
    proc = subprocess.run(argv, capture_output=True, text=True, check=False)
    return proc.returncode, (proc.stdout + proc.stderr).strip()


def _odoo_version():
    code, text = _output(odoo.odoo_cmd("--version"))
    if code != 0 or "Odoo Server 19.0" not in text:
        return f"odoo --version printed {text!r}"


def _wkhtmltopdf():
    code, text = _output(["wkhtmltopdf", "--version"])
    if code != 0 or "0.12.6.1 (with patched qt)" not in text:
        return f"wkhtmltopdf --version printed {text!r}"


def _pg_dump():
    code, text = _output(["pg_dump", "--version"])
    match = re.search(r"\(PostgreSQL\)\s+(\d+)", text)
    if code != 0 or not match or match.group(1) != "17":
        return f"pg_dump --version printed {text!r}"


def _rtlcss():
    code, text = _output(["rtlcss", "--version"])
    if code != 0:
        return f"rtlcss --version failed: {text!r}"


def _pip_check():
    code, text = _output([sys.executable, "-m", "pip", "check"])
    if code != 0:
        return text


def _pins():
    try:
        pins = json.loads(paths.pins_path().read_text())
    except (OSError, ValueError) as exc:
        return f"{paths.pins_path()}: {exc}"
    code, head = _output(["git", "-C", str(paths.odoo_dir()), "rev-parse", "HEAD"])
    if code != 0 or pins.get("odoo_commit") != head:
        return f"odoo_commit {pins.get('odoo_commit')} but /opt/odoo is at {head}"


def _catalogue():
    dist = catalogue.load(paths.distribution_dir())
    problems = [str(f) for f in dist.findings] + image.check_catalogue(dist)
    if problems:
        return "; ".join(problems)


CHECKS = (
    ("odoo_version", _odoo_version),
    ("wkhtmltopdf", _wkhtmltopdf),
    ("pg_dump", _pg_dump),
    ("rtlcss", _rtlcss),
    ("pip_check", _pip_check),
    ("pins", _pins),
    ("catalogue", _catalogue),
)


def doctor():
    failed = False
    for name, function in CHECKS:
        try:
            problem = function()
        except Exception as exc:  # a broken check is a failed check
            problem = f"{exc.__class__.__name__}: {exc}"
        if problem:
            failed = True
            out(f"FAIL {name}: {problem}")
        else:
            out(f"ok {name}")
    return 1 if failed else 0
