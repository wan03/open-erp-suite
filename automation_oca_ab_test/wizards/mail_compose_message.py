# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models

from odoo.addons.automation_oca_mass_mailing.models.automation_record_step import (
    STEPS_BY_RES_ID_KEY,
)

from ..models.mail_render_mixin import LINK_TRACKER_VALUES_KEY


class MailComposeMessage(models.TransientModel):
    _inherit = "mail.compose.message"

    @api.model
    def _ab_variant_of_steps(self, record_steps):
        """The variant other than A that the participant steps send, or an
        empty recordset. The steps of one composer share their variant
        (R44: grouped rendering groups by step and variant)."""
        variants = record_steps.sudo().ab_variant_id.filtered(lambda v: v.code != "A")
        return variants[:1]

    @api.model_create_multi
    def create(self, vals_list):
        """R44: a composer of a variant's emails renders the variant's
        template."""
        Step = self.env["automation.record.step"]
        pairs = self.env.context.get(STEPS_BY_RES_ID_KEY)
        for vals in vals_list:
            if vals.get("composition_mode") != "mass_mail":
                continue
            if vals.get("automation_record_step_id"):
                record_steps = Step.browse(vals["automation_record_step_id"])
            elif pairs:
                record_steps = Step.browse([step_id for _res_id, step_id in pairs])
            else:
                continue
            variant = self._ab_variant_of_steps(record_steps)
            if variant:
                vals["template_id"] = variant.sudo().mail_template_id.id
        return super().create(vals_list)

    def _prepare_mail_values(self, res_ids):
        """R44: the traces and the tracked links of a variant's emails are
        the variant's step mailing's."""
        if self.composition_mode != "mass_mail" or self._is_mass_mailing():
            return super()._prepare_mail_values(res_ids)
        steps_by_res_id = self._get_automation_record_steps(res_ids)
        variants = {
            res_id: self._ab_variant_of_steps(record_step)
            for res_id, record_step in steps_by_res_id.items()
        }
        mailings = {
            res_id: variant.sudo().mailing_id
            for res_id, variant in variants.items()
            if variant
        }
        if not mailings:
            return super()._prepare_mail_values(res_ids)
        link_values = next(iter(mailings.values()))._get_link_tracker_values()
        composer = self.with_context(**{LINK_TRACKER_VALUES_KEY: link_values})
        mail_values_all = super(MailComposeMessage, composer)._prepare_mail_values(
            res_ids
        )
        for res_id, mailing in mailings.items():
            mail_values = mail_values_all.get(res_id) or {}
            for command in mail_values.get("mailing_trace_ids") or []:
                if len(command) == 3 and isinstance(command[2], dict):
                    command[2]["mass_mailing_id"] = mailing.id
        return mail_values_all
