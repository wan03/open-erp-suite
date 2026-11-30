# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class MailMail(models.Model):
    _inherit = "mail.mail"

    def _postprocess_sent_message(
        self, success_pids, success_emails, failure_reason=False, failure_type=None
    ):
        """Update the traces of automation emails once they leave the queue
        (R30). Community does it only for emails that have a ``mailing_id``;
        automation emails keep it empty (R34)."""
        automation_mails = self.filtered(
            lambda mail: mail.automation_record_step_id and not mail.mailing_id
        )
        traces = automation_mails.sudo().mailing_trace_ids
        if failure_type:
            traces.set_failed(failure_type=failure_type)
        else:
            traces.set_sent()
        return super()._postprocess_sent_message(
            success_pids,
            success_emails,
            failure_reason=failure_reason,
            failure_type=failure_type,
        )
