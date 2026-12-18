# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Integration tests I1 to I4 of specs/automation_oca_mass_mailing.md
(section G, issue #34), on a real multi-worker Odoo server.

They need commits, a separate server process and kills, so they cannot run
inside Odoo's test transaction, and ``tests/__init__.py`` does not import this
file. Run it by hand, in the CI image, with a Postgres reachable through the
usual ``PG*`` environment variables:

    pip install aiosmtpd==1.4.6
    python3 run_volume_checks.py [--checks I1,I2,I3,I4] [--size 2000]

Each check creates a fresh database (copied from a template database with the
module installed), fixture F3 and automation A13 started and enrolled, all
committed; it points the outgoing mail server at a local SMTP catcher
(``aiosmtpd``) that records every message it accepts; it starts Odoo with
``--workers=2 --max-cron-threads=1``; it starts the step job with
``ir.cron._trigger()`` committed from a separate ``odoo shell``; and it reads
the state through SQL from a separate connection. Data is fictional
(``example.com`` addresses).

Exit status 0 when every check passed.
"""

import argparse
import collections
import json
import logging
import os
import re
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import psycopg2
from psycopg2 import sql

MODULE = "automation_oca_mass_mailing"
REPO = Path(__file__).resolve().parents[3]
_logger = logging.getLogger("volume_checks")
STEP_JOB = "Automation: Execute scheduled activities"
DRAIN_TIMEOUT = 15 * 60
SEED = """
import json
size = {size}
us = env.ref("base.us")
leads = env["crm.lead"].create([
    {{
        "name": f"Vol {{index:04d}}",
        "email_from": f"vol{{index:04d}}@example.com",
        "type": "lead",
        "country_id": us.id,
        "company_id": False,
    }}
    for index in range(1, size + 1)
])
model = env["ir.model"]._get("crm.lead")
template = env["mail.template"].create({{
    "name": "MT1",
    "model_id": model.id,
    "subject": "Welcome",
    "body_html": '<p>Hi <a href="https://example.com/offer">see the offer</a></p>',
}})
action = env["ir.actions.server"].create({{
    "name": "Mark reached",
    "state": "code",
    "model_id": model.id,
    "code": "records.write({{'priority': '2'}})",
}})
a13 = env["automation.configuration"].create({{
    "name": "Volume",
    "model_id": model.id,
    "editable_domain": "[('name', '=like', 'Vol %')]",
    "is_periodic": False,
}})
v1 = env["automation.configuration.step"].create({{
    "name": "Volume note",
    "configuration_id": a13.id,
    "step_type": "mail",
    "trigger_type": "start",
    "trigger_interval": 0,
    "trigger_interval_type": "hours",
    "mail_template_id": template.id,
}})
env["automation.configuration.step"].create({{
    "name": "Mark reached",
    "configuration_id": a13.id,
    "step_type": "action",
    "parent_id": v1.id,
    "trigger_type": "after_step",
    "trigger_interval": 1,
    "trigger_interval_type": "days",
    "server_action_id": action.id,
}})
env["ir.mail_server"].search([]).active = False
env["ir.mail_server"].create({{
    "name": "SMTP catcher",
    "smtp_host": "127.0.0.1",
    "smtp_port": {smtp_port},
    "smtp_encryption": "none",
}})
# The checks start the step job themselves; nothing may run it before.
step_job = env.ref("automation_oca.cron_step_execute")
step_job.active = False
env.ref("mail.ir_cron_mail_scheduler_action").active = False
a13.start_automation()
a13.run_automation()
env["ir.cron.trigger"].search([("cron_id", "=", step_job.id)]).unlink()
env.cr.commit()
print("RESULT:" + json.dumps({{
    "v1": v1.id,
    "mailing": v1.mailing_id.id,
    "vol_0007": leads.filtered(lambda lead: lead.name == "Vol 0007").id,
}}))
"""
TRIGGER = """
for xmlid in {xmlids!r}:
    cron = env.ref(xmlid)
    cron.active = True
    cron._trigger()
env.cr.commit()
print("RESULT:" + "{{}}")
"""
RUN_BUTTON = """
import json
from odoo.exceptions import LockError
step = env["automation.record.step"].browse({step_id})
try:
    step.action_run()
    outcome = "ran"
except LockError as error:
    outcome = "lock error: " + str(error)
env.cr.rollback()
print("RESULT:" + json.dumps({{"outcome": outcome}}))
"""


class CheckFailed(AssertionError):
    pass


def check(condition, message):
    if not condition:
        raise CheckFailed(message)
    _logger.info("    ok: %s", message)


# ------------------------------------------------------------
# SMTP catcher
# ------------------------------------------------------------


class Catcher:
    """A local SMTP server that records the recipients of each message."""

    def __init__(self):
        from aiosmtpd.controller import Controller

        self.messages = []
        self.lock = threading.Lock()
        catcher = self

        class Handler:
            async def handle_DATA(self, server, session, envelope):  # noqa: N802
                with catcher.lock:
                    catcher.messages.append(sorted(envelope.rcpt_tos))
                return "250 Message accepted"

        self.port = free_port()
        self.controller = Controller(Handler(), hostname="127.0.0.1", port=self.port)
        self.controller.start()

    def reset(self):
        with self.lock:
            self.messages = []

    def count(self):
        with self.lock:
            return len(self.messages)

    def check_one_per_address(self, size):
        with self.lock:
            messages = list(self.messages)
        expected = {f"vol{index:04d}@example.com" for index in range(1, size + 1)}
        recipients = collections.Counter(
            address for message in messages for address in message
        )
        check(len(messages) == size, f"the catcher holds {len(messages)} messages")
        check(
            set(recipients) == expected and set(recipients.values()) == {1},
            "one message for each of vol0001@example.com to "
            f"vol{size:04d}@example.com, none twice",
        )

    def stop(self):
        self.controller.stop()


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


# ------------------------------------------------------------
# Odoo
# ------------------------------------------------------------


class Odoo:
    def __init__(self, workdir, addons_path):
        self.workdir = Path(workdir)
        self.config = self.workdir / "odoo.cfg"
        self.config.write_text(f"[options]\naddons_path = {addons_path}\n")
        self.server = None
        self.logfile = None

    def command(self, *args):
        return ["odoo", *args[:1], "-c", str(self.config), *args[1:]]

    def install_template(self, template):
        if database_exists(template):
            return
        _logger.info("Installing %s in template database %s...", MODULE, template)
        subprocess.run(
            self.command(
                "server",
                "-d",
                template,
                "-i",
                MODULE,
                "--stop-after-init",
                "--no-http",
                "--logfile",
                str(self.workdir / "install.log"),
            ),
            check=True,
        )

    def shell(self, database, code):
        result = subprocess.run(
            self.command("shell", "-d", database, "--no-http", "--log-level=warn"),
            input=code,
            capture_output=True,
            text=True,
            check=False,
        )
        for line in result.stdout.splitlines():
            if line.startswith("RESULT:"):
                return json.loads(line[len("RESULT:") :])
        raise RuntimeError(f"odoo shell failed:\n{result.stdout}\n{result.stderr}")

    def start(self, database, name, *options):
        self.logfile = self.workdir / f"{name}.log"
        self.server = subprocess.Popen(
            self.command(
                "server",
                "-d",
                database,
                f"--db-filter=^{database}$",
                "--workers=2",
                "--max-cron-threads=1",
                f"--http-port={free_port()}",
                f"--gevent-port={free_port()}",
                f"--logfile={self.logfile}",
                *options,
            ),
            start_new_session=True,
        )
        # Wait until the cron worker is up.
        deadline = time.monotonic() + 120
        while time.monotonic() < deadline:
            if self.logfile.exists() and "WorkerCron" in self.logfile.read_text():
                return
            time.sleep(0.5)
        raise RuntimeError("Odoo did not start its cron worker")

    def kill(self):
        """SIGKILL the master and its workers (one process group)."""
        if self.server and self.server.poll() is None:
            os.killpg(self.server.pid, signal.SIGKILL)
            self.server.wait()
        self.server = None

    def stop(self):
        if self.server and self.server.poll() is None:
            os.killpg(self.server.pid, signal.SIGTERM)
            try:
                self.server.wait(30)
            except subprocess.TimeoutExpired:
                self.kill()
        self.server = None

    def log(self):
        return (
            self.logfile.read_text() if self.logfile and self.logfile.exists() else ""
        )


def connect(database="postgres"):
    connection = psycopg2.connect(dbname=database)
    connection.autocommit = True
    return connection


def database_exists(name):
    with connect() as connection, connection.cursor() as cr:
        cr.execute("SELECT 1 FROM pg_database WHERE datname = %s", [name])
        return bool(cr.fetchone())


def create_database(name, template):
    connection = connect()
    with connection.cursor() as cr:
        cr.execute(sql.SQL("DROP DATABASE IF EXISTS {}").format(sql.Identifier(name)))
        cr.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(name), sql.Identifier(template)
            )
        )
    connection.close()


def drop_database(name):
    connection = connect()
    with connection.cursor() as cr:
        cr.execute(
            sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(
                sql.Identifier(name)
            )
        )
    connection.close()


class State:
    """Reads the state of A13 through SQL, from its own connection."""

    def __init__(self, database, ids):
        self.connection = connect(database)
        self.ids = ids

    def one(self, query, *params):
        with self.connection.cursor() as cr:
            cr.execute(query, params)
            return cr.fetchone()[0]

    def v1(self, state):
        return self.one(
            "SELECT count(*) FROM automation_record_step "
            "WHERE configuration_step_id = %s AND state = %s",
            self.ids["v1"],
            state,
        )

    def traces(self, status=None):
        query = "SELECT count(*) FROM mailing_trace WHERE mass_mailing_id = %s"
        params = [self.ids["mailing"]]
        if status:
            query += " AND trace_status = %s"
            params.append(status)
        return self.one(query, *params)

    def v1_mails(self):
        return self.one(
            "SELECT count(*) FROM mail_mail m "
            "JOIN automation_record_step s ON s.id = m.automation_record_step_id "
            "WHERE s.configuration_step_id = %s",
            self.ids["v1"],
        )

    def scheduled_with_trace(self):
        return self.one(
            "SELECT count(*) FROM automation_record_step s "
            "WHERE s.configuration_step_id = %s AND s.state = 'scheduled' "
            "AND EXISTS (SELECT 1 FROM mailing_trace t "
            "WHERE t.automation_record_step_id = s.id)",
            self.ids["v1"],
        )

    def due(self):
        return self.one(
            "SELECT count(*) FROM automation_record_step s "
            "JOIN automation_record r ON r.id = s.record_id "
            "JOIN automation_configuration_step c ON c.id = s.configuration_step_id "
            "WHERE c.configuration_id = "
            "(SELECT configuration_id FROM automation_configuration_step "
            "WHERE id = %s) "
            "AND s.state = 'scheduled' "
            "AND s.scheduled_date <= (now() at time zone 'utc')",
            self.ids["v1"],
        )

    def outgoing(self):
        return self.one("SELECT count(*) FROM mail_mail WHERE state = 'outgoing'")

    def step_of(self, lead_id):
        return self.one(
            "SELECT s.id FROM automation_record_step s "
            "JOIN automation_record r ON r.id = s.record_id "
            "WHERE s.configuration_step_id = %s AND r.res_id = %s",
            self.ids["v1"],
            lead_id,
        )

    def close(self):
        self.connection.close()


def wait_for(condition, timeout, what, interval=1.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if condition():
            return
        time.sleep(interval)
    raise CheckFailed(f"timed out waiting for {what}")


def wait_drained(state, size, catcher=None):
    """ "The queue drains": no step of A13 due and no email outgoing (and
    every message has reached the catcher)."""
    wait_for(
        lambda: not state.due()
        and not state.outgoing()
        and (catcher is None or catcher.count() >= size),
        DRAIN_TIMEOUT,
        "the queue to drain",
        interval=2,
    )
    time.sleep(3)  # let late messages arrive, if any (there should be none)


def step_job_lines(log, kind):
    return re.findall(rf"Job '{re.escape(STEP_JOB)}' \(\d+\) {kind}.*", log)


def check_no_limit_lines(log):
    for marker in ("timeout after", "virtual real time limit", "CPU time limit"):
        check(marker not in log, f'the log has no "{marker}" line')


# ------------------------------------------------------------
# The checks
# ------------------------------------------------------------


def check_i1(odoo, database, state, catcher, size):
    """I1 (R52, R54): one call of the step job, under 120 s, no limit hit;
    then exactly one message per address."""
    odoo.start(database, "i1")
    odoo.shell(
        database,
        TRIGGER.format(
            xmlids=[
                "mail.ir_cron_mail_scheduler_action",
                "automation_oca.cron_step_execute",
            ]
        ),
    )
    started = time.monotonic()
    wait_for(lambda: not state.v1("scheduled"), 600, "no V1 step scheduled")
    _logger.info("    (no V1 step scheduled after %.1f s)", time.monotonic() - started)
    wait_for(
        lambda: step_job_lines(odoo.log(), "fully done"), 60, "the step job's end line"
    )
    log = odoo.log()
    starting = step_job_lines(log, "starting")
    done = step_job_lines(log, "fully done")
    check(len(starting) == 1, f"one 'starting' line for the step job ({len(starting)})")
    check(len(done) == 1, f"one 'fully done' line for the step job ({len(done)})")
    duration = float(re.search(r"duration ([\d.]+)s", done[0]).group(1))
    check(duration < 120, f"the step job took {duration:.2f} s, under 120 s")
    check_no_limit_lines(log)
    wait_drained(state, size, catcher)
    catcher.check_one_per_address(size)
    odoo.stop()


def check_i2(odoo, database, state, catcher, size):
    """I2 (R49, R51, R55): SIGKILL in the middle of the step job, then a
    rerun; exactly one message per address."""
    odoo.start(database, "i2")
    odoo.shell(database, TRIGGER.format(xmlids=["automation_oca.cron_step_execute"]))
    low, high = size // 4, size * 3 // 4
    wait_for(
        lambda: low <= state.v1("done") <= high,
        600,
        f"between {low} and {high} V1 steps done",
        interval=0.1,
    )
    odoo.kill()
    done = state.v1("done")
    _logger.info("    (killed with %s V1 steps done)", done)
    check(low <= done <= high, f"killed with {done} V1 steps done")
    check(state.traces() == done, f"{done} traces on V1's step mailing")
    check(state.v1_mails() == done, f"{done} emails linked to V1 steps")
    check(state.scheduled_with_trace() == 0, "no scheduled V1 step has a trace")
    check(catcher.count() == 0, "the catcher holds no message")
    odoo.start(database, "i2-rerun")
    odoo.shell(
        database,
        TRIGGER.format(
            xmlids=[
                "automation_oca.cron_step_execute",
                "mail.ir_cron_mail_scheduler_action",
            ]
        ),
    )
    wait_drained(state, size, catcher)
    catcher.check_one_per_address(size)
    check(state.v1("done") == size, f"{size} V1 steps done")
    check(state.traces("sent") == size, f"{size} traces, all sent")
    odoo.stop()


def check_i3(odoo, database, state, catcher, size):
    """I3 (R51, R52, R55): Odoo's own limit kills the cron worker; the job
    keeps progressing; then exactly one message per address."""
    odoo.start(database, "i3", "--limit-time-real-cron=20")
    odoo.shell(database, TRIGGER.format(xmlids=["automation_oca.cron_step_execute"]))

    # Odoo 19's cron worker sleeps (60 to 69 s, or until a NOTIFY on
    # "cron_trigger") before it polls, and the master's 20 s watchdog kills
    # it during that sleep: with this limit, a new worker never polls on its
    # own (see .fleet/questions.md). Wake the workers every 5 s instead,
    # standing for their polls.
    # The workers LISTEN on the "postgres" database, as Odoo's _notifydb.
    waker = connect("postgres")

    def due_after_waking():
        with waker.cursor() as cr:
            cr.execute("SELECT pg_notify('cron_trigger', %s)", [database])
        return not state.due()

    try:
        wait_for(due_after_waking, DRAIN_TIMEOUT, "no V1 step due", interval=5)
    finally:
        waker.close()
    log = odoo.log()
    kills = re.findall(r"WorkerCron \(\d+\) timeout after 20s", log)
    check(kills, f"the master killed the cron worker {len(kills)} time(s)")
    check(catcher.count() == 0, "the catcher holds no message yet")
    odoo.stop()
    odoo.start(database, "i3-rerun")
    odoo.shell(
        database,
        TRIGGER.format(
            xmlids=[
                "mail.ir_cron_mail_scheduler_action",
                "automation_oca.cron_step_execute",
            ]
        ),
    )
    wait_drained(state, size, catcher)
    catcher.check_one_per_address(size)
    odoo.stop()


def check_i4(odoo, database, state, catcher, size):
    """I4 (R53): a participant step locked by another transaction is left
    alone by the job and refused by the run button; once released, it runs
    once."""
    step_id = state.step_of(state.ids["vol_0007"])
    holder = psycopg2.connect(dbname=database)
    with holder.cursor() as cr:
        cr.execute(
            "SELECT id FROM automation_record_step WHERE id = %s FOR UPDATE", [step_id]
        )
    odoo.start(database, "i4")
    odoo.shell(database, TRIGGER.format(xmlids=["automation_oca.cron_step_execute"]))
    wait_for(
        lambda: step_job_lines(odoo.log(), "fully done"),
        600,
        "the step job to be fully done",
    )
    check(state.v1("done") == size - 1, f"{size - 1} V1 steps done")
    step_state = state.one(
        "SELECT state FROM automation_record_step WHERE id = %s", step_id
    )
    check(step_state == "scheduled", "Vol 0007's step is still scheduled")
    check(
        not state.one(
            "SELECT count(*) FROM mailing_trace WHERE automation_record_step_id = %s",
            step_id,
        ),
        "Vol 0007's step has no trace",
    )
    check(
        not state.one(
            "SELECT count(*) FROM mail_mail WHERE automation_record_step_id = %s",
            step_id,
        ),
        "Vol 0007's step has no email",
    )
    outcome = odoo.shell(database, RUN_BUTTON.format(step_id=step_id))["outcome"]
    check(outcome.startswith("lock error"), f"the run button gives a {outcome!r}")
    check(
        state.one("SELECT state FROM automation_record_step WHERE id = %s", step_id)
        == "scheduled",
        "the step is unchanged",
    )
    holder.rollback()
    holder.close()
    odoo.shell(database, TRIGGER.format(xmlids=["automation_oca.cron_step_execute"]))
    wait_for(
        lambda: state.one(
            "SELECT state FROM automation_record_step WHERE id = %s", step_id
        )
        == "done",
        300,
        "Vol 0007's step to be done",
    )
    check(
        state.one(
            "SELECT count(*) FROM mailing_trace WHERE automation_record_step_id = %s",
            step_id,
        )
        == 1,
        "Vol 0007's step has one trace",
    )
    odoo.shell(database, TRIGGER.format(xmlids=["mail.ir_cron_mail_scheduler_action"]))
    wait_drained(state, size, catcher)
    catcher.check_one_per_address(size)
    odoo.stop()


CHECKS = {"I1": check_i1, "I2": check_i2, "I3": check_i3, "I4": check_i4}


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--checks", default="I1,I2,I3,I4")
    parser.add_argument("--size", type=int, default=2000)
    parser.add_argument(
        "--addons-path",
        default=",".join(
            filter(None, [os.environ.get("ADDONS_PATH", "/opt/odoo/addons"), str(REPO)])
        ),
    )
    parser.add_argument("--template", default=f"{MODULE}_volume_template")
    parser.add_argument("--keep", action="store_true", help="keep the databases")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    logging.getLogger("mail.log").setLevel(logging.WARNING)  # aiosmtpd's

    workdir = tempfile.mkdtemp(prefix="volume-checks-")
    _logger.info("Logs in %s", workdir)
    odoo = Odoo(workdir, args.addons_path)
    odoo.install_template(args.template)
    catcher = Catcher()
    results = {}
    try:
        for name in args.checks.split(","):
            name = name.strip().upper()
            database = f"{MODULE}_volume_{name.lower()}"
            _logger.info("%s: preparing %s (%s leads)...", name, database, args.size)
            create_database(database, args.template)
            catcher.reset()
            ids = odoo.shell(
                database, SEED.format(size=args.size, smtp_port=catcher.port)
            )
            state = State(database, ids)
            _logger.info("%s: running", name)
            try:
                CHECKS[name](odoo, database, state, catcher, args.size)
                results[name] = "passed"
            except CheckFailed as error:
                results[name] = f"FAILED: {error}"
            finally:
                odoo.kill()
                state.close()
                if not args.keep:
                    drop_database(database)
            _logger.info("%s: %s", name, results[name])
    finally:
        odoo.kill()
        catcher.stop()
    _logger.info(json.dumps(results, indent=2))
    return 0 if all(result == "passed" for result in results.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
