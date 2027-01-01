# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fictional data of the spec's acceptance tests (T0) for rental_deposit.

It extends the data of rental_return (company C1, products GEN and AND,
customer P1, users U-SAL, U-MGR and U-ACC, the legal settings of T0) with the
deposit account, the deposit rules of GEN and AND, and helpers.

After every test, the deposit account must agree with the deposits held: a
deposit is a liability until it is applied to a document, never income and
never a down payment.
"""

from odoo import Command, fields
from odoo.tests import freeze_time
from odoo.tools import float_compare

from odoo.addons.rental_return.tests.common import RentalReturnCommon, local


class RentalDepositCommon(RentalReturnCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        company = cls.company
        Account = cls.env["account.account"].with_company(company)
        cls.deposit_account = Account.create(
            {
                "code": "21059000",
                "name": "Depósitos de clientes en garantía",
                "account_type": "liability_current",
                "reconcile": True,
                "company_ids": [Command.link(company.id)],
            }
        )
        cls.difference_account = Account.create(
            {
                "code": "61099000",
                "name": "Diferencias en liquidación de depósitos",
                "account_type": "expense",
                "company_ids": [Command.link(company.id)],
            }
        )
        Journal = cls.env["account.journal"]
        cls.bank = Journal.search(
            [("company_id", "=", company.id), ("type", "=", "bank")], limit=1
        )
        cls.bank.name = "Banco"
        # T0: "Caja" (cash); the generic chart has no cash journal.
        cls.cash = Journal.create(
            {"name": "Caja", "code": "CAJA", "type": "cash", "company_id": company.id}
        )
        cls.misc = Journal.search(
            [("company_id", "=", company.id), ("type", "=", "general")],
            order="sequence, id",
            limit=1,
        )
        company.write(
            {
                "rental_deposit_account_id": cls.deposit_account.id,
                "rental_deposit_difference_account_id": cls.difference_account.id,
                "rental_deposit_due_default": "before_pickup",
            }
        )
        # T0: deposit rules: GEN fixed 5,000.00; AND 20 % of the rental
        cls._set_deposit_rule(cls.gen, "fixed", 5000.0)
        cls._set_deposit_rule(cls.scaffold, "percent_rental", 20.0)

    def setUp(self):
        super().setUp()
        self.addCleanup(self._assert_deposit_account_agrees)

    @classmethod
    def _set_deposit_rule(cls, product, kind, value, company=None):
        product.product_tmpl_id.with_company(company or cls.company).write(
            {"rental_deposit_type": kind, "rental_deposit_value": value}
        )

    # ------------------------------------------------------------------
    # The invariant
    # ------------------------------------------------------------------

    def _deposit_account_balance(
        self, deposit=None, company=None, company_currency=False
    ):
        """What the deposit account holds: for ``deposit``, in its currency
        (R107) unless ``company_currency``; for the whole account, in the
        company's currency."""
        company = company or self.company
        domain = [
            ("account_id", "=", company.rental_deposit_account_id.id),
            ("parent_state", "=", "posted"),
            ("company_id", "=", company.id),
        ]
        if deposit:
            domain.append(("rental_deposit_id", "=", deposit.id))
        lines = self.env["account.move.line"].sudo().search(domain)
        if (
            deposit
            and not company_currency
            and deposit.currency_id != company.currency_id
        ):
            return -sum(lines.mapped("amount_currency"))
        return -sum(lines.mapped("balance"))

    def _expected_on_account(self, deposit):
        """What the deposit account must hold for ``deposit``: the amount
        held; under "fiscal document", the deposit invoices are on the
        account from their posting, so their unpaid part counts too. Only
        the untaxed share of a deposit invoice is on the account, its taxes
        being on the tax account, so that share of the paid part, the
        amount held, counts too."""
        if deposit.tax_treatment != "fiscal_document":
            return deposit.amount_held
        account = deposit.company_id.rental_deposit_account_id
        field = (
            "balance"
            if deposit.currency_id == deposit.company_id.currency_id
            else "amount_currency"
        )
        total = 0.0
        invoiced = untaxed = 0.0
        for move in deposit.move_ids.filtered(lambda m: m.state == "posted"):
            on_account = -sum(
                move.line_ids.filtered(lambda line: line.account_id == account).mapped(
                    field
                )
            )
            if move.rental_deposit_role in ("invoice", "decrease"):
                # The paid part is held (and counted in amount_held below)
                share = (
                    move.amount_residual / move.amount_total if move.amount_total else 0
                )
                sign = 1 if move.rental_deposit_role == "invoice" else -1
                total += sign * abs(on_account) * share
            if move.rental_deposit_role == "invoice":
                invoiced += move.amount_total
                untaxed += abs(on_account)
        held_share = untaxed / invoiced if invoiced else 1.0
        return total + deposit.amount_held * held_share

    def _assert_deposit_account_agrees(self):
        """After every test: the deposit account agrees with the deposits
        held, deposit by deposit, and holds nothing that is not a deposit."""
        self.env.flush_all()
        for company in self.env["res.company"].sudo().search([]):
            account = company.rental_deposit_account_id
            if not account:
                continue
            deposits = (
                self.env["rental.deposit"]
                .sudo()
                .search([("company_id", "=", company.id)])
            )
            for deposit in deposits:
                deposit.invalidate_recordset()
                self.assertEqual(
                    float_compare(
                        self._deposit_account_balance(deposit, company),
                        self._expected_on_account(deposit),
                        precision_digits=2,
                    ),
                    0,
                    f"Deposit account and {deposit.name} disagree",
                )
                self.assertGreaterEqual(deposit.amount_held, 0.0)
            # In the company's currency: a deposit in another currency
            # counts at its booked value while something is expected on the
            # account for it, and nets to zero, exchange differences
            # included, once nothing is.
            expected = sum(
                self._expected_on_account(d)
                for d in deposits
                if d.currency_id == company.currency_id
            ) + sum(
                self._deposit_account_balance(d, company, company_currency=True)
                for d in deposits
                if d.currency_id != company.currency_id
                and float_compare(self._expected_on_account(d), 0.0, 2)
            )
            self.assertEqual(
                float_compare(
                    self._deposit_account_balance(company=company),
                    expected,
                    precision_digits=2,
                ),
                0,
                f"The deposit account of {company.name} holds something else",
            )

    # ------------------------------------------------------------------
    # Orders
    # ------------------------------------------------------------------

    def _quotation(
        self,
        service=None,
        rental_qty=2,
        start="2027-03-01",
        end="2027-03-03",
        at="2027-02-25 10:00",
        partner=None,
        extra_lines=None,
        user=None,
        **vals,
    ):
        """A rental quotation, as RA's order SO-A by default."""
        service = service or self.s_gen
        days = (fields.Date.to_date(end) - fields.Date.to_date(start)).days + 1
        env = self.env(user=user) if user else self.env
        with freeze_time(local(at)):
            return (
                env["sale.order"]
                .with_context(
                    default_type_id=self.env.ref("rental_base.rental_sale_type").id
                )
                .create(
                    {
                        "partner_id": (partner or self.customer).id,
                        "company_id": self.company.id,
                        "warehouse_id": self.warehouse.id,
                        "type_id": self.env.ref("rental_base.rental_sale_type").id,
                        "user_id": self.user_sal.id,
                        "order_line": [
                            Command.create(
                                {
                                    "product_id": service.id,
                                    "rental": True,
                                    "rental_type": "new_rental",
                                    "rental_qty": rental_qty,
                                    "start_date": start,
                                    "end_date": end,
                                    "product_uom_qty": rental_qty * days,
                                }
                            )
                        ]
                        + (extra_lines or []),
                        **vals,
                    }
                )
            )

    def _confirm(self, order, at="2027-02-25 10:00", user=None):
        with freeze_time(local(at)):
            (order.with_user(user) if user else order).action_confirm()
        return order

    def _so_a(self, **kwargs):
        """SO-A, confirmed on 2027-02-25: deposit 10,000.00 requested."""
        return self._confirm(self._quotation(**kwargs))

    def _register(
        self, deposit, amount=None, journal=None, at="2027-02-28 10:00", user=None
    ):
        """U-MGR registers ``amount`` in "Caja" (T20)."""
        user = user or self.user_mgr
        journal = journal or self.cash
        with freeze_time(local(at)):
            wizard = (
                self.env["rental.deposit.register.wizard"]
                .with_user(user)
                .create({"deposit_id": deposit.id})
            )
            wizard.journal_id = journal
            if amount is not None:
                wizard.amount = amount
            wizard.action_confirm()
        return deposit.payment_ids.sorted("id")[-1:]

    def _return_all(self, order, at="2027-03-03 17:00"):
        """Every item back in good condition through the wizard."""
        wizard = self._return_wizard(order, at, user=self.user_sal)
        for line in wizard.line_ids:
            line.qty_good = line.qty_pending
        self._confirm_wizard(wizard, at)

    def _charge_invoice(self, order, amount=1600.0, at="2027-03-04 11:00"):
        """A charge of ``amount``, confirmed, invoiced and posted (T21)."""
        rental = self._rental(order)[:1]
        with freeze_time(local(at)):
            charge = (
                self.env["rental.charge"]
                .with_user(self.user_mgr)
                ._rental_create_charge(
                    rental, "other", 1, amount, "Cargo por devolución tardía"
                )
            )
            charge.action_confirm()
            charge.action_invoice()
            invoice = charge.invoice_line_id.move_id
            invoice.action_post()
        return charge, invoice

    def _settle_wizard(self, deposit, at="2027-03-05 10:00", user=None):
        user = user or self.user_mgr
        with freeze_time(local(at)):
            return (
                self.env["rental.deposit.settle.wizard"]
                .with_user(user)
                .create({"deposit_id": deposit.id})
            )

    def _settle(self, deposit, at="2027-03-05 10:00", journal=None, user=None):
        wizard = self._settle_wizard(deposit, at, user=user)
        if journal:
            wizard.journal_id = journal
        with freeze_time(local(at)):
            wizard.action_confirm()
        return wizard
