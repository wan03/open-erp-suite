from odoo import models


class AccountJournal(models.Model):
    _inherit = "account.journal"

    def create_document_from_attachment(self, attachment_ids):
        # EXTENDS account (R12.1): Community's answer, with the read bills, when
        # no reading of the upload is queued, refused or failed; otherwise the
        # list of the upload's readings.
        holder = {}
        action = super(
            AccountJournal, self.with_context(l10n_do_bill_holder=holder)
        ).create_document_from_attachment(attachment_ids)
        readings = holder.get("readings")
        if not readings:
            return action
        return self.env["l10n_do_bill.reading"]._l10n_do_bill_entry_result(
            readings, action
        )
