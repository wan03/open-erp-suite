"""Settings from environment variables, and the Odoo configuration file they render
to (specs/distribution.md R41, R42, R44)."""

import configparser
import contextlib
import math
import os
import re
import tempfile
from dataclasses import dataclass
from pathlib import Path

from suitectl import paths
from suitectl.errors import USAGE, SuiteError

ALL_VARIABLES = (
    "PGHOST",
    "PGPORT",
    "PGUSER",
    "PGPASSWORD",
    "PGSSLMODE",
    "SUITE_DB_NAME",
    "SUITE_ADMIN_PASSWD",
    "SUITE_DOMAIN",
    "SUITE_WORKERS",
    "SUITE_MAX_CRON_THREADS",
    "SUITE_LIMIT_MEMORY_SOFT",
    "SUITE_LIMIT_MEMORY_HARD",
    "SUITE_LIMIT_TIME_CPU",
    "SUITE_LIMIT_TIME_REAL",
    "SUITE_LIMIT_REQUEST",
    "SUITE_DB_MAXCONN",
    "SUITE_LOG_LEVEL",
    "SMTP_HOST",
    "SMTP_PORT",
    "SMTP_SSL",
    "SMTP_USER",
    "SMTP_PASSWORD",
    "SUITE_EMAIL_FROM",
    "SUITE_EXTRA_OPTIONS_FILE",
    "SUITE_AUTO_UPGRADE",
    "SUITE_BACKUP_BEFORE_UPGRADE",
    "SUITE_BACKUP_DIR",
    "SUITE_BACKUP_TIME",
    "SUITE_BACKUP_KEEP",
    "SUITE_DB_WAIT",
    "SUITE_ADMIN_LOGIN",
    "SUITE_ADMIN_PASSWORD",
)
# Settings that may also be given as <NAME>_FILE (R44).
SECRETS = ("PGPASSWORD", "SUITE_ADMIN_PASSWD", "SMTP_PASSWORD", "SUITE_ADMIN_PASSWORD")
# R42: keys that SUITE_EXTRA_OPTIONS_FILE may not override.
FIXED_KEYS = (
    "proxy_mode",
    "list_db",
    "data_dir",
    "addons_path",
    "http_interface",
    "http_port",
    "gevent_port",
    "db_name",
    "dbfilter",
    "with_demo",
    "without_demo",
)
DB_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$")
HOST_NAME = re.compile(
    r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?"
    r"(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?)*$"
)
HHMM = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
LOG_LEVELS = ("debug", "info", "warn", "error", "critical")
SSL_MODES = ("disable", "allow", "prefer", "require", "verify-ca", "verify-full")


@dataclass(frozen=True)
class Settings:
    pghost: str
    pgport: int
    pguser: str
    pgpassword: str
    pgsslmode: str
    db_name: str
    admin_passwd: str
    domain: str
    workers: int
    max_cron_threads: int
    limit_memory_soft: int
    limit_memory_hard: int
    limit_time_cpu: int
    limit_time_real: int
    limit_request: int
    db_maxconn: int
    log_level: str
    smtp_host: str | None
    smtp_port: int
    smtp_ssl: bool
    smtp_user: str | None
    smtp_password: str | None
    email_from: str | None
    extra_options: tuple
    auto_upgrade: bool
    backup_before_upgrade: bool
    backup_dir: Path
    backup_time: str
    backup_keep: int
    db_wait: int
    admin_login: str | None
    admin_password: str | None

    def pg_environ(self):
        """Environment for libpq tools (pg_dump, pg_restore, psql)."""
        env = dict(os.environ)
        env.update(
            PGHOST=self.pghost,
            PGPORT=str(self.pgport),
            PGUSER=self.pguser,
            PGPASSWORD=self.pgpassword,
            PGSSLMODE=self.pgsslmode,
        )
        return env


def available_cpus():
    """CPUs this process may use: its affinity, capped by a cgroup v2 quota."""
    try:
        count = len(os.sched_getaffinity(0))
    except AttributeError:  # not Linux
        count = os.cpu_count() or 1
    try:
        quota, period = Path("/sys/fs/cgroup/cpu.max").read_text().split()
    except (OSError, ValueError):
        quota = period = None  # no cgroup v2 limit visible
    if quota and quota != "max":
        count = min(count, max(1, math.ceil(int(quota) / int(period))))
    return max(1, count)


