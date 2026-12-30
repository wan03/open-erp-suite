# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class MailingMailing(models.Model):
    _inherit = "mailing.mailing"

    automation_variant_id = fields.Many2one(
        "automation.step.variant",
        string="A/B Test Version",
        index="btree_not_null",
        ondelete="set null",
        readonly=True,
        copy=False,
        help="Version of an A/B-tested automation step whose messages this "
        "mailing records.",
    )

    def _is_automation_step_mailing(self):
        return bool(self.automation_variant_id) or super()._is_automation_step_mailing()
