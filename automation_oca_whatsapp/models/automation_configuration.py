# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain

from odoo.addons.automation_oca_mass_mailing.models.automation_configuration import (
    _rate,
)

# R95: each WhatsApp figure is a condition on the traces of step mailings.
WHATSAPP_TRACES = [("trace_type", "=", "whatsapp")]
WHATSAPP_FIGURES = {
    "whatsapp_sent": WHATSAPP_TRACES + [("sent_datetime", "!=", False)],
    "whatsapp_delivered": WHATSAPP_TRACES
    + [("trace_status", "in", ["sent", "open", "reply"])],
    "whatsapp_read": WHATSAPP_TRACES + [("trace_status", "in", ["open", "reply"])],
    "whatsapp_replied": WHATSAPP_TRACES + [("trace_status", "=", "reply")],
    "whatsapp_failed": WHATSAPP_TRACES + [("trace_status", "in", ["error", "bounce"])],
    "whatsapp_blocked": WHATSAPP_TRACES + [("trace_status", "=", "cancel")],
}


class AutomationConfiguration(models.Model):
    _inherit = "automation.configuration"

    whatsapp_used = fields.Boolean(
        string="Has WhatsApp steps", compute="_compute_whatsapp_used"
    )
    # R95
    whatsapp_sent_count = fields.Integer(
        string="WhatsApp sent", compute="_compute_whatsapp_figures"
    )
    whatsapp_delivered_count = fields.Integer(
        string="WhatsApp delivered", compute="_compute_whatsapp_figures"
    )
    whatsapp_read_count = fields.Integer(
        string="WhatsApp read", compute="_compute_whatsapp_figures"
    )
    whatsapp_replied_count = fields.Integer(
        string="WhatsApp replied", compute="_compute_whatsapp_figures"
    )
    whatsapp_failed_count = fields.Integer(
        string="WhatsApp failed", compute="_compute_whatsapp_figures"
    )
    whatsapp_blocked_count = fields.Integer(
        string="WhatsApp blocked", compute="_compute_whatsapp_figures"
    )
    whatsapp_delivered_rate = fields.Float(
        string="WhatsApp delivered rate",
        compute="_compute_whatsapp_figures",
        digits=(16, 2),
    )
    whatsapp_read_rate = fields.Float(
        string="WhatsApp read rate",
        compute="_compute_whatsapp_figures",
        digits=(16, 2),
    )
    whatsapp_replied_rate = fields.Float(
        string="WhatsApp replied rate",
        compute="_compute_whatsapp_figures",
        digits=(16, 2),
    )
    whatsapp_failed_rate = fields.Float(
        string="WhatsApp failed rate",
        compute="_compute_whatsapp_figures",
        digits=(16, 2),
    )

    @api.depends("automation_step_ids.step_type")
    def _compute_whatsapp_used(self):
        for configuration in self:
            configuration.whatsapp_used = "whatsapp" in (
                configuration.automation_step_ids.mapped("step_type")
            )

    # ------------------------------------------------------------
    # Start (R81)
    # ------------------------------------------------------------

    def start_automation(self):
        self.ensure_one()
        invalid = self.automation_step_ids.sudo().filtered(
            lambda step: step.step_type == "whatsapp" and not step._whatsapp_ready()
        )
        if invalid:
            raise UserError(
                self.env._(
                    "These WhatsApp steps need a gateway and an approved template of "
                    "that gateway for the automation's model: %(steps)s",
                    steps=", ".join(invalid.mapped("name")),
                )
            )
        return super().start_automation()

    # ------------------------------------------------------------
    # Figures (R95)
    # ------------------------------------------------------------

    @api.model
    def _get_whatsapp_figures(self, mailings_by_record):
        """The WhatsApp figures of R95, as superuser, with one grouped read
        per figure (R6).

        :param dict mailings_by_record: {record: mailing.mailing recordset}
        :return: {record: {field name: value}}
        """
        all_mailings = self.env["mailing.mailing"].sudo()
        for mailings in mailings_by_record.values():
            all_mailings |= mailings
        counts = defaultdict(lambda: defaultdict(int))
        if all_mailings.ids:
            traces = self.env["mailing.trace"].sudo()
            for figure, domain in WHATSAPP_FIGURES.items():
                groups = traces._read_group(
                    Domain.AND([domain, [("mass_mailing_id", "in", all_mailings.ids)]]),
                    ["mass_mailing_id"],
                    ["__count"],
                )
                for mailing, count in groups:
                    counts[mailing.id][figure] = count
        result = {}
        for record, mailings in mailings_by_record.items():
            totals = {
                figure: sum(counts[mailing_id][figure] for mailing_id in mailings.ids)
                for figure in WHATSAPP_FIGURES
            }
            reached = totals["whatsapp_sent"] - totals["whatsapp_failed"]
            values = {f"{figure}_count": total for figure, total in totals.items()}
            values.update(
                whatsapp_delivered_rate=_rate(totals["whatsapp_delivered"], reached),
                whatsapp_read_rate=_rate(totals["whatsapp_read"], reached),
                whatsapp_replied_rate=_rate(totals["whatsapp_replied"], reached),
                whatsapp_failed_rate=_rate(
                    totals["whatsapp_failed"], totals["whatsapp_sent"]
                ),
            )
            result[record] = values
        return result

    @api.depends()
    def _compute_whatsapp_figures(self):
        step_mailings = self._get_step_mailings()
        mailings_by_record = {
            configuration: step_mailings.filtered(
                lambda m, c=configuration: m.automation_configuration_id == c
            )
            for configuration in self
        }
        figures = self._get_whatsapp_figures(mailings_by_record)
        for configuration in self:
            configuration.update(figures[configuration])

    @api.model
    def _action_view_traces(self, mailings, figure):
        """R95: a WhatsApp figure opens Community's trace list on its traces."""
        if figure not in WHATSAPP_FIGURES:
            return super()._action_view_traces(mailings, figure)
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "mass_mailing.mailing_trace_action"
        )
        domain = Domain.AND(
            [WHATSAPP_FIGURES[figure], [("mass_mailing_id", "in", mailings.ids)]]
        )
        action.update(
            domain=list(domain),
            context={"create": False, "active_test": False},
        )
        return action

    # ------------------------------------------------------------
    # JSON import (R97)
    # ------------------------------------------------------------

    def _create_step_vals(self, step_data, parent=False):
        vals = super()._create_step_vals(step_data, parent=parent)
        if step_data.get("step_type") != "whatsapp":
            return vals
        gateway = self._whatsapp_import_gateway(step_data.get("whatsapp_gateway") or {})
        template = self._whatsapp_import_template(
            gateway, step_data.get("whatsapp_template") or {}
        )
        vals.update(
            whatsapp_gateway_id=gateway.id,
            whatsapp_template_id=template.id,
            whatsapp_create_contact=bool(step_data.get("whatsapp_create_contact")),
        )
        return vals

    def _whatsapp_import_gateway(self, gateway_data):
        """R97: the gateway of the same phone number ID, else the only
        WhatsApp gateway of the automation's company."""
        Gateway = self.env["mail.gateway"].sudo()
        companies = self.company_id or self.env.companies
        base = [
            ("gateway_type", "=", "whatsapp"),
            ("company_id", "in", companies.ids + [False]),
        ]
        phone_number_id = gateway_data.get("phone_number_id")
        if phone_number_id:
            gateway = Gateway.search(
                base + [("whatsapp_from_phone", "=", str(phone_number_id))], limit=1
            )
            if gateway:
                return gateway
        company = self.company_id or self.env.company
        gateways = Gateway.search(base + [("company_id", "in", [company.id, False])])
        return gateways if len(gateways) == 1 else Gateway

    def _whatsapp_import_template(self, gateway, template_data):
        """R97: an approved template of the gateway with the same name and
        language, for the automation's model. Templates are never created."""
        Template = self.env["mail.whatsapp.template"].sudo()
        name = template_data.get("template_name")
        if not gateway or not name:
            return Template
        return Template.search(
            [
                ("gateway_id", "=", gateway.id),
                ("template_name", "=", name),
                ("language", "=", template_data.get("language")),
                ("model", "=", self.model_id.model),
                ("state", "=", "approved"),
            ],
            limit=1,
        )