class _Reader:
    """Reads variables and collects every problem before failing once."""

    def __init__(self, environ):
        self.environ = environ
        self.errors = []

    def raw(self, name, default=None, required=False):
        value = self.environ.get(name)
        file_name = self.environ.get(name + "_FILE") if name in SECRETS else None
        if value and file_name:
            self.errors.append(f"set only one of {name} and {name}_FILE")
            return None
        if file_name:
            try:
                value = Path(file_name).read_text(encoding="utf-8").rstrip("\r\n")
            except OSError as exc:
                self.errors.append(f"{name}_FILE: cannot read {file_name}: {exc}")
                return None
        if not value:
            if required:
                self.errors.append(f"missing required setting {name}")
            return default
        if "\n" in value or "\r" in value:
            self.errors.append(f"{name} may not contain a line break")
            return None
        return value

    def integer(self, name, default, minimum=0, maximum=None):
        value = self.raw(name, str(default))
        try:
            number = int(value)
        except (TypeError, ValueError):
            self.errors.append(f"{name} must be an integer, not {value!r}")
            return default
        if number < minimum or (maximum is not None and number > maximum):
            limit = f"from {minimum} to {maximum}" if maximum else f"at least {minimum}"
            self.errors.append(f"{name} must be {limit}")
            return default
        return number

    def boolean(self, name, default):
        value = self.raw(name)
        if value is None:
            return default
        lowered = value.lower()
        if lowered in ("true", "1"):
            return True
        if lowered in ("false", "0"):
            return False
        self.errors.append(f"{name} must be true, false, 1 or 0, not {value!r}")
        return default


def _workers(reader):
    value = reader.raw("SUITE_WORKERS", "auto")
    if value == "auto":
        return min(2 * available_cpus() + 1, 16)
    try:
        workers = int(value)
    except ValueError:
        reader.errors.append(f"SUITE_WORKERS must be auto or an integer, not {value!r}")
        return 2
    if workers < 2:
        # R56: /websocket needs the gevent worker of multi-process mode.
        reader.errors.append("SUITE_WORKERS must be at least 2")
    elif workers > 64:
        reader.errors.append("SUITE_WORKERS must be at most 64")
    return workers


def _extra_options(reader):
    name = reader.raw("SUITE_EXTRA_OPTIONS_FILE")
    if not name:
        return ()
    parser = configparser.RawConfigParser()
    try:
        with open(name, encoding="utf-8") as handle:
            parser.read_file(handle)
    except (OSError, configparser.Error) as exc:
        reader.errors.append(f"SUITE_EXTRA_OPTIONS_FILE: cannot read {name}: {exc}")
        return ()
    if not parser.has_section("options"):
        return ()
    items = []
    for key, value in parser.items("options"):
        if key in FIXED_KEYS:
            reader.errors.append(f"SUITE_EXTRA_OPTIONS_FILE may not set {key}")
        else:
            items.append((key, value))
    return tuple(items)


def load(environ=None, for_install=False):
    """Read and check every setting of R44. Raises SuiteError(2) on any problem."""
    reader = _Reader(os.environ if environ is None else environ)
    pguser = reader.raw("PGUSER", "odoo")
    if pguser == "postgres":
        reader.errors.append("PGUSER may not be postgres: Odoo refuses that user")
    sslmode = reader.raw("PGSSLMODE", "prefer")
    if sslmode not in SSL_MODES:
        reader.errors.append(f"PGSSLMODE must be one of {', '.join(SSL_MODES)}")
    db_name = reader.raw("SUITE_DB_NAME", required=True)
    if db_name and not DB_NAME.match(db_name):
        reader.errors.append(
            "SUITE_DB_NAME must match ^[A-Za-z0-9][A-Za-z0-9_.-]{0,62}$"
        )
    admin_passwd = reader.raw("SUITE_ADMIN_PASSWD", required=True)
    if admin_passwd and len(admin_passwd) < 16:
        reader.errors.append("SUITE_ADMIN_PASSWD must have at least 16 characters")
    domain = reader.raw("SUITE_DOMAIN", required=True)
    if domain and not HOST_NAME.match(domain):
        reader.errors.append(
            "SUITE_DOMAIN must be a host name without scheme, e.g. erp.example.com"
        )
    log_level = reader.raw("SUITE_LOG_LEVEL", "info")
    if log_level not in LOG_LEVELS:
        reader.errors.append(f"SUITE_LOG_LEVEL must be one of {', '.join(LOG_LEVELS)}")
    backup_time = reader.raw("SUITE_BACKUP_TIME", "02:30")
    if not HHMM.match(backup_time or ""):
        reader.errors.append("SUITE_BACKUP_TIME must be HH:MM (UTC)")
    admin_login = reader.raw("SUITE_ADMIN_LOGIN", required=for_install)
    admin_password = reader.raw("SUITE_ADMIN_PASSWORD", required=for_install)
    if for_install and admin_password:
        if len(admin_password) < 12:
            reader.errors.append(
                "SUITE_ADMIN_PASSWORD must have at least 12 characters"
            )
        if admin_password == admin_login or admin_password.lower() == "admin":
            reader.errors.append("SUITE_ADMIN_PASSWORD may not be admin or the login")
    cfg = Settings(
        pghost=reader.raw("PGHOST", "db"),
        pgport=reader.integer("PGPORT", 5432, 1, 65535),
        pguser=pguser,
        pgpassword=reader.raw("PGPASSWORD", required=True),
        pgsslmode=sslmode,
        db_name=db_name,
        admin_passwd=admin_passwd,
        domain=domain,
        workers=_workers(reader),
        max_cron_threads=reader.integer("SUITE_MAX_CRON_THREADS", 1),
        limit_memory_soft=reader.integer("SUITE_LIMIT_MEMORY_SOFT", 2147483648),
        limit_memory_hard=reader.integer("SUITE_LIMIT_MEMORY_HARD", 2684354560),
        limit_time_cpu=reader.integer("SUITE_LIMIT_TIME_CPU", 600),
        limit_time_real=reader.integer("SUITE_LIMIT_TIME_REAL", 1200),
        limit_request=reader.integer("SUITE_LIMIT_REQUEST", 65536),
        db_maxconn=reader.integer("SUITE_DB_MAXCONN", 64, 1),
        log_level=log_level,
        smtp_host=reader.raw("SMTP_HOST"),
        smtp_port=reader.integer("SMTP_PORT", 587, 1, 65535),
        smtp_ssl=reader.boolean("SMTP_SSL", False),
        smtp_user=reader.raw("SMTP_USER"),
        smtp_password=reader.raw("SMTP_PASSWORD"),
        email_from=reader.raw("SUITE_EMAIL_FROM"),
        extra_options=_extra_options(reader),
        auto_upgrade=reader.boolean("SUITE_AUTO_UPGRADE", True),
        backup_before_upgrade=reader.boolean("SUITE_BACKUP_BEFORE_UPGRADE", True),
        backup_dir=Path(reader.raw("SUITE_BACKUP_DIR", "/backups")),
        backup_time=backup_time,
        backup_keep=reader.integer("SUITE_BACKUP_KEEP", 14, 1),
        db_wait=reader.integer("SUITE_DB_WAIT", 60),
        admin_login=admin_login,
        admin_password=admin_password,
    )
    if reader.errors:
        raise SuiteError(USAGE, "\n".join(reader.errors))
    return cfg


