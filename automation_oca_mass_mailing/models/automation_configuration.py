# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from collections import defaultdict

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.fields import Domain
from odoo.tools import SQL, float_round

# Section D: each figure is a condition on the traces of step mailings.
MAILING_FIGURES = {
    "mail_sent": [("trace_type", "=", "mail"), ("sent_datetime", "!=", False)],
    "mail_opened": [
        ("trace_type", "=", "mail"),
        ("trace_status", "in", ["open", "reply"]),
    ],
    "mail_clicked": [
        ("trace_type", "=", "mail"),
        ("links_click_datetime", "!=", False),
    ],
    "mail_replied": [("trace_type", "=", "mail"), ("trace_status", "=", "reply")],
    "mail_bounced": [("trace_type", "=", "mail"), ("trace_status", "=", "bounce")],
    "sms_sent": [("trace_type", "=", "sms"), ("sent_datetime", "!=", False)],
    "sms_clicked": [("trace_type", "=", "sms"), ("links_click_datetime", "!=", False)],
    "sms_bounced": [("trace_type", "=", "sms"), ("trace_status", "=", "bounce")],
}

# R40: a participant's lead was converted, or won, after it entered the
# automation.
CRM_CONVERTED = SQL("lead.date_conversion >= participant.create_date")
CRM_WON = SQL("lead.won_status = 'won' AND lead.date_closed >= participant.create_date")


def _rate(numerator, denominator):
    """A percentage with two decimals, 0.00 when there is nothing to divide."""
    if not denominator:
        return 0.0
    return float_round(100.0 * numerator / denominator, precision_digits=2)


