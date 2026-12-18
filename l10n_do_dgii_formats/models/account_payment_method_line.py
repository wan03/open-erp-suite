from odoo import api, models

# The chart-template records of the accounts Community books a payment on when its
# method line names none (account.payment._get_outstanding_account).
OUTSTANDING_ACCOUNT_XMLIDS = {
    "inbound": "account_journal_payment_debit_account_id",
    "outbound": "account_journal_payment_credit_account_id",
}


class AccountPaymentMethodLine(models.Model):
    _inherit = "account.payment.method.line"

    @api.model_create_multi
    def create(self, vals_list):
        lines = super().create(vals_list)
        lines._l10n_do_dgii_set_outstanding_account()
        return lines

    def _l10n_do_dgii_needs_outstanding_account(self):
        """Issue #163. R36 dates a payment through its reconciliation with the
        document, so a payment of a Dominican company must be booked when it is
        made. Community books every payment, on the company's outstanding account
        when the method line names none, until a module makes
        `account.move._get_invoice_in_payment_state()` return "in_payment" (OCA's
        account_payment_batch_oca does). From then on a payment whose method line
        names no outstanding account gets no journal entry until a bank statement
        line is matched with it, and its bills lose 606 field 7 and their
        withholdings.

        Lines of OCA payment orders (`payment_order_ok`, a field of
        account_payment_batch_oca, read only when it exists) are left alone: for
        them, leaving the account empty is how a company chooses to book the
        order's payments when the bank statement shows them."""
        self.ensure_one()
        journal = self.journal_id
        return bool(
            not self.payment_account_id
            and journal.type in ("bank", "cash")
            and journal.company_id.chart_template == "do"
            and self.payment_type in OUTSTANDING_ACCOUNT_XMLIDS
            and not ("payment_order_ok" in self._fields and self.payment_order_ok)
        )

    def _l10n_do_dgii_set_outstanding_account(self):
        """Name the company's Outstanding Receipts (inbound) or Outstanding
        Payments (outbound) account on the lines that need one. A line keeps the
        account it has; a company may clear it afterwards."""
        chart = self.env["account.chart.template"]
        for line in self:
            if not line._l10n_do_dgii_needs_outstanding_account():
                continue
            company = line.journal_id.company_id
            xmlid = OUTSTANDING_ACCOUNT_XMLIDS[line.payment_type]
            # Branches use their root company's accounts, as in
            # account.chart.template.ref().
            account = self.env.ref(
                chart.company_xmlid(xmlid, company), raise_if_not_found=False
            ) or self.env.ref(
                chart.company_xmlid(xmlid, company.root_id), raise_if_not_found=False
            )
            if account:
                line.payment_account_id = account
