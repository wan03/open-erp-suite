# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models

# Local links Community never shortens in mailings either.
SHORTEN_BLACKLIST = ["/unsubscribe_from_list", "/view", "/cards"]


class MailComposeMessage(models.TransientModel):
    _inherit = "mail.compose.message"

    def _prepare_mail_values(self, res_ids):
        """Give each automation email its trace and UTM-tagged links.

        The trace values are Community's mass-mailing ones (R28, R29), on the
        step mailing. The email itself keeps ``mailing_id`` empty, so Community
        adds neither its own pixel nor its ``/m/`` link suffix: automation_oca
        adds its own at sending time (R34)."""
        mail_values_all = super()._prepare_mail_values(res_ids)
        record_step = self.automation_record_step_id
        if (
            not record_step
            or self.composition_mode != "mass_mail"
            or self._is_mass_mailing()
        ):
            return mail_values_all
        mailing = record_step.sudo().configuration_step_id.mailing_id
        if not mailing:
            return mail_values_all
        tracker_values = mailing._get_link_tracker_values()
        render_mixin = self.env["mail.render.mixin"].sudo()
        trace_values_all = self._prepare_mail_values_mailing_traces(mail_values_all)
        for res_id, mail_values in mail_values_all.items():
            if mail_values.get("body_html"):
                mail_values["body_html"] = render_mixin._shorten_links(
                    mail_values["body_html"],
                    tracker_values,
                    blacklist=SHORTEN_BLACKLIST,
                )
            trace_values = trace_values_all.get(res_id)
            if trace_values:
                trace_values.update(
                    mass_mailing_id=mailing.id,
                    automation_record_step_id=record_step.id,
                )
                mail_values["mailing_trace_ids"] = [(0, 0, trace_values)]
        return mail_values_all
