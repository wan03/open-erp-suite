from odoo import models


class AccountJournal(models.Model):
    _inherit = "account.journal"

    def create_document_from_attachment(self, attachment_ids):
        # EXTENDS account (R13): Community's answer when every e-CF of the
        # upload was imported and no file needs attention; otherwise the batch,
        # which lists every file with its result.
        holder = {}
        action = super(
            AccountJournal, self.with_context(l10n_do_ecf_imp_holder=holder)
        ).create_document_from_attachment(attachment_ids)
        batch = holder.get("batch")
        if not batch:
            return action
        if not batch._l10n_do_ecf_imp_upload_ok():
            return batch.action_open()
        community = self.env["account.move"].browse(
            [
                move_id
                for term in action.get("domain") or []
                if isinstance(term, (list, tuple)) and term[0] == "id"
                for move_id in term[2]
            ]
        )
        invoices = community | batch._l10n_do_ecf_imp_bills()
        action = dict(action, domain=[("id", "in", invoices.ids)])
        action.pop("res_id", None)
        if len(invoices) == 1:
            action.update(
                views=[[False, "form"]], view_mode="form", res_id=invoices.id
            )
        else:
            action.update(
                views=[[False, "list"], [False, "kanban"], [False, "form"]],
                view_mode="list, kanban, form",
            )
        return action
