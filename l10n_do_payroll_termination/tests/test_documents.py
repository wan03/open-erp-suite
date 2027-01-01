# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""R81 (the settlement document, acceptance test E16), R83 (the settlement's
posting, acceptance test E17) and R77 (the payees' net pay in the posting) of
specs/l10n_do_payroll_statutory_pay.md."""

from odoo.exceptions import UserError
from odoo.tests import tagged

from odoo.addons.l10n_do_payroll.tests.common import D

from .settlement import DoSettlementCase

T = D(2026, 9, 30)
REPORT = "l10n_do_payroll_termination.report_liquidacion"


@tagged("post_install", "-at_install")
class TestDocuments(DoSettlementCase):
    def ana_record(self):
        self.history_for(self.ana, T)
        record = self.record(self.ana, T, "desahucio_empleador", user=self.officer)
        record.with_user(self.officer).action_confirm()
        return record

    def render(self, record, user=None):
        """The settlement document as HTML, in Spanish, as the PDF is made
        from it."""
        Report = self.env["ir.actions.report"].with_context(lang="es_DO")
        html = Report.with_user(user or self.officer)._render_qweb_html(
            REPORT, record.ids
        )[0]
        return html.decode() if isinstance(html, bytes) else html

    def test_e16_settlement_document(self):
        """E16 (R81): Ana's settlement document shows the average daily wage
        with six decimals, the notice with its article, the severance's
        article and the person who chose the reason."""
        record = self.ana_record()
        html = self.render(record)
        for text in (
            "Liquidación de prestaciones laborales",
            "Ana Ficticia Pérez",
            "30/09/2026",
            "Desahucio",
            "Oficial de nómina",
            "2,517.834662",
            "70,499.37",
            "322,282.84",
            "CT art. 76",
            "CT art. 80",
            "507,530.72",
        ):
            with self.subTest(text=text):
                self.assertIn(text, html)

    def test_r81_no_settlement_yet(self):
        """R81: a record without a settlement has no settlement document."""
        record = self.record(self.ana, T, "desahucio_empleador")
        with self.assertRaises(UserError):
            self.render(record)

    def test_e17_settlement_posting(self):
        """E17 (R83, R12): Ana's confirmed settlement debits 61011100 with
        the notice and severance, 61010200 with the Christmas salary and
        61010400 with the vacation not taken, posts the salary and the
        withholdings of 12,912.00 as any payslip does, and credits 21010600
        with the net pay for Ana."""
        settlement = self.settle(self.ana_record().settlement_id)
        lines = settlement.move_id.line_ids

        def debit(code):
            return round(
                sum(
                    lines.filtered(lambda x: x.account_id.code == code).mapped(
                        "debit"
                    )
                ),
                2,
            )

        def credit(*codes):
            return round(
                sum(
                    lines.filtered(lambda x: x.account_id.code in codes).mapped(
                        "credit"
                    )
                ),
                2,
            )

        # The salary and the withholdings post as the regular payslip's do.
        self.assertEqual(debit("61010100"), 60000.00)
        self.assertEqual(credit("21030402"), 2512.88)
        self.assertEqual(credit("21030403"), 2372.36)
        self.assertEqual(credit("21030401"), 8026.76)
        self.assertEqual(debit("61011100"), 392782.21)
        self.assertEqual(debit("61010200"), 45000.00)
        self.assertEqual(debit("61010400"), 22660.51)
        net = lines.filtered(lambda x: x.account_id.code == "21010600")
        self.assertEqual(round(sum(net.mapped("credit")), 2), 507530.72)
        self.assertEqual(net.partner_id, self.ana.work_contact_id)

    def test_r77_payee_posting(self):
        """R77 (E9): the net pay of a settlement with payees is owed to them,
        in their shares."""
        self.history_for(self.ramon, D(2026, 5, 31))
        lucia = self.env["res.partner"].create({"name": "Lucía Vidal Ejemplo"})
        pedro = self.env["res.partner"].create({"name": "Pedro Vidal Ejemplo"})
        record = self.record(self.ramon, D(2026, 5, 31), "art82", art82_ordinal="2")
        for partner, identification, share in (
            (lucia, "99900000219", 60.0),
            (pedro, "99900000227", 40.0),
        ):
            record.payee_ids.create(
                {
                    "termination_id": record.id,
                    "partner_id": partner.id,
                    "identification": identification,
                    "basis": "designado",
                    "share": share,
                }
            )
        record.with_user(self.officer).action_confirm()
        settlement = self.settle(record.settlement_id)
        net = settlement.line_ids.filtered(lambda x: x.code == "DO_NETO").total
        lines = settlement.move_id.line_ids.filtered(
            lambda x: x.account_id.code == "21010600"
        )
        self.assertEqual(lines.partner_id, lucia | pedro)
        owed = {line.partner_id: line.credit for line in lines}
        self.assertEqual(round(sum(owed.values()), 2), round(net, 2))
        self.assertAlmostEqual(owed[lucia], round(net * 0.6, 2), delta=0.01)
        self.assertNotIn(self.ramon.work_contact_id, lines.partner_id)