class AutomationConfiguration(models.Model):
    _inherit = "automation.configuration"

    campaign_id = fields.Many2one(
        "utm.campaign",
        required=True,
        copy=False,
        ondelete="restrict",
        tracking=True,
        help="UTM campaign of the automation's emails and SMS. A new one is "
        "created when the automation is created without one.",
    )
    # Section D, R35.
    mail_sent_count = fields.Integer(compute="_compute_mailing_figures")
    mail_opened_count = fields.Integer(compute="_compute_mailing_figures")
    mail_clicked_count = fields.Integer(compute="_compute_mailing_figures")
    mail_replied_count = fields.Integer(compute="_compute_mailing_figures")
    mail_bounced_count = fields.Integer(compute="_compute_mailing_figures")
    mail_opened_rate = fields.Float(compute="_compute_mailing_figures", digits=(16, 2))
    mail_clicked_rate = fields.Float(compute="_compute_mailing_figures", digits=(16, 2))
    mail_replied_rate = fields.Float(compute="_compute_mailing_figures", digits=(16, 2))
    mail_bounced_rate = fields.Float(compute="_compute_mailing_figures", digits=(16, 2))
    sms_sent_count = fields.Integer(compute="_compute_mailing_figures")
    sms_clicked_count = fields.Integer(compute="_compute_mailing_figures")
    sms_bounced_count = fields.Integer(compute="_compute_mailing_figures")
    sms_clicked_rate = fields.Float(compute="_compute_mailing_figures", digits=(16, 2))
    sms_bounced_rate = fields.Float(compute="_compute_mailing_figures", digits=(16, 2))
    # Section E, R39.
    crm_lead_count = fields.Integer(
        string="Leads", compute="_compute_crm_attributed_figures"
    )
    crm_lead_won_count = fields.Integer(
        string="Won Leads", compute="_compute_crm_attributed_figures"
    )
    # Section E, R40 (automations on crm.lead only).
    crm_enrolled_count = fields.Integer(
        string="Enrolled", compute="_compute_crm_participant_figures"
    )
    crm_converted_count = fields.Integer(
        string="Converted", compute="_compute_crm_participant_figures"
    )
    crm_won_count = fields.Integer(
        string="Won", compute="_compute_crm_participant_figures"
    )
    crm_conversion_rate = fields.Float(
        string="Conversion Rate",
        compute="_compute_crm_participant_figures",
        digits=(16, 2),
    )
    crm_win_rate = fields.Float(
        string="Win Rate", compute="_compute_crm_participant_figures", digits=(16, 2)
    )

    # ------------------------------------------------------------
    # Campaign (R10, R11)
    # ------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        missing = [vals for vals in vals_list if not vals.get("campaign_id")]
        if missing:
            campaigns = self.env["utm.campaign"].create(
                [{"title": vals.get("name")} for vals in missing]
            )
            for vals, campaign in zip(missing, campaigns, strict=True):
                vals["campaign_id"] = campaign.id
        return super().create(vals_list)

    def write(self, vals):
        if "campaign_id" not in vals:
            return super().write(vals)
        changing = self.filtered(lambda c: c.campaign_id.id != vals["campaign_id"])
        if changing:
            sent = (
                self.env["mailing.trace"]
                .sudo()
                .with_context(active_test=False)
                .search_count(
                    [
                        (
                            "mass_mailing_id.automation_configuration_id",
                            "in",
                            changing.ids,
                        )
                    ],
                    limit=1,
                )
            )
            if sent:
                raise UserError(
                    self.env._(
                        "The campaign of this automation is locked: messages were "
                        "already sent under it."
                    )
                )
        result = super().write(vals)
        if changing:
            changing._get_step_mailings().write({"campaign_id": vals["campaign_id"]})
        return result

    def _get_step_mailings(self):
        """Step mailings of the automations, archived ones included."""
        return (
            self.env["mailing.mailing"]
            .sudo()
            .with_context(active_test=False)
            .search([("automation_configuration_id", "in", self.ids)])
        )

    def action_open_campaign(self):
        """R38: open the automation campaign's form."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "utm.campaign",
            "res_id": self.campaign_id.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }

    # ------------------------------------------------------------
    # Start (R16)
    # ------------------------------------------------------------

    def start_automation(self):
        self.ensure_one()
        missing = self.automation_step_ids.filtered(
            lambda step: step.step_type == "sms" and not step.sms_template_id
        )
        if missing:
            raise UserError(
                self.env._(
                    "These SMS steps have no SMS template: %(steps)s",
                    steps=", ".join(missing.mapped("name")),
                )
            )
        return super().start_automation()

    # ------------------------------------------------------------
    # Mailing figures (section D, R35, R36)
    # ------------------------------------------------------------

    @api.model
    def _get_mailing_figures(self, mailings_by_record):
        """Compute the figures of section D, as superuser.

        :param dict mailings_by_record: {record: mailing.mailing recordset}
        :return: {record: {field name: value}}
        """
        all_mailings = self.env["mailing.mailing"].sudo()
        for mailings in mailings_by_record.values():
            all_mailings |= mailings
        counts = defaultdict(lambda: defaultdict(int))
        if all_mailings:
            traces = self.env["mailing.trace"].sudo()
            for figure, domain in MAILING_FIGURES.items():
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
                for figure in MAILING_FIGURES
            }
            mail_reached = totals["mail_sent"] - totals["mail_bounced"]
            sms_reached = totals["sms_sent"] - totals["sms_bounced"]
            values = {f"{figure}_count": total for figure, total in totals.items()}
            values.update(
                mail_opened_rate=_rate(totals["mail_opened"], mail_reached),
                mail_clicked_rate=_rate(totals["mail_clicked"], mail_reached),
                mail_replied_rate=_rate(totals["mail_replied"], mail_reached),
                mail_bounced_rate=_rate(totals["mail_bounced"], totals["mail_sent"]),
                sms_clicked_rate=_rate(totals["sms_clicked"], sms_reached),
                sms_bounced_rate=_rate(totals["sms_bounced"], totals["sms_sent"]),
            )
            result[record] = values
        return result

    @api.depends()
    def _compute_mailing_figures(self):
        step_mailings = self._get_step_mailings()
        mailings_by_record = {
            configuration: step_mailings.filtered(
                lambda m, c=configuration: m.automation_configuration_id == c
            )
            for configuration in self
        }
        figures = self._get_mailing_figures(mailings_by_record)
        for configuration in self:
            configuration.update(figures[configuration])

    @api.model
    def _action_view_traces(self, mailings, figure):
        """Community's trace list (list, form, graph, pivot), on the given step
        mailings and the condition of one figure of section D."""
        if figure not in MAILING_FIGURES:
            raise UserError(self.env._("Unknown figure: %s", figure))
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "mass_mailing.mailing_trace_action"
        )
        domain = Domain.AND(
            [MAILING_FIGURES[figure], [("mass_mailing_id", "in", mailings.ids)]]
        )
        action.update(
            domain=list(domain),
            context={"create": False, "active_test": False},
        )
        if figure.startswith("sms_"):
            action["views"] = [
                (
                    self.env.ref("mass_mailing_sms.mailing_trace_view_tree_sms").id,
                    "list",
                ),
                (
                    self.env.ref("mass_mailing_sms.mailing_trace_view_form_sms").id,
                    "form",
                ),
                (False, "graph"),
                (False, "pivot"),
            ]
        return action

    def action_view_traces(self):
        """R35: open the traces counted by one figure (button context)."""
        self.ensure_one()
        return self._action_view_traces(
            self._get_step_mailings(), self.env.context.get("automation_figure")
        )

    # ------------------------------------------------------------
    # CRM figures (section E, R39, R40, R42)
    # ------------------------------------------------------------

    def _get_crm_company_domain(self):
        """R42: leads with no company or of one of the active companies, the
        set Community's lead multi-company rule uses."""
        return Domain("company_id", "in", [*self.env.companies.ids, False])

    def _get_attributed_leads_domain(self, won=False):
        domain = Domain("campaign_id", "in", self.campaign_id.ids)
        if won:
            domain &= Domain("won_status", "=", "won")
        return domain

    @api.depends("campaign_id")
    @api.depends_context("uid", "allowed_company_ids")
    def _compute_crm_attributed_figures(self):
        """R39, R42: two grouped reads. They ignore per-salesperson lead rules
        (sudo), but keep the company rule, given explicitly."""
        company_domain = self._get_crm_company_domain()
        leads = self.env["crm.lead"].sudo().with_context(active_test=False)
        all_counts = dict(
            leads._read_group(
                self._get_attributed_leads_domain() & company_domain,
                ["campaign_id"],
                ["__count"],
            )
        )
        won_counts = dict(
            leads._read_group(
                self._get_attributed_leads_domain(won=True) & company_domain,
                ["campaign_id"],
                ["__count"],
            )
        )
        for configuration in self:
            campaign = configuration.campaign_id.sudo()
            configuration.crm_lead_count = all_counts.get(campaign, 0)
            configuration.crm_lead_won_count = won_counts.get(campaign, 0)

    def _crm_participant_sql(self, select, extra_where=None, group_by=None):
        """The non-test participants of the automations, joined to their lead.

        A participant whose lead is in a company outside the active ones is
        left out (R42); one whose lead was deleted is kept, with no lead. One
        query whatever the number of participants (R46)."""
        self.env["automation.record"].flush_model(
            ["configuration_id", "model", "res_id", "is_test", "create_date"]
        )
        self.env["crm.lead"].flush_model(
            ["company_id", "date_conversion", "won_status", "date_closed"]
        )
        query = SQL(
            """
            SELECT %(select)s
              FROM automation_record participant
         LEFT JOIN crm_lead lead ON lead.id = participant.res_id
             WHERE participant.configuration_id IN %(configurations)s
               AND participant.model = 'crm.lead'
               AND participant.is_test IS NOT TRUE
               AND (lead.id IS NULL
                    OR lead.company_id IS NULL
                    OR lead.company_id IN %(companies)s)
               AND %(extra_where)s
            """,
            select=select,
            configurations=tuple(self.ids),
            companies=tuple(self.env.companies.ids),
            extra_where=extra_where or SQL("TRUE"),
        )
        if group_by:
            query = SQL("%s GROUP BY %s", query, group_by)
        self.env.cr.execute(query)
        return self.env.cr.fetchall()

    @api.depends("model_id")
    @api.depends_context("uid", "allowed_company_ids")
    def _compute_crm_participant_figures(self):
        """R40, R42, R46: one grouped query for all the automations."""
        on_leads = self.filtered(lambda c: c.model == "crm.lead" and c.id)
        counts = {}
        if on_leads:
            rows = on_leads._crm_participant_sql(
                SQL(
                    "participant.configuration_id, COUNT(participant.id), "
                    "COUNT(DISTINCT lead.id) FILTER (WHERE %s), "
                    "COUNT(DISTINCT lead.id) FILTER (WHERE %s)",
                    CRM_CONVERTED,
                    CRM_WON,
                ),
                group_by=SQL("participant.configuration_id"),
            )
            counts = {row[0]: row[1:] for row in rows}
        for configuration in self:
            enrolled, converted, won = counts.get(configuration.id, (0, 0, 0))
            configuration.crm_enrolled_count = enrolled
            configuration.crm_converted_count = converted
            configuration.crm_won_count = won
            configuration.crm_conversion_rate = _rate(converted, enrolled)
            configuration.crm_win_rate = _rate(won, enrolled)

    def _get_crm_participant_lead_ids(self, figure):
        """Ids of the leads behind one figure of R40, for one automation."""
        self.ensure_one()
        conditions = {
            "enrolled": SQL("lead.id IS NOT NULL"),
            "converted": CRM_CONVERTED,
            "won": CRM_WON,
        }
        rows = self._crm_participant_sql(
            SQL("DISTINCT lead.id"), extra_where=conditions[figure]
        )
        return [row[0] for row in rows]

    def _action_view_leads(self, domain, name):
        return {
            "type": "ir.actions.act_window",
            "name": name,
            "res_model": "crm.lead",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": domain,
            "context": {"active_test": False, "create": False},
        }

    def action_view_crm_leads(self):
        """R39: the leads of the automation campaign, or the won ones."""
        self.ensure_one()
        won = self.env.context.get("automation_figure") == "won"
        return self._action_view_leads(
            self._get_attributed_leads_domain(won=won),
            self.env._("Won Leads") if won else self.env._("Leads"),
        )

    def action_view_crm_participants(self):
        """R40: the leads behind the participant conversion figures. The list
        applies the user's own rights (R42)."""
        self.ensure_one()
        figure = self.env.context.get("automation_figure")
        if figure not in ("converted", "won"):
            figure = "enrolled"
        names = {
            "enrolled": self.env._("Enrolled Leads"),
            "converted": self.env._("Converted Leads"),
            "won": self.env._("Won Leads"),
        }
        return self._action_view_leads(
            [("id", "in", self._get_crm_participant_lead_ids(figure))],
            names[figure],
        )

    # ------------------------------------------------------------
    # JSON export and import (R27)
    # ------------------------------------------------------------

    def _export_configuration(self):
        data = super()._export_configuration()
        sms_templates = {}
        for step in self.automation_step_ids.filtered("sms_template_id"):
            xmlid = self._get_external_xmlid(step.sms_template_id)
            if xmlid not in sms_templates:
                sms_templates[xmlid] = step._export_sms_template_values(
                    step.sms_template_id
                )
        data["sms_templates"] = sms_templates
        return data

    def _create_document_from_data(self, data):
        langs = [lang[0] for lang in self.env["res.lang"].get_installed()]
        for xmlid, template_data in (data.get("sms_templates") or {}).items():
            if not self.env.ref(xmlid, raise_if_not_found=False):
                self._create_document_add_sms_template(xmlid, template_data, langs)
        return super()._create_document_from_data(data)

    def _create_document_add_sms_template(self, xmlid, template_data, langs):
        name = template_data.get("name") or {}
        body = template_data.get("body") or {}
        template = self.env["sms.template"].create(
            {
                "name": name.get("en_US") or self.env._("Imported SMS template"),
                "body": body.get("en_US") or next(iter(body.values()), ""),
                "model_id": self.env.ref(template_data["model_id"]).id,
                "lang": template_data.get("lang") or False,
            }
        )
        for lang in langs:
            vals = {
                field: values[lang]
                for field, values in (("name", name), ("body", body))
                if lang in values
            }
            if vals:
                template.with_context(lang=lang).write(vals)
        module, xml_name = xmlid.split(".", 1)
        self._get_external_xmlid(template, module=module, name=xml_name)
        return template

    def _create_step_vals(self, step_data, parent=False):
        vals = super()._create_step_vals(step_data, parent=parent)
        vals["sms_allow_unsubscribe"] = step_data.get("sms_allow_unsubscribe", True)
        if step_data.get("sms_template_id"):
            vals["sms_template_id"] = self.env.ref(step_data["sms_template_id"]).id
        return vals
