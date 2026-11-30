# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

# Context key set by the Email Marketing and SMS Marketing menu actions: their
# list, kanban and calendar views leave out step mailings (R15).
HIDE_STEP_MAILINGS_KEY = "automation_hide_step_mailings"


class MailingMailing(models.Model):
    _inherit = "mailing.mailing"

    automation_step_id = fields.Many2one(
        "automation.configuration.step",
        index="btree_not_null",
        ondelete="set null",
        readonly=True,
        copy=False,
        help="Step of an automation whose messages this mailing records.",
    )
    automation_configuration_id = fields.Many2one(
        "automation.configuration",
        string="Automation",
        index="btree_not_null",
        ondelete="set null",
        readonly=True,
        copy=False,
        help="Automation whose messages this mailing records. It stays set when "
        "the mailing is archived and detached from its step, so the automation "
        "keeps counting its traces.",
    )

    def _is_automation_step_mailing(self):
        return bool(self.automation_configuration_id or self.automation_step_id)

    # ------------------------------------------------------------
    # R15: hidden from the default mailing views
    # ------------------------------------------------------------

    @api.model
    def _search(self, domain, *args, **kwargs):
        if self.env.context.get(HIDE_STEP_MAILINGS_KEY):
            domain = Domain(domain)
            mentioned = any(
                condition.field_expr.split(".")[0]
                in ("automation_configuration_id", "automation_step_id")
                for condition in domain.iter_conditions()
            )
            if not mentioned:
                domain &= Domain("automation_configuration_id", "=", False)
        return super()._search(domain, *args, **kwargs)

    # ------------------------------------------------------------
    # R44: unsubscribing blocklists the address
    # ------------------------------------------------------------

    def _compute_mailing_on_mailing_list(self):
        """A step mailing has no contact list to opt out of, whatever the
        automation's model: Community's unsubscribe pages then blocklist the
        address, as for a mailing on documents."""
        result = super()._compute_mailing_on_mailing_list()
        self.filtered(
            lambda m: m._is_automation_step_mailing()
        ).mailing_on_mailing_list = False
        return result

    # ------------------------------------------------------------
    # R14: Community never sends a step mailing
    # ------------------------------------------------------------

    def write(self, vals):
        locked_keys = ("state" in vals and vals["state"] != "done") or vals.get(
            "kpi_mail_required"
        )
        if not locked_keys:
            return super().write(vals)
        step_mailings = self.filtered(lambda m: m._is_automation_step_mailing())
        if not step_mailings:
            return super().write(vals)
        step_vals = dict(vals)
        if step_vals.get("state", "done") != "done":
            del step_vals["state"]
        if "kpi_mail_required" in step_vals:
            step_vals["kpi_mail_required"] = False
        others = self - step_mailings
        if others:
            super(MailingMailing, others).write(vals)
        if step_vals:
            super(MailingMailing, step_mailings).write(step_vals)
        return True

    def _check_not_automation_step_mailing(self):
        if any(mailing._is_automation_step_mailing() for mailing in self):
            raise UserError(
                self.env._(
                    "This mailing belongs to an automation step. It only records "
                    "the messages of that step: send them from the automation."
                )
            )

    def action_put_in_queue(self):
        self._check_not_automation_step_mailing()
        return super().action_put_in_queue()

    def action_launch(self):
        self._check_not_automation_step_mailing()
        return super().action_launch()

    def action_schedule(self):
        self._check_not_automation_step_mailing()
        return super().action_schedule()

    def action_test(self):
        self._check_not_automation_step_mailing()
        return super().action_test()

    def action_retry_failed(self):
        self._check_not_automation_step_mailing()
        return super().action_retry_failed()

    def action_duplicate(self):
        self._check_not_automation_step_mailing()
        return super().action_duplicate()

    def action_send_mail(self, res_ids=None):
        self._check_not_automation_step_mailing()
        return super().action_send_mail(res_ids=res_ids)

    def action_send_sms(self, res_ids=None):
        self._check_not_automation_step_mailing()
        return super().action_send_sms(res_ids=res_ids)

    # ------------------------------------------------------------
    # R21: the "already sent by this mailing" list does not apply
    # ------------------------------------------------------------

    def _get_seen_list_sms(self):
        """Automation SMS are deduplicated by the automation (its unicity
        field), not by the step mailing: a retried participant step and a
        second document with the same number both get their SMS."""
        if self._is_automation_step_mailing():
            return [], []
        return super()._get_seen_list_sms()
