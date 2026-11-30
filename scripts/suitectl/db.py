"""PostgreSQL access through psycopg2, which the image's virtualenv has for Odoo.

psycopg2 is imported lazily so that the commands that need no database (and the
unit tests) work without it.
"""

import subprocess
import time

from suitectl.errors import DB_MISSING, DB_UNREACHABLE, ODOO_ERROR, SuiteError


def connect(cfg, dbname, timeout=5):
    import psycopg2

    return psycopg2.connect(
        host=cfg.pghost,
        port=cfg.pgport,
        user=cfg.pguser,
        password=cfg.pgpassword,
        sslmode=cfg.pgsslmode,
        dbname=dbname,
        connect_timeout=timeout,
    )


def wait_for_server(cfg):
    """R43 step 2: wait up to SUITE_DB_WAIT seconds, else exit 9."""
    import psycopg2

    deadline = time.monotonic() + cfg.db_wait
    while True:
        try:
            connect(cfg, "postgres").close()
            return
        except psycopg2.OperationalError as exc:
            if time.monotonic() >= deadline:
                raise SuiteError(
                    DB_UNREACHABLE,
                    f"PostgreSQL at {cfg.pghost}:{cfg.pgport} was not reachable "
                    f"within {cfg.db_wait} seconds: {str(exc).strip()}",
                ) from exc
            time.sleep(1)


def _maintenance(cfg):
    conn = connect(cfg, "postgres")
    conn.autocommit = True
    return conn


def database_exists(cfg, name):
    conn = _maintenance(cfg)
    try:
        with conn.cursor() as cr:
            cr.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))
            return cr.fetchone() is not None
    finally:
        conn.close()


def _pg_tool(cfg, argv, what):
    proc = subprocess.run(
        argv, env=cfg.pg_environ(), capture_output=True, text=True, check=False
    )
    if proc.returncode != 0:
        raise SuiteError(ODOO_ERROR, f"{what} failed: {proc.stderr.strip()}")


def create_database(cfg, name):
    """An empty database owned by PGUSER, as Odoo creates them (R88 step 3)."""
    _pg_tool(
        cfg,
        [
            "createdb",
            "--maintenance-db=postgres",
            "--encoding=unicode",
            "--lc-collate=C",
            "--template=template0",
            "--",
            name,
        ],
        f"creating database {name}",
    )


def drop_database(cfg, name):
    """Drop a database, closing other sessions first (R88 step 2, --force)."""
    _pg_tool(
        cfg,
        ["dropdb", "--maintenance-db=postgres", "--if-exists", "--force", "--", name],
        f"dropping database {name}",
    )


class Database:
    """Read-only queries on the suite's database."""

    def __init__(self, conn):
        self.conn = conn

    def _all(self, query, params=()):
        with self.conn.cursor() as cr:
            cr.execute(query, params)
            return cr.fetchall()

    def server_version(self):
        return self._all("SHOW server_version")[0][0].split()[0]

    def server_major(self):
        return int(self._all("SHOW server_version_num")[0][0]) // 10000

    def installed_modules(self):
        rows = self._all(
            "SELECT name, latest_version FROM ir_module_module "
            "WHERE state = 'installed'"
        )
        return {name: version for name, version in sorted(rows)}

    def module_states(self, names):
        rows = self._all(
            "SELECT name, state FROM ir_module_module WHERE name = ANY(%s)",
            (list(names),),
        )
        return dict(rows)

    def get_param(self, key):
        rows = self._all("SELECT value FROM ir_config_parameter WHERE key = %s", (key,))
        return rows[0][0] if rows else None

    def installed_graph(self):
        """Installed modules: name -> (auto_install, [dependencies])."""
        rows = self._all(
            "SELECT m.name, m.auto_install, "
            "array_remove(array_agg(d.name), NULL) "
            "FROM ir_module_module m "
            "LEFT JOIN ir_module_module_dependency d ON d.module_id = m.id "
            "WHERE m.state = 'installed' GROUP BY m.name, m.auto_install"
        )
        return {name: (bool(auto), list(deps)) for name, auto, deps in rows}

    def close(self):
        self.conn.close()


def open_database(cfg, name):
    """Connect to an existing database: exit 8 if it does not exist."""
    wait_for_server(cfg)
    if not database_exists(cfg, name):
        raise SuiteError(DB_MISSING, f"database {name} does not exist")
    try:
        return Database(connect(cfg, name))
    except Exception as exc:  # psycopg2 errors, imported lazily
        raise SuiteError(ODOO_ERROR, f"cannot connect to {name}: {exc}") from exc
