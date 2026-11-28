# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, fields, models

SMS_TRIGGERS = ("sms_click", "sms_not_clicked", "sms_bounce")
# Triggers whose participant step waits for an event (no date at creation).
SMS_EVENT_TRIGGERS = ("sms_click", "sms_bounce")
STEP_MAILING_TYPES = {"mail": "mail", "sms": "sms"}


class AutomationConfigurationStep(models.Model):
    _inherit = "automation.configuration.step"

    step_type = fields.Selection(
        selection_add=[("sms", "SMS")], ondelete={"sms": "cascade"}
    )
    sms_template_id = fields.Many2one(
        "sms.template",
        string="SMS Template",
        domain="[('model', '=', model)]",
    )
    sms_allow_unsubscribe = fields.Boolean(
        string="Add an opt-out link",
        default=True,
        help="Append Community's opt-out link to each SMS of this step.",
    )
    mailing_id = fields.Many2one(
        "mailing.mailing",
        string="Step Mailing",
        readonly=True,
        copy=False,
        ondelete="set null",
        help="Mailing that holds the traces and statistics of this step's "
        "messages. It is never sent itself.",
    )
    # R36: the figures of section D for this step alone.
    mail_sent_count = fields.Integer(compute="_compute_mailing_figures")
    mail_opened_count = fields.Integer(compute="_compute_mailing_figures")
    mail_clicked_count = fields.Integer(compute="_compute_mailing_figures")
    mail_replied_count = fields.Integer(compute="_compute_mailing_figures")
    mail_bounced_count = fields.Integer(compute="_compute_mailing_figures")
    mail_opened_rate = fields.Float(compute="_compute_mailing_figures", digits=(16, 2))
    mail_clicked_rate = fields.Float(
        compute="_compute_mailing_figures", digits=(16, 2)
    )
    mail_replied_rate = fields.Float(
        compute="_compute_mailing_figures", digits=(16, 2)
    )
    mail_bounced_rate = fields.Float(
        compute="_compute_mailing_figures", digits=(16, 2)
    )
    sms_sent_count = fields.Integer(compute="_compute_mailing_figures")
    sms_clicked_count = fields.Integer(compute="_compute_mailing_figures")
    sms_bounced_count = fields.Integer(compute="_compute_mailing_figures")
    sms_clicked_rate = fields.Float(compute="_compute_mailing_figures", digits=(16, 2))
    sms_bounced_rate = fields.Float(compute="_compute_mailing_figures", digits=(16, 2))
    # R41: Community's lead count of the step mailing.
    mailing_crm_lead_count = fields.Integer(
        string="Leads (step mailing)", compute="_compute_mailing_crm_lead_count"
    )

    # ------------------------------------------------------------
    # Triggers and icons (R16 to R18)
    # ------------------------------------------------------------

    @api.model
    def _trigger_types(self):
        trigger_types = super()._trigger_types()
        trigger_types.update(
            {
                "sms_click": {
                    "name": self.env._("SMS link clicked"),
                    "allow_expiry": True,
                    "step_type": ["sms"],
                    "color": "text-success",
                    "icon": "fa fa-mobile",
                    "message_configuration": self.env._("After a click"),
                    "message": self.env._("No click yet"),
                },
                "sms_not_clicked": {
                    "name": self.env._("SMS link not clicked"),
                    "step_type": ["sms"],
                    "color": "text-danger",
                    "icon": "fa fa-mobile",
                    "message_configuration": self.env._("No click within"),
                    "message": False,
                },
                "sms_bounce": {
                    "name": self.env._("SMS undeliverable"),
                    "allow_expiry": True,
                    "step_type": ["sms"],
                    "color": "text-danger",
                    "icon": "fa fa-ban",
                    "message_configuration": self.env._("After a failed delivery"),
                    "message": self.env._("No delivery failure yet"),
                },
            }
        )
        return trigger_types

    @api.model
    def _step_icons(self):
        icons = super()._step_icons()
        icons["sms"] = "fa fa-commenting-o"
        return icons

    def _get_record_activity_scheduled_date(self, record, force=False):
        if not force and self.trigger_type in SMS_EVENT_TRIGGERS:
            return False
        return super()._get_record_activity_scheduled_date(record, force=force)

    def _drop_disallowed_expiry(self):
        """R18: ``sms_not_clicked`` allows no expiry, so it does not keep one."""
        self.filtered(
            lambda step: step.expiry
            and step.trigger_type in SMS_TRIGGERS
            and not step.allow_expiry
        ).write({"expiry": False})

    # ------------------------------------------------------------
    # Step mailings (R12, R13)
    # ------------------------------------------------------------

    def _prepare_step_mailing_values(self):
        self.ensure_one()
        configuration = self.configuration_id
        return {
            "name": self.name,
            "subject": self.name,
            "mailing_type": STEP_MAILING_TYPES[self.step_type],
            "mailing_model_id": configuration.model_id.id,
            "campaign_id": configuration.campaign_id.id,
            "mailing_domain": repr([("id", "=", 0)]),
            "state": "done",
            "kpi_mail_required": False,
            "automation_step_id": self.id,
            "automation_configuration_id": configuration.id,
        }

    def _create_step_mailings(self):
        """Create the step mailing of email and SMS steps that have none, as
        superuser: an automation manager needs no Email Marketing rights."""
        steps = self.filtered(
            lambda step: step.step_type in STEP_MAILING_TYPES and not step.mailing_id
        )
        if not steps:
            return
        mailings = (
            self.env["mailing.mailing"]
            .sudo()
            .with_context(tracking_disable=True, mail_create_nolog=True)
            .create([step._prepare_step_mailing_values() for step in steps])
        )
        for step, mailing in zip(steps, mailings, strict=True):
            step.sudo().mailing_id = mailing

    def _retire_step_mailings(self):
        """Delete each step mailing that has no trace. Archive and detach the
        others, so their traces stay in Community's reports."""
        mailings = self.sudo().mailing_id
        if not mailings:
            return
        self.sudo().mailing_id = False
        traced = self.env["mailing.trace"].sudo()._read_group(
            [("mass_mailing_id", "in", mailings.ids)], ["mass_mailing_id"]
        )
        traced = self.env["mailing.mailing"].sudo().browse(m.id for (m,) in traced)
        (mailings - traced).unlink()
        traced.write({"active": False, "automation_step_id": False})

    def _get_descendants(self):
        descendants = self.browse()
        children = self.child_ids
        while children:
            descendants |= children
            children = children.child_ids - descendants
        return descendants

    @api.model_create_multi
    def create(self, vals_list):
        steps = super().create(vals_list)
        steps._create_step_mailings()
        steps._drop_disallowed_expiry()
        return steps

    def write(self, vals):
        kind_changed = self.browse()
        if "step_type" in vals:
            kind_changed = self.filtered(lambda s: s.step_type != vals["step_type"])
        result = super().write(vals)
        if kind_changed:
            kind_changed._retire_step_mailings()
            kind_changed._create_step_mailings()
        if vals.get("name"):
            for step in self.filtered("mailing_id"):
                step.mailing_id.sudo().subject = step.name
        if vals.get("expiry") or "trigger_type" in vals:
            self._drop_disallowed_expiry()
        return result

    def unlink(self):
        # Child steps are removed by the database cascade, without unlink().
        (self | self._get_descendants())._retire_step_mailings()
        return super().unlink()

    # ------------------------------------------------------------
    # Figures (R36, R41)
    # ------------------------------------------------------------

    @api.depends("mailing_id")
    def _compute_mailing_figures(self):
        mailings_by_record = {step: step.sudo().mailing_id for step in self}
        figures = self.env["automation.configuration"]._get_mailing_figures(
            mailings_by_record
        )
        for step in self:
            step.update(figures[step])

    def _compute_total_graph_data(self):
        # automation_oca searches with the step's id, which a step being added
        # in the automation form does not have yet: Odoo would log a warning
        # for a NewId in a domain. Such a step has no participant step.
        new_steps = self.filtered(lambda step: not step._origin)
        new_steps.graph_done = 0
        new_steps.graph_error = 0
        return super(
            AutomationConfigurationStep, self - new_steps
        )._compute_total_graph_data()

    @api.depends("mailing_id")
    def _compute_mailing_crm_lead_count(self):
        for step in self:
            step.mailing_crm_lead_count = step.sudo().mailing_id.crm_lead_count

    # ------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------

    def action_open_step_mailing(self):
        """R15: open the step mailing's form, with Community's statistics."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "mailing.mailing",
            "res_id": self.mailing_id.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    def action_view_traces(self):
        """R36: Community's trace list for one figure of this step."""
        self.ensure_one()
        return self.env["automation.configuration"]._action_view_traces(
            self.sudo().mailing_id, self.env.context.get("automation_figure")
        )

    def action_view_mailing_leads(self):
        """R41: Community's leads of the step mailing (through its source)."""
        self.ensure_one()
        return self.sudo().mailing_id.action_redirect_to_leads_and_opportunities()

    # ------------------------------------------------------------
    # JSON export and import (R27)
    # ------------------------------------------------------------

    def _export_step(self, extra_data):
        data = super()._export_step(extra_data)
        if data is not None:
            data["sms_allow_unsubscribe"] = self.sms_allow_unsubscribe
            data["sms_template_id"] = self.configuration_id._get_external_xmlid(
                self.sms_template_id
            )
        return data

    def _export_sms_template_values(self, sms_template):
        return {
            "name": sms_template._fields["name"]._get_stored_translations(
                sms_template
            ),
            "body": sms_template._fields["body"]._get_stored_translations(
                sms_template
            ),
            "model_id": self.configuration_id._get_external_xmlid(
                sms_template.model_id
            ),
            "lang": sms_template.lang,
        }

