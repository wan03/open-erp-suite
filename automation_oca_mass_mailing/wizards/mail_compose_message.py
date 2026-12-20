# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from collections import defaultdict

from odoo import models

from ..models.automation_record_step import STEPS_BY_RES_ID_KEY
from ..models.mail_mail import SHORTEN_BLACKLIST


class MailComposeMessage(models.TransientModel):
    _inherit = "mail.compose.message"

    def _get_automation_record_steps(self, res_ids):
        """The participant step of each document of an automation composer:
        automation_oca's single ``automation_record_step_id``, or the pairs
        given in the context for a group of emails (R54).

        :return: dict {document id: participant step}, empty for other
          composers
        """
        Step = self.env["automation.record.step"]
        pairs = self.env.context.get(STEPS_BY_RES_ID_KEY)
        if pairs:
            steps = dict(pairs)
            return {res_id: Step.browse(steps[res_id]) for res_id in res_ids}
        if self.automation_record_step_id:
            return dict.fromkeys(res_ids, self.automation_record_step_id)
        return {}

    def _is_automation_composer(self):
        self.ensure_one()
        return self.composition_mode == "mass_mail" and bool(
            self.automation_record_step_id or self.env.context.get(STEPS_BY_RES_ID_KEY)
        )

    def _action_send_mail(self, auto_commit=False):
        """R47, R49: automation emails go to the outgoing queue, and nothing
        commits while a participant step runs. Community's composer would
        force-send a single-record email and, with auto-commit, commit after
        each one."""
        automation = self.filtered(lambda c: c._is_automation_composer())
        if not automation:
            return super()._action_send_mail(auto_commit=auto_commit)
        automation.force_send = False
        mails_sudo, messages = super()._action_send_mail(auto_commit=False)
        queued = mails_sudo.filtered(lambda mail: mail.state == "outgoing")
        if queued:
            self.env["automation.record.step"]._note_queued_mails(len(queued))
        return mails_sudo, messages

    def _prepare_mail_values(self, res_ids):
        """Give each automation email its participant step, its trace and
        UTM-tagged links.

        The trace values are Community's mass-mailing ones (R28, R29), on the
        step mailing. The email itself keeps ``mailing_id`` empty, so Community
        adds neither its own pixel nor its ``/m/`` link suffix: automation_oca
        adds its own at sending time (R34)."""
        mail_values_all = super()._prepare_mail_values(res_ids)
        if self.composition_mode != "mass_mail" or self._is_mass_mailing():
            return mail_values_all
        steps_by_res_id = self._get_automation_record_steps(res_ids)
        if not steps_by_res_id:
            return mail_values_all
        trace_values_all = self._prepare_mail_values_mailing_traces(mail_values_all)
        res_ids_by_mailing = defaultdict(list)
        for res_id, mail_values in mail_values_all.items():
            record_step = steps_by_res_id[res_id]
            # automation_oca sets it for its single-step composer only.
            mail_values["automation_record_step_id"] = record_step.id
            mailing = record_step.sudo().configuration_step_id.mailing_id
            if not mailing:
                continue
            res_ids_by_mailing[mailing].append(res_id)
            trace_values = trace_values_all.get(res_id)
            if trace_values:
                trace_values.update(
                    mass_mailing_id=mailing.id,
                    automation_record_step_id=record_step.id,
                )
                mail_values["mailing_trace_ids"] = [(0, 0, trace_values)]
        # R34: the links carry the step mailing's UTM values. One tracker
        # lookup for all the bodies of a step mailing.
        render_mixin = self.env["mail.render.mixin"].sudo()
        for mailing, mailing_res_ids in res_ids_by_mailing.items():
            bodies = render_mixin._shorten_links_together(
                [
                    mail_values_all[res_id].get("body_html")
                    for res_id in mailing_res_ids
                ],
                mailing._get_link_tracker_values(),
                blacklist=SHORTEN_BLACKLIST,
            )
            for res_id, body in zip(mailing_res_ids, bodies, strict=True):
                mail_values_all[res_id]["body_html"] = body
        return mail_values_all
