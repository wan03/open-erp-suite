"""Running Odoo and its tools, with every log line checked (specs/distribution.md
R73): a record at level ERROR or CRITICAL fails the command even when Odoo exits 0.
"""

import json
import re
import subprocess
import sys
from dataclasses import dataclass

from suitectl import paths
from suitectl.console import log
from suitectl.errors import ODOO_ERROR, SuiteError

LOG_RECORD = re.compile(
    r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3} \d+ "
    r"(?P<level>DEBUG|INFO|WARNING|ERROR|CRITICAL) "
)
PENDING = re.compile(r"Updating addons for their hash changed: (?P<names>\S+?)\.?\s*$")


@dataclass
class Run:
    what: str
    returncode: int
    errors: int
    warnings: int
    lines: list

    @property
    def ok(self):
        return self.returncode == 0 and self.errors == 0


def odoo_cmd(*args):
    return [sys.executable, str(paths.odoo_bin()), *args]


def run(what, argv, stdin=None, env=None, echo=True):
    """Run `argv`, copy its output to ours, and count log records by level."""
    log(f"{what}: {' '.join(_redact(argv))}")
    proc = subprocess.Popen(
        argv,
        stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        env=env,
        text=True,
        errors="replace",
    )
    if stdin is not None:
        proc.stdin.write(stdin)
        proc.stdin.close()
    errors = warnings = 0
    lines = []
    for line in proc.stdout:
        if echo:
            sys.stdout.write(line)
            sys.stdout.flush()
        lines.append(line.rstrip("\n"))
        match = LOG_RECORD.match(line)
        if match:
            level = match.group("level")
            if level in ("ERROR", "CRITICAL"):
                errors += 1
            elif level == "WARNING":
                warnings += 1
    returncode = proc.wait()
    result = Run(what, returncode, errors, warnings, lines)
    if warnings:
        log(f"{what}: {warnings} WARNING record(s)")
    return result


def check(result):
    """R73: exit 1 if Odoo failed or logged ERROR/CRITICAL."""
    if not result.ok:
        raise SuiteError(
            ODOO_ERROR,
            f"{result.what} failed: exit code {result.returncode}, "
            f"{result.errors} ERROR/CRITICAL record(s)",
        )
    return result


def _redact(argv):
    hidden = False
    for arg in argv:
        if hidden:
            yield "***"
            hidden = False
            continue
        if arg in ("--password", "-w", "--db_password"):
            hidden = True
        yield arg


def shell(cfg_path, db_name, script, what, env=None):
    """Run a Python snippet in `odoo shell` (no HTTP server) and check it."""
    return check(
        run(
            what,
            odoo_cmd("shell", "-c", str(cfg_path), "-d", db_name, "--no-http"),
            stdin=script,
            env=env,
        )
    )


SET_PARAMS = """
import json, os
params = json.loads(os.environ["SUITECTL_PARAMS"])
for key, value in sorted(params.items()):
    env["ir.config_parameter"].sudo().set_param(key, value)
env.cr.commit()
"""


def set_params(cfg_path, db_name, params):
    """Set system parameters through the ORM, so caches are invalidated."""
    import os

    env = dict(os.environ, SUITECTL_PARAMS=json.dumps(params))
    shell(cfg_path, db_name, SET_PARAMS, "set system parameters", env=env)


def update_cmd(cfg_path, db_name, *args):
    return [
        paths.venv_bin("click-odoo-update"),
        "-c",
        str(cfg_path),
        "-d",
        db_name,
        *args,
    ]


def pending_updates(cfg_path, db_name):
    """R81, R96: modules whose files changed since their hashes were stored."""
    result = check(
        run(
            "list pending updates",
            update_cmd(cfg_path, db_name, "--list-only"),
            echo=False,
        )
    )
    for line in result.lines:
        match = PENDING.search(line)
        if match:
            return sorted(n for n in match.group("names").split(",") if n)
    return []


def compute_hashes(cfg_path, db_name):
    """R75: store the hash of every installed addon."""
    check(
        run(
            "store module hashes",
            update_cmd(cfg_path, db_name, "--only-compute-hashes"),
        )
    )


def install_modules(cfg_path, db_name, modules):
    """R72: one `module install` run for every missing module."""
    check(
        run(
            "install modules",
            odoo_cmd("module", "install", "-c", str(cfg_path), "-d", db_name, *modules),
        )
    )
