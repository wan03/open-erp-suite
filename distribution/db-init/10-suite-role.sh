#!/bin/sh
# Creates the database role of the suite on the first start of an empty data volume
# (specs/distribution.md R52). The PostgreSQL image runs the scripts of
# /docker-entrypoint-initdb.d/ only then. The role may create databases, and is
# neither a superuser nor allowed to create roles.
set -eu
if [ ! -s /run/secrets/pg_odoo_password ]; then
    echo "10-suite-role.sh: /run/secrets/pg_odoo_password is missing or empty" >&2
    exit 1
fi
# psql reads the password itself, so it never appears on a command line.
psql -v ON_ERROR_STOP=1 --username "${POSTGRES_USER}" --dbname "${POSTGRES_DB}" <<'SQL'
\set password `cat /run/secrets/pg_odoo_password`
CREATE ROLE odoo LOGIN NOSUPERUSER NOCREATEROLE CREATEDB PASSWORD :'password';
SQL
