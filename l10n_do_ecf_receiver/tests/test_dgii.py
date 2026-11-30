from datetime import timedelta

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import tagged

from . import fixtures
from .common import ReceiverCommon


@tagged("post_install_l10n", "post_install", "-at_install")
class TestDgiiStatus(ReceiverCommon):
    """Acceptance test 23: DGII's status of a received e-CF (R30-R32, R49)."""

    def setUp(self):
        super().setUp()
        self.record = self.bill_of(self.signed())
        self.bill = self.record.bill_id
        self.start = self.record.received_at

    def cron_at(self, minutes):
        with self.frozen(self.start + timedelta(minutes=minutes)):
            self.run_cron()

    def test_23a_back_off_until_accepted(self):
        """R30, R32, R49: 0 three times, then 1, at 1, 5, 15 and 60 minutes;
        posting waits for the acceptance."""
        self.fake.status_answers.extend([{"codigo": 0}] * 3 + [{"codigo": 1}])
        self.cron_at(0.5)
        self.assertEqual(self.fake.count("received_status"), 0)
        elapsed = 0
        for delay in (1, 5, 15):
            elapsed += delay
            self.cron_at(elapsed)
            self.assertEqual(self.record.dgii_state, "pending")
        self.assertEqual(self.fake.count("received_status"), 3)
        self.cron_at(elapsed + 59)
        self.assertEqual(self.fake.count("received_status"), 3)
        with self.assertRaisesRegex(UserError, "Waiting for DGII"):
            self.bill.action_post()
        self.cron_at(elapsed + 60)
        self.assertEqual(self.record.dgii_state, "accepted")
        self.assertEqual(self.record.dgii_check_count, 4)
        self.assertFalse(self.record.dgii_next_check_at)
        self.bill.action_post()
        self.assertEqual(self.bill.state, "posted")
        query = self.fake.query_of("received_status")[0]
        self.assertIn("rncemisor=131000029", query)
        self.assertIn("ncfelectronico=E310000000101", query)
        self.assertIn("rnccomprador=131000012", query)
        call = next(c for c in self.fake.calls if c["operation"] == "received_status")
        self.assertTrue(call["url"].startswith("https://ecf.dgii.gov.do/ecf/"))
        self.assertTrue(call["headers"]["Authorization"].startswith("Bearer "))

    def test_23i_not_found_keeps_pending_and_shows_answer(self):
        """R30, R32, R49 (test 23): the first check is due at received_at + 60 s
        exactly; codigo 0 keeps the status pending and shows DGII's last answer
        (estado, mensaje, time); a transport error does not replace it."""
        self.assertEqual(
            self.record.dgii_next_check_at, self.start + timedelta(seconds=60)
        )
        not_found = {
            "codigo": 0,
            "estado": "No encontrado",
            "mensaje": "Documento ficticio no localizado",
        }
        self.fake.status_answers.extend([not_found] * 3 + [(500, "")])
        elapsed = 0
        for delay in (1, 5, 15):
            elapsed += delay
            self.cron_at(elapsed)
            self.assertEqual(self.record.dgii_state, "pending")
            self.assertEqual(
                self.record.dgii_answer_at, self.start + timedelta(minutes=elapsed)
            )
            self.assertIn("No encontrado", self.record.dgii_last_answer)
            self.assertIn(
                "Documento ficticio no localizado", self.record.dgii_last_answer
            )
            self.assertIn("No encontrado", self.bill.l10n_do_ecf_rcv_dgii_last_answer)
        self.cron_at(elapsed + 60)
        self.assertEqual(self.fake.count("received_status"), 4)
        self.assertEqual(self.record.dgii_state, "pending")
        self.assertEqual(self.record.dgii_check_count, 4)
        self.assertIn("No encontrado", self.record.dgii_last_answer)
        self.assertEqual(
            self.record.dgii_answer_at, self.start + timedelta(minutes=elapsed)
        )
        self.assertEqual(
            self.record.dgii_last_check_at, self.start + timedelta(minutes=elapsed + 60)
        )
        with self.assertRaisesRegex(UserError, "Waiting for DGII"):
            self.bill.action_post()

    def test_23b_rejected(self):
        """R49, R50: rejected: reason, activity for the responsible, no post."""
        self.fake.status_default = {"codigo": 2, "estado": "Rechazado"}
        self.cron_at(1)
        self.assertEqual(self.record.dgii_state, "rejected")
        reason = self.record.reason_ids.filtered(lambda r: r.code == "dgii_rejected")
        self.assertTrue(reason.is_open)
        self.assertIn(self.ana, self.bill.activity_ids.user_id)
        with self.assertRaises(UserError):
            self.bill.action_post()

    def test_23c_unconfirmed(self):
        """R32: no final answer within 10 days."""
        self.fake.status_default = {"codigo": 0}
        self.cron_at(1)
        self.record.sudo().dgii_next_check_at = self.start + timedelta(days=10)
        self.cron_at(10 * 24 * 60 + 1)
        self.assertEqual(self.record.dgii_state, "unconfirmed")
        self.assertIn(
            "dgii_unconfirmed",
            self.record.reason_ids.filtered("is_open").mapped("code"),
        )
        self.assertIn(self.ana, self.bill.activity_ids.user_id)
        # R32: one more check on request.
        self.fake.status_default = {"codigo": 1}
        self.record.action_check_dgii_status()
        self.assertEqual(self.record.dgii_state, "accepted")

    def test_23d_data_mismatch(self):
        """R31: DGII's total differs from the document's."""
        self.fake.status_default = {
            "codigo": 1,
            "estado": "Aceptado",
            "montoTotal": 3960,
            "fechaEmision": "10-11-2026",
            "codigoSeguridad": self.record.security_code,
        }
        self.cron_at(1)
        self.assertEqual(self.record.dgii_state, "accepted")
        reason = self.record.reason_ids.filtered(
            lambda r: r.code == "dgii_data_mismatch"
        )
        self.assertIn("3960", reason.message)
        self.assertNotIn("issue date", reason.message)
        self.assertEqual(self.record.dgii_total, "3960")

    def test_23j_recheck_keeps_one_mismatch_line(self):
        """R31, R60 (issue #99): re-checks that find the same differences keep
        one dgii_data_mismatch line; once cleared it stays cleared; a new
        difference opens one new line."""
        manager = self.env["res.users"].create(
            {
                "name": "Marta Ficticia",
                "login": "marta.ficticia",
                "company_id": self.company.id,
                "company_ids": [Command.set(self.company.ids)],
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("account.group_account_manager").id,
                            self.env.ref("base.group_user").id,
                        ]
                    )
                ],
            }
        )
        answer = {
            "codigo": 1,
            "estado": "Aceptado",
            "montoTotal": 3960,
            "fechaEmision": "10-11-2026",
            "codigoSeguridad": self.record.security_code,
        }
        self.fake.status_default = answer

        def mismatches():
            return self.record.reason_ids.filtered(
                lambda r: r.code == "dgii_data_mismatch"
            )

        for _check in range(3):
            self.record.action_check_dgii_status()
        self.assertEqual(self.record.dgii_state, "accepted")
        first = mismatches()
        self.assertEqual(len(first), 1, "Same differences: one line")
        self.assertTrue(first.is_open)
        self.assertIn("3960.00", first.message)

        self.record.with_user(manager)._clear_dgii_mismatch("Confirmed by phone")
        self.assertFalse(first.is_open)
        # The same differences, DGII writing the amount another way.
        self.fake.status_default = dict(answer, montoTotal="3960.00")
        for _check in range(2):
            self.record.action_check_dgii_status()
        self.assertEqual(mismatches(), first, "A cleared reason stays cleared")
        self.assertFalse(first.is_open)
        self.assertFalse(self.bill.l10n_do_ecf_rcv_needs_review)

        # A new difference opens one new line.
        self.fake.status_default = dict(answer, fechaEmision="11-11-2026")
        for _check in range(2):
            self.record.action_check_dgii_status()
        second = mismatches() - first
        self.assertEqual(len(second), 1)
        self.assertTrue(second.is_open)
        self.assertIn("issue date", second.message)
        self.assertFalse(first.is_open)
        self.assertTrue(self.bill.l10n_do_ecf_rcv_needs_review)

    def test_23e_conditional(self):
        """R30: "Aceptado Condicional" is conditionally accepted."""
        self.fake.status_default = {"codigo": 1, "estado": "Aceptado Condicional"}
        self.cron_at(1)
        self.assertEqual(self.record.dgii_state, "accepted_conditional")

    def test_23f_unknown_answer(self):
        """R30: anything else is retried like a transport failure."""
        self.fake.status_answers.extend([(200, {"codigo": 9}), (500, "")])
        self.cron_at(1)
        self.assertEqual(self.record.dgii_state, "pending")
        self.assertEqual(self.record.dgii_check_count, 1)
        self.cron_at(6)
        self.assertEqual(self.record.dgii_state, "pending")
        self.assertEqual(self.record.dgii_check_count, 2)

    def test_23g_security_code_encoding(self):
        """R30: codigoseguridad is percent-encoded as a query value."""
        self.record.sudo().security_code = "a+b/c="
        self.cron_at(1)
        query = self.fake.query_of("received_status")[0]
        self.assertIn("codigoseguridad=a%2Bb%2Fc%3D", query)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestDgiiCertification(ReceiverCommon):
    def test_23h_certification(self):
        """R32: in certification DGII publishes no status service."""
        self.company.l10n_do_ecf_environment = "certecf"
        record = self.bill_of(self.signed())
        self.assertEqual(record.dgii_state, "not_checkable")
        record.action_check_dgii_status()
        self.assertEqual(self.fake.count("received_status"), 0)
        self.assertEqual(record.environment, "certecf")
        self.assertTrue(record.bill_id.l10n_do_ecf_rcv_test_environment)
        self.assertEqual(fixtures.F31_ENCF, record.encf)
