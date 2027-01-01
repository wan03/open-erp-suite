# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""The whole journey with every rental module, l10n_do_ecf and this module
installed (issue #285): a rental with a deposit, returned late and in two
parts with one item damaged; the late fees and the damage invoiced; the
deposit applied and the rest refunded. Every amount, every account and every
e-CF is checked."""

from odoo.tests import freeze_time, tagged

from .common import ENTRY, ID_DOC, ITEM, TOTALS, EcfRentalCommon, local

ITEM_TAGS = (
    "NumeroLinea",
    "IndicadorFacturacion",
    "IndicadorBienoServicio",
    "CantidadItem",
    "PrecioUnitarioItem",
    "MontoItem",
)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestJourney(EcfRentalCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # R26: the business gives the damage charge product its tax.
        cls._set_charge_product_tax("damage", cls.tax_18)
        cls.receivable = cls.constructora.with_company(
            cls.company
        ).property_account_receivable_id
        cls.tax_account = cls.tax_18.invoice_repartition_line_ids.filtered(
            lambda line: line.repartition_type == "tax"
        ).account_id
        cls.nobody = cls.env["res.partner"]

    def _pay(self, invoice, journal, at):
        with freeze_time(local(at)):
            wizard = (
                self.env["account.payment.register"]
                .with_context(active_model="account.move", active_ids=invoice.ids)
                .create({"journal_id": journal.id})
            )
            return wizard._create_payments()

    def _deposit_lines(self, deposit):
        return self.env["account.move.line"].search(
            [
                ("account_id", "=", self.deposit_account.id),
                ("rental_deposit_id", "=", deposit.id),
                ("parent_state", "=", "posted"),
            ]
        )

    def test_journey(self):
        """R10-R14, R19, R22, R25, R70-R75, R85-R102, R110, R120-R122: the
        journey of issue #285 on C-DO."""
        partner = self.constructora
        # -- The order: 2 GEN, 2027-03-01 -> 2027-03-03, ITBIS 18 % --------
        order = self._so_a(partner=partner)
        self.assertEqual(
            (order.amount_untaxed, order.amount_tax, order.amount_total),
            (9000.0, 1620.0, 10620.0),
        )
        deposit = order.rental_deposit_id
        self.assertEqual(deposit.state, "requested")
        self.assertEqual(deposit.amount_required, 10000.0)
        self.assertEqual(deposit.partner_id, partner)
        self.assertFalse(self._fiscal_moves(), "R121: a deposit asks for no e-CF")

        # -- The deposit received in "Caja" on 2027-02-28 (R91, R99) ---------
        receipt = self._register(deposit)
        self.assertEqual(receipt.amount, 10000.0)
        self.assertEqual(
            self._lines_by_account(receipt.move_id),
            {
                (receipt.outstanding_account_id.code, partner): (10000.0, 0.0),
                ("21059000", partner): (0.0, 10000.0),
            },
        )
        self.assertEqual(deposit.state, "paid")
        self.assertEqual(deposit.amount_held, 10000.0)
        self.assertTrue(receipt.rental_deposit_receipt_attachment_id)
        self.assertFalse(self._fiscal_moves(), "R121: receiving makes no e-CF")

        # -- The rent invoiced and paid at the handover (R122) ---------------
        with freeze_time(local("2027-03-01 08:00")):
            order_invoice = order._create_invoices()
            self._post(order_invoice)
        self.assertEqual(order_invoice.amount_total, 10620.0)
        self.assertFalse(order_invoice.invoice_line_ids.filtered("is_downpayment"))
        self.assertEqual(
            self._lines_by_account(order_invoice)[(self.tax_account.code, partner)],
            (0.0, 1620.0),
        )
        self._pay(order_invoice, self.bank, "2027-03-01 08:30")
        # "in_payment" until matched on a bank statement, when the payment
        # method uses an outstanding account.
        self.assertEqual(order_invoice.amount_residual, 0.0)
        self.assertIn(order_invoice.payment_state, ("paid", "in_payment"))
        self._deliver(order, "2027-03-01 09:00")
        rental = self._rental(order)
        self.assertEqual(rental.qty_delivered_rental, 2.0)

        # -- First part back on 2027-03-04 10:00, 16 h late (T4, T5) ---------
        first = self._return(order, "2027-03-04 10:00", good=1.0)
        self.assertEqual(len(first), 1)
        self.assertEqual(
            (first.amount, first.quantity, first.late_periods, first.state),
            (800.0, 1.0, 1.0, "draft"),
        )
        self.assertEqual(rental.return_status, "partial")
        self.assertEqual(rental.qty_pending, 1.0)

        # -- Second part on 2027-03-05 10:00, damaged, 40 h late (T15, T16) --
        before = order.rental_charge_ids
        wizard = self._return_wizard(order, "2027-03-05 10:00", user=self.user_sal)
        wizard.line_ids.write(
            {
                "qty_damaged": 1.0,
                "damage_amount": 3500.0,
                "damage_reason": "Panel de control roto",
            }
        )
        self.assertEqual(wizard.line_ids.late_fee_estimate, 1600.0)
        self._confirm_wizard(wizard, "2027-03-05 10:00")
        second = order.rental_charge_ids - before
        late = second.filtered(lambda c: c.kind == "late")
        damage = second.filtered(lambda c: c.kind == "damage")
        self.assertEqual(
            (late.amount, late.late_periods, late.late_cap_per_item),
            (1600.0, 2.0, 2250.0),
        )
        self.assertFalse(late.late_cap_applied)
        self.assertEqual(damage.amount, 3500.0)
        self.assertEqual(rental.qty_returned, 2.0)
        self.assertEqual(rental.qty_pending, 0.0)
        self.assertEqual(rental.return_status, "returned")
        self.assertFalse(rental.is_overdue)

        # -- The charges confirmed, invoiced and posted (R23, R25, R75) ------
        charges = first | second
        invoice = self._invoice_charges(charges, "2027-03-05 11:00")
        self.assertEqual(set(charges.mapped("state")), {"invoiced"})
        self.assertEqual(invoice.invoice_origin, order.name)
        self.assertFalse(invoice.invoice_line_ids.sale_line_ids)
        self.assertEqual(
            invoice.invoice_line_ids.sorted("id").mapped(
                lambda line: (line.price_unit, line.tax_ids, line.account_id.code)
            ),
            [
                (800.0, self.tax_18, "41090000"),
                (1600.0, self.tax_18, "41090000"),
                (3500.0, self.tax_18, "41090000"),
            ],
        )
        self.assertEqual(
            self._lines_by_account(invoice),
            {
                (self.receivable.code, partner): (6962.0, 0.0),
                ("41090000", partner): (0.0, 5900.0),
                (self.tax_account.code, partner): (0.0, 1062.0),
            },
        )
        # R3: the order's figures did not move.
        self.assertEqual(order.amount_total, 10620.0)
        self.assertEqual(order.invoice_ids, order_invoice)
        self.assertEqual(order.invoice_status, "invoiced")

        # -- The deposit settled on 2027-03-06 (R100-R102) -------------------
        wizard = self._settle_wizard(deposit, at="2027-03-06 10:00")
        self.assertEqual(wizard.amount_held, 10000.0)
        self.assertEqual(wizard.line_ids.move_id, invoice)
        self.assertEqual(wizard.line_ids.amount_apply, 6962.0)
        self.assertEqual(wizard.amount_refund, 3038.0)
        self.assertFalse(wizard.l10n_do_ecf_late_message)
        self.assertFalse(wizard.difference_message)
        wizard.journal_id = self.bank
        with freeze_time(local("2027-03-06 10:00")):
            wizard.action_confirm()
        apply_entry = deposit.move_ids.filtered(
            lambda m: m.rental_deposit_role == "apply"
        )
        self.assertEqual(apply_entry.journal_id, self.misc)
        self.assertEqual(
            self._lines_by_account(apply_entry),
            {
                ("21059000", partner): (6962.0, 0.0),
                (self.receivable.code, partner): (0.0, 6962.0),
            },
        )
        self.assertEqual(invoice.payment_state, "paid")
        refund = deposit.payment_ids.filtered(lambda p: p.payment_type == "outbound")
        self.assertEqual(refund.amount, 3038.0)
        self.assertEqual(refund.journal_id, self.bank)
        self.assertEqual(
            self._lines_by_account(refund.move_id),
            {
                ("21059000", partner): (3038.0, 0.0),
                (refund.outstanding_account_id.code, partner): (0.0, 3038.0),
            },
        )
        lines = self._deposit_lines(deposit)
        self.assertEqual(len(lines), 3)
        self.assertTrue(all(lines.mapped("reconciled")))
        self.assertAlmostEqual(sum(lines.mapped("balance")), 0.0)
        self.assertEqual(
            (
                deposit.state,
                deposit.amount_received,
                deposit.amount_applied,
                deposit.amount_refunded,
                deposit.amount_held,
            ),
            ("settled", 10000.0, 6962.0, 3038.0, 0.0),
        )
        self.assertTrue(deposit.settlement_attachment_id)

        # -- Every e-CF (R120-R122) ------------------------------------------
        self.assertEqual(self._fiscal_moves(), order_invoice | invoice)
        self.assertEqual(
            (order_invoice.l10n_do_ecf_encf, invoice.l10n_do_ecf_encf),
            ("E310000000001", "E310000000002"),
        )
        rent = self._ecf(order_invoice)
        self.assertEqual(
            self._items(rent, *ITEM_TAGS),
            [("1", "1", "2", "6.00", "1500.00", "9000.00")],
        )
        self.assertFalse(rent.findall(ENTRY), "R122: no Anticipo")
        self.assertXmlValues(
            rent,
            {
                f"{ID_DOC}/TipoeCF": "31",
                f"{ID_DOC}/eNCF": "E310000000001",
                "Encabezado/Comprador/RNCComprador": "199009002",
                f"{TOTALS}/MontoGravadoI1": "9000.00",
                f"{TOTALS}/TotalITBIS1": "1620.00",
                f"{TOTALS}/MontoTotal": "10620.00",
                f"{TOTALS}/MontoAvancePago": None,
            },
        )
        charged = self._ecf(invoice)
        self.assertEqual(
            self._items(charged, *ITEM_TAGS),
            [
                ("1", "1", "2", "1.00", "800.00", "800.00"),
                ("2", "1", "2", "1.00", "1600.00", "1600.00"),
                ("3", "1", "2", "1.00", "3500.00", "3500.00"),
            ],
        )
        self.assertEqual(
            [item.findtext("DescripcionItem") for item in charged.findall(ITEM)][:2],
            [
                "Late return charge — Generador eléctrico 5 kW: 1 item(s), 1 "
                "day(s) late (due 03/03/2027 18:00, returned 04/03/2027 10:00)",
                "Late return charge — Generador eléctrico 5 kW: 1 item(s), 2 "
                "day(s) late (due 03/03/2027 18:00, returned 05/03/2027 10:00)",
            ],
        )
        self.assertXmlValues(
            charged,
            {
                f"{ID_DOC}/TipoeCF": "31",
                f"{ID_DOC}/eNCF": "E310000000002",
                f"{TOTALS}/MontoGravadoI1": "5900.00",
                f"{TOTALS}/TotalITBIS1": "1062.00",
                f"{TOTALS}/MontoTotal": "6962.00",
            },
        )
        self.assertEqual(
            self.env["l10n_do_ecf.document"].search(
                [("company_id", "=", self.company.id)]
            ),
            (order_invoice | invoice).l10n_do_ecf_document_ids,
        )
        # The deposit account holds nothing more (RentalDepositCommon checks
        # it again after the test).
        self.assertAlmostEqual(
            sum(
                self.env["account.move.line"]
                .search(
                    [
                        ("account_id", "=", self.deposit_account.id),
                        ("parent_state", "=", "posted"),
                    ]
                )
                .mapped("balance")
            ),
            0.0,
        )
        # Nothing but the documents above was posted to the receivable.
        receivable_lines = self.env["account.move.line"].search(
            [
                ("account_id", "=", self.receivable.id),
                ("partner_id", "=", partner.id),
                ("parent_state", "=", "posted"),
            ]
        )
        self.assertTrue(all(receivable_lines.mapped("reconciled")))
        self.assertEqual(
            receivable_lines.move_id,
            order_invoice
            | invoice
            | apply_entry
            | self.env["account.payment"]
            .search([("partner_id", "=", partner.id), ("payment_type", "=", "inbound")])
            .filtered(lambda p: not p.rental_deposit_id)
            .move_id,
        )
