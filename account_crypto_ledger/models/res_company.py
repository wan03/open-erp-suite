# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import Command, models


class ResCompany(models.Model):
    _inherit = "res.company"

    def _crypto_tz(self):
        """The company's time zone: its partner's, else UTC (R23)."""
        self.ensure_one()
        return self.partner_id.tz or "UTC"

    def _crypto_default_journal(self):
        """The general journal "Criptoactivos" (CRIP) of R15."""
        self.ensure_one()
        Journal = self.env["account.journal"].sudo()
        journal = Journal.search(
            [
                ("company_id", "=", self.id),
                ("code", "=", "CRIP"),
                ("type", "=", "general"),
            ],
            limit=1,
        )
        return journal or Journal.create(
            {
                "name": self.env._("Crypto assets"),
                "code": "CRIP",
                "type": "general",
                "company_id": self.id,
            }
        )

    def _crypto_outstanding_accounts(self):
        """Community's default outstanding receipts and payments accounts
        of the company (R38)."""
        self.ensure_one()
        chart = self.env["account.chart.template"].with_company(self)
        receipts = chart.ref(
            "account_journal_payment_debit_account_id", raise_if_not_found=False
        )
        payments = chart.ref(
            "account_journal_payment_credit_account_id", raise_if_not_found=False
        )
        Account = self.env["account.account"]
        return receipts or Account, payments or Account

    def _crypto_payment_journal(self):
        """The journal "Pagos con criptoactivos" (CRPG) of R38: a bank
        journal with no bank account whose manual payment methods use the
        company's outstanding receipt and payment accounts."""
        self.ensure_one()
        Journal = self.env["account.journal"].sudo()
        journal = Journal.search(
            [
                ("company_id", "=", self.id),
                ("code", "=", "CRPG"),
                ("type", "=", "bank"),
            ],
            limit=1,
        )
        if journal:
            return journal
        journal = Journal.create(
            {
                "name": self.env._("Crypto payments"),
                "code": "CRPG",
                "type": "bank",
                "company_id": self.id,
            }
        )
        manual_in = self.env.ref("account.account_payment_method_manual_in")
        manual_out = self.env.ref("account.account_payment_method_manual_out")
        inbound = journal.inbound_payment_method_line_ids.filtered(
            lambda line: line.payment_method_id == manual_in
        )
        outbound = journal.outbound_payment_method_line_ids.filtered(
            lambda line: line.payment_method_id == manual_out
        )
        receipts, payments = self._crypto_outstanding_accounts()
        values = {}
        if inbound:
            inbound.payment_account_id = receipts
        else:
            values["inbound_payment_method_line_ids"] = [
                Command.create(
                    {
                        "payment_method_id": manual_in.id,
                        "payment_account_id": receipts.id,
                    }
                )
            ]
        if outbound:
            outbound.payment_account_id = payments
        else:
            values["outbound_payment_method_line_ids"] = [
                Command.create(
                    {
                        "payment_method_id": manual_out.id,
                        "payment_account_id": payments.id,
                    }
                )
            ]
        if values:
            journal.write(values)
        return journal
