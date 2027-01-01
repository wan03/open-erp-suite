# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys of steps T1 and T2 (acceptance test F3; R77 with test E9's
payee), in Spanish."""

from odoo import Command
from odoo.tests import HttpCase, tagged
from odoo.tools import mute_logger

from .common import TERMINATION, D, DoTerminationData

T = D(2026, 9, 30)


@tagged("post_install", "-at_install")
class TestTours(DoTerminationData, HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls._setup_company()
        cls._setup_termination()
        cls.lucia = cls.env["res.partner"].create({"name": "Lucía Vidal Ejemplo"})
        # On a fresh database, the first web client request for Spanish reads the
        # translation files of every installed module, which can take longer than
        # the browser waits for the page. Read them here, once.
        Http = cls.env["ir.http"]
        Http._get_translations_for_webclient(
            Http._get_web_translations_modules(), "es_DO"
        )
        cls.officer.write({"tz": "America/Santo_Domingo"})
        readonly = cls.env.ref("account.group_account_readonly", False)
        if readonly:
            cls.officer.group_ids = [Command.link(readonly.id)]

    def test_f3_officer_records_a_termination(self):
        """F3 (R70, R71, R80): the officer creates Ana's record, reads what
        each reason pays, chooses "Desahucio ejercido por el empleador",
        confirms, and opens the draft settlement with net 507,530.72; the
        record keeps the officer as the one who chose."""
        self.start_tour(
            "/odoo", "l10n_do_payroll_termination_tour", login="nomina_oficial"
        )
        record = self.env[TERMINATION].search([("employee_id", "=", self.ana.id)])
        self.assertEqual(
            (record.reason, record.state, record.reason_user_id),
            ("desahucio_empleador", "confirmada", self.officer),
        )
        self.assertEqual(record.notice_days_given, 0)
        self.assertTrue(record.reason_date)
        self.assertEqual(record.settlement_id.state, "verify")
        self.assertEqual(record.settlement_id.date_to, T)

    def test_r77_officer_enters_the_payee(self):
        """R77, E9: the officer records Tomás's death, is stopped by T-E5, adds
        Lucía Vidal Ejemplo with 100 % and confirms."""
        # The journey provokes T-E5 on purpose; the server logs that user error.
        with mute_logger("odoo.http"):
            self.start_tour(
                "/odoo",
                "l10n_do_payroll_termination_payee_tour",
                login="nomina_oficial",
            )
        record = self.env[TERMINATION].search([("employee_id", "=", self.tomas.id)])
        self.assertEqual(
            (record.reason, record.art82_ordinal, record.state),
            ("art82", "2", "confirmada"),
        )
        self.assertEqual(record.payee_ids.partner_id, self.lucia)
        self.assertEqual(record.payee_ids.identification, "99900000219")
        self.assertEqual(record.payee_ids.share, 100.0)
