# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from datetime import timedelta

from odoo import models
from odoo.tools.misc import formatLang

from odoo.addons.l10n_do_ecf.const import CREDIT_NOTE_ITBIS_DAYS

# Context key, set while a settlement reverses the deposit invoice (R103.1):
# the credit note gets its own document type, and l10n_do_ecf leaves its ITBIS
# alone until the deposit module has set its total (R123, R124 here).
SETTLEMENT = "l10n_do_ecf_rental_settlement"


class RentalDeposit(models.Model):
    _inherit = "rental.deposit"

    def _l10n_do_ecf_rental_settled_invoice(self):
        """The deposit invoice the settlement credit note reverses (R103.1):
        the first posted one, as rental_deposit takes it."""
        self.ensure_one()
        return self.move_ids.filtered(
            lambda m: m.state == "posted" and m.rental_deposit_role == "invoice"
        ).sorted("id")[:1]

    def _l10n_do_ecf_rental_late_itbis(self, date):
        """R124: the ITBIS that the settlement credit note dated ``date`` will
        not return, with the deposit invoice it reverses; 0.0 when the
        invoice is an e-CF less than 31 days old or carries no ITBIS.

        The credit note's total is first set to the amount held, its taxes
        included, as rental_deposit does (R103.1); l10n_do_ecf then removes
        the ITBIS (its R124). The ITBIS removed is computed the same way."""
        self.ensure_one()
        invoice = self._l10n_do_ecf_rental_settled_invoice()
        if (
            self.tax_treatment != "fiscal_document"
            or not invoice
            or not date
            or not invoice.invoice_date
            or not invoice._l10n_do_ecf_is_required()
            or date - invoice.invoice_date <= timedelta(days=CREDIT_NOTE_ITBIS_DAYS)
        ):
            return 0.0, invoice
        line = invoice.invoice_line_ids.filtered(
            lambda line: line.display_type == "product"
        )[:1]
        taxes = line.tax_ids.flatten_taxes_hierarchy()
        removed = self.env["account.move"]._l10n_do_ecf_late_itbis_taxes(taxes)
        if not removed:
            return 0.0, invoice
        currency = self.currency_id
        held = self.amount_held
        # As rental_deposit's _rental_deposit_set_total: the price that makes
        # the total equal the amount held.
        rate = sum(
            tax.amount
            for tax in taxes
            if tax.amount_type == "percent" and not tax.price_include
        )
        price = currency.round(held / (1.0 + rate / 100.0))
        result = line.tax_ids.compute_all(
            price,
            currency=currency,
            quantity=1.0,
            product=line.product_id,
            partner=invoice.partner_id,
            is_refund=True,
        )
        itbis = sum(
            abs(tax["amount"]) for tax in result["taxes"] if tax["id"] in removed.ids
        )
        return currency.round(itbis), invoice

    def _rental_deposit_settlement_difference(self, date):
        # EXTENDS rental_deposit (R103.4, R124): after 30 days the credit note
        # of the deposit invoice does not return the ITBIS.
        difference = super()._rental_deposit_settlement_difference(date)
        itbis, _invoice = self._l10n_do_ecf_rental_late_itbis(date)
        return difference + itbis

    def _l10n_do_ecf_rental_late_message(self, date):
        """R124: the warning the settlement wizard shows before confirming."""
        self.ensure_one()
        itbis, invoice = self._l10n_do_ecf_rental_late_itbis(date)
        if not itbis:
            return False
        return self.env._(
            "The deposit invoice %(ncf)s is more than 30 days old: the credit "
            "note does not return the ITBIS (%(itbis)s). The difference is borne "
            "by the company (Reglamento 293-11, arts. 8 and 28).",
            ncf=invoice.l10n_do_ecf_encf or invoice.name,
            itbis=formatLang(self.env, itbis, currency_obj=self.currency_id),
        )

    def _rental_deposit_settle_fiscal(self, date, applications):
        # EXTENDS rental_deposit (R103, R124): the reversal keeps the ITBIS
        # until the credit note's total is set to the amount held.
        return super(
            RentalDeposit, self.with_context(**{SETTLEMENT: True})
        )._rental_deposit_settle_fiscal(date, applications)

    def _rental_deposit_prepare_credit_note(self, credit_note, date):
        # EXTENDS rental_deposit (R124): l10n_do_ecf's preparation of a credit
        # note dated more than 30 days after the deposit invoice, now that
        # its total is the amount held.
        credit_note = super()._rental_deposit_prepare_credit_note(credit_note, date)
        credit_note.with_context(
            **{SETTLEMENT: False}
        )._l10n_do_ecf_prepare_late_credit_note()
        return credit_note