def options(cfg, list_db=False):
    """The [options] of the configuration file, in order (R42, R44)."""
    items = {
        "addons_path": paths.ADDONS_PATH,
        "data_dir": str(paths.data_dir()),
        "proxy_mode": "True",
        "list_db": "True" if list_db else "False",
        "with_demo": "False",
        "http_interface": "0.0.0.0",
        "http_port": "8069",
        "gevent_port": "8072",
        "db_name": cfg.db_name,
        "dbfilter": "^" + re.escape(cfg.db_name) + "$",
        "db_host": cfg.pghost,
        "db_port": str(cfg.pgport),
        "db_user": cfg.pguser,
        "db_password": cfg.pgpassword,
        "db_sslmode": cfg.pgsslmode,
        "db_maxconn": str(cfg.db_maxconn),
        "admin_passwd": cfg.admin_passwd,
        # One-off commands (list_db) run no server: no workers, no cron threads.
        "workers": "0" if list_db else str(cfg.workers),
        "max_cron_threads": "0" if list_db else str(cfg.max_cron_threads),
        "limit_memory_soft": str(cfg.limit_memory_soft),
        "limit_memory_hard": str(cfg.limit_memory_hard),
        "limit_time_cpu": str(cfg.limit_time_cpu),
        "limit_time_real": str(cfg.limit_time_real),
        "limit_request": str(cfg.limit_request),
        "log_level": cfg.log_level,
    }
    if cfg.smtp_host:
        items["smtp_server"] = cfg.smtp_host
        items["smtp_port"] = str(cfg.smtp_port)
        items["smtp_ssl"] = "True" if cfg.smtp_ssl else "False"
        if cfg.smtp_user:
            items["smtp_user"] = cfg.smtp_user
        if cfg.smtp_password:
            items["smtp_password"] = cfg.smtp_password
    if cfg.email_from:
        items["email_from"] = cfg.email_from
    items.update(cfg.extra_options)
    return items


def render(cfg, list_db=False, masked=False):
    lines = ["[options]"]
    for key, value in options(cfg, list_db=list_db).items():
        if masked and ("password" in key or "passwd" in key):
            value = "***"
        lines.append(f"{key} = {value}")
    return "\n".join(lines) + "\n"


def _write_private(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(path, 0o600)


def apply_environment(cfg):
    """Odoo 19 reads PGHOST, PGPORT, PGUSER, PGPASSWORD, PGSSLMODE and PGDATABASE
    before its configuration file (and the *_REPLICA variables). Give every Odoo
    that suitectl starts the same values as the file."""
    os.environ.update(
        PGHOST=cfg.pghost,
        PGPORT=str(cfg.pgport),
        PGUSER=cfg.pguser,
        PGPASSWORD=cfg.pgpassword,
        PGSSLMODE=cfg.pgsslmode,
        PGDATABASE=cfg.db_name,
    )
    for name in ("PGHOST_REPLICA", "PGPORT_REPLICA"):
        os.environ.pop(name, None)


def write_config(cfg):
    """R41: render the server's file, mode 0600, and point ODOO_RC at it."""
    path = paths.config_path()
    _write_private(path, render(cfg))
    os.environ["ODOO_RC"] = str(path)
    return path


@contextlib.contextmanager
def cli_config(cfg):
    """R42: a temporary file with list_db = True for one operator command."""
    directory = paths.config_path().parent
    directory.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="cli-", suffix=".conf", dir=directory)
    os.close(fd)
    path = Path(name)
    try:
        _write_private(path, render(cfg, list_db=True))
        yield path
    finally:
        path.unlink(missing_ok=True)
