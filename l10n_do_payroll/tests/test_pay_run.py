# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #346: computing and confirming a pay run costs the same number of
queries per employee whatever the size of the run, and a run too large for one
request is confirmed in the background, payslip by payslip, with its progress
and the names of the payslips not confirmed (R75)."""

from unittest.mock import patch

from odoo.tests import tagged

from ..models.payslip_control import BATCH_PARAMETER, LIMIT_PARAMETER
from .common import D, DoPayrollCase


def no_commit(self, processed=0, *, remaining=None, deactivate=False):
    """``ir.cron._commit_progress`` in a test: no commit, time left."""
    return float("inf")


class _Interrupted(Exception):
    """The worker stops in the middle of a batch (a timeout, a restart)."""


@tagged("post_install", "-at_install")
class TestPayRun(DoPayrollCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_people()
        cls.Run = cls.env["hr.payslip.run"]
        cls.Cron = cls.env["ir.cron"]
        cls.serial = 0

    def setUp(self):
        super().setUp()
        self.answer("D2", "ninguno", D(2026, 1, 1))

    def new_run(self, employees, name="Nómina marzo 2026"):
        run = self.Run.create(
            {
                "name": name,
                "date_start": D(2026, 3, 1),
                "date_end": D(2026, 3, 31),
                "company_id": self.company.id,
                "journal_id": self.journal.id,
            }
        )
        slips = self.env["hr.payslip"]
        for employee, inputs in employees:
            slips |= self.payslip(employee, 2026, 3, inputs=inputs, compute=False)
        slips.payslip_run_id = run
        return run

    def staff(self, count):
        """``count`` made-up employees paid above the minimum, with an NSS only
        (no check of the identity documents gives a warning)."""
        employees = []
        for _index in range(count):
            type(self).serial += 1
            employees.append(
                (
                    self._employee(
                        f"Persona Inventada {self.serial}",
                        40000.0 + 100 * self.serial,
                        nss=f"8{self.serial:08d}",
                        department=self.ventas,
                    ),
                    None,
                )
            )
        return employees

    def queries(self, run):
        """The queries of computing the run's payslips, then of confirming
        the run."""
        counts = []
        for step in (run.slip_ids.compute_sheet, run.action_l10n_do_confirm):
            self.env.flush_all()
            self.env.invalidate_all()
            start = self.cr.sql_log_count
            step()
            self.env.flush_all()
            counts.append(self.cr.sql_log_count - start)
        return counts

    # Part 4 of the issue -----------------------------------------------------------

    def test_queries_per_employee_do_not_grow_with_the_run(self):
        """Issue #346: each more employee costs as many queries in a run of 12
        as in a run of 6: figures and decisions are looked up once per run,
        and nothing makes a payslip read again what the others read."""
        self.queries(self.new_run(self.staff(2), "Nómina de calentamiento"))
        sizes = (3, 6, 12)
        runs = {size: self.new_run(self.staff(size)) for size in sizes}
        counts = {size: self.queries(run) for size, run in runs.items()}
        for step, label in enumerate(("compute", "confirm")):
            small = (counts[6][step] - counts[3][step]) / 3
            large = (counts[12][step] - counts[6][step]) / 6
            with self.subTest(step=label, counts=counts):
                self.assertLessEqual(large, small + 1)
        for run in runs.values():
            self.assertEqual(set(run.slip_ids.mapped("state")), {"done"})
            self.assertTrue(all(run.slip_ids.mapped("move_id")))

    # Part 3 of the issue -----------------------------------------------------------

    def background_run(self):
        """A run of Ana, Bruno, Carla (with the advance of test 32, D-C7) and
        Darío, with a limit of 2 payslips per request and batches of 2."""
        params = self.env["ir.config_parameter"].sudo()
        params.set_param(LIMIT_PARAMETER, "2")
        params.set_param(BATCH_PARAMETER, "2")
        return self.new_run(
            [
                (self.ana, None),
                (self.bruno, None),
                (self.carla, {"DO_ANT": 30000.0}),
                (self.dario, None),
            ]
        )

    def slip(self, run, employee):
        return run.slip_ids.filtered(lambda p: p.employee_id == employee)

    def test_small_run_confirmed_in_the_request(self):
        """R75: a run within the limit is confirmed in the request, as before."""
        self.env["ir.config_parameter"].sudo().set_param(LIMIT_PARAMETER, "4")
        run = self.new_run([(self.ana, None), (self.dario, None)])
        result = run.action_l10n_do_confirm()
        self.assertEqual(result["params"]["type"], "success")
        self.assertEqual(set(run.slip_ids.mapped("state")), {"done"})
        self.assertFalse(run.l10n_do_confirm_state)

    def test_large_run_confirmed_in_the_background(self):
        """Issue #346: a run above the limit is queued; the scheduled job
        confirms it batch by batch, shows the progress and names the payslips
        it could not confirm; the run's entry mode is respected."""
        run = self.background_run()
        with patch.object(type(self.Cron), "_trigger") as trigger:
            result = run.action_l10n_do_confirm()
        trigger.assert_called()
        self.assertEqual(result["tag"], "display_notification")
        self.assertEqual(result["params"]["type"], "success")
        self.assertEqual(run.l10n_do_confirm_state, "queued")
        self.assertEqual(
            (run.l10n_do_confirm_done, run.l10n_do_confirm_total), (0, 4)
        )
        self.assertEqual(set(run.slip_ids.mapped("state")), {"draft"})
        # Asking again while it is queued queues nothing more.
        again = run.action_l10n_do_confirm()
        self.assertEqual(again["params"]["type"], "info")
        self.assertEqual(run.l10n_do_confirm_total, 4)

        with patch.object(type(self.Cron), "_commit_progress", no_commit):
            # One batch only: the job stopped after it, as when its time is up.
            run._l10n_do_confirm_next_batch()
            self.assertEqual(run.l10n_do_confirm_state, "queued")
            self.assertEqual(run.l10n_do_confirm_done, 2)
            self.Run._cron_l10n_do_confirm_runs()
        self.assertEqual(run.l10n_do_confirm_state, "done")
        self.assertEqual(
            (run.l10n_do_confirm_done, run.l10n_do_confirm_total), (4, 4)
        )
        carla = self.slip(run, self.carla)
        others = run.slip_ids - carla
        self.assertEqual(set(others.mapped("state")), {"done"})
        self.assertEqual(carla.state, "verify")
        self.assertEqual(run.l10n_do_unconfirmed_ids, carla)
        self.assertIn("Carla Ejemplo Díaz", run.l10n_do_confirm_report)
        self.assertIn("D-C7", run.l10n_do_confirm_report)
        for slip in others:
            self.assertEqual(len(slip.move_id), 1)
            self.assertTrue(slip.l10n_do_fingerprint)
        # The amounts are those of the same payslips confirmed in a request.
        self.assertAmounts(self.slip(run, self.ana), {"DO_NETO": 52967.35})
        listed = run.action_l10n_do_unconfirmed()
        self.assertEqual(self.env["hr.payslip"].search(listed["domain"]), carla)

    def test_stopped_halfway_confirms_nothing_twice(self):
        """Issue #346: when the job stops in the middle of a batch, that batch
        is undone; the next run of the job starts from it and the payslips of
        the batches already done are neither confirmed nor posted again."""
        run = self.background_run()
        with patch.object(type(self.Cron), "_trigger"):
            run.action_l10n_do_confirm()
        with patch.object(type(self.Cron), "_commit_progress", no_commit):
            run._l10n_do_confirm_next_batch()
            first = run.slip_ids.filtered(lambda p: p.state == "done")
            self.assertEqual(len(first), 2)
            moves = first.move_id
            fingerprints = first.mapped("l10n_do_fingerprint")
            Payslip = type(self.env["hr.payslip"])
            original = Payslip._l10n_do_post

            def interrupted(slips):
                original(slips)
                raise _Interrupted()

            with (
                patch.object(Payslip, "_l10n_do_post", interrupted),
                self.assertRaises(_Interrupted),
                self.env.cr.savepoint(),
            ):
                self.Run._cron_l10n_do_confirm_runs()
            self.assertEqual(run.l10n_do_confirm_done, 2)
            self.assertEqual(len(run.slip_ids.filtered(lambda p: p.state == "done")), 2)
            self.Run._cron_l10n_do_confirm_runs()
        self.assertEqual(run.l10n_do_confirm_state, "done")
        self.assertEqual(first.move_id, moves)
        self.assertEqual(first.mapped("l10n_do_fingerprint"), fingerprints)
        done = run.slip_ids.filtered(lambda p: p.state == "done")
        self.assertEqual(len(done), 3)
        self.assertEqual(
            self.env["account.move"].search_count(
                [("ref", "in", done.mapped("number"))]
            ),
            3,
            "one entry per payslip, none posted twice",
        )

    def test_background_payslip_that_cannot_be_computed(self):
        """Issue #346: a payslip whose computation stops (here a decision the
        company has not made) is listed with the reason; the others of its
        batch are confirmed."""
        run = self.background_run()
        self.slip(run, self.carla).input_line_ids.filtered(
            lambda i: i.code == "DO_ANT"
        ).amount = 0.0
        # Carla is paid for part of the month: her salary needs D1, which the
        # company has not answered.
        self.carla.version_id.write(
            {"date_version": D(2026, 3, 10), "contract_date_start": D(2026, 3, 10)}
        )
        with (
            patch.object(type(self.Cron), "_trigger"),
            patch.object(type(self.Cron), "_commit_progress", no_commit),
        ):
            run.action_l10n_do_confirm()
            self.Run._cron_l10n_do_confirm_runs()
        carla = self.slip(run, self.carla)
        self.assertEqual(run.l10n_do_unconfirmed_ids, carla)
        self.assertIn("Carla Ejemplo Díaz", run.l10n_do_confirm_report)
        self.assertIn("D1", run.l10n_do_confirm_report)
        self.assertEqual(
            set((run.slip_ids - carla).mapped("state")), {"done"}, "the others"
        )

    def test_background_run_with_one_entry(self):
        """R86: with one entry per pay run, the run's entry is posted when the
        last batch is done, once."""
        self.company.l10n_do_payroll_posting = "run"
        run = self.background_run()
        with (
            patch.object(type(self.Cron), "_trigger"),
            patch.object(type(self.Cron), "_commit_progress", no_commit),
        ):
            run.action_l10n_do_confirm()
            run._l10n_do_confirm_next_batch()
            self.assertFalse(run.slip_ids.move_id, "posted with the last batch")
            self.Run._cron_l10n_do_confirm_runs()
        done = run.slip_ids.filtered(lambda p: p.state == "done")
        self.assertEqual(len(done), 3)
        self.assertEqual(len(done.move_id), 1)
        self.assertEqual(done.move_id.ref, "Nómina marzo 2026")

    def test_background_spanish(self):
        """The progress and the report read in Spanish; the job writes in the
        language of the user who asked."""
        self._spanish()
        self.env.user.lang = "es_DO"
        run = self.background_run()
        es = run.with_context(lang="es_DO")
        with (
            patch.object(type(self.Cron), "_trigger"),
            patch.object(type(self.Cron), "_commit_progress", no_commit),
        ):
            result = es.action_l10n_do_confirm()
            self.assertEqual(
                result["params"]["message"],
                "Las 4 nóminas se confirmarán en segundo plano. El lote muestra el "
                "avance.",
            )
            again = es.action_l10n_do_confirm()
            self.assertEqual(
                again["params"]["message"],
                "Las nóminas de este lote ya se están confirmando en segundo plano.",
            )
            self.Run._cron_l10n_do_confirm_runs()
        self.assertEqual(
            es._fields["l10n_do_confirm_state"].convert_to_export(
                es.l10n_do_confirm_state, es
            ),
            "Terminada",
        )
        self.assertTrue(
            es.l10n_do_confirm_report.startswith("Carla Ejemplo Díaz"),
            es.l10n_do_confirm_report,
        )
        self.assertIn(
            "El neto a pagar de Carla Ejemplo Díaz es negativo",
            es.l10n_do_confirm_report,
        )
