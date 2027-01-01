# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from datetime import timedelta

import pytz

from odoo import api, fields, models
from odoo.exceptions import ValidationError

# Section 7.2: the legal choices, by the name of their log setting (R71)
LEGAL_SETTINGS = (
    "update_consent_basis",
    "privacy_notice_mode",
    "complaint_notice_mode",
)
# R72: default text of the privacy notice (R75: purpose and recipients, the
# file, who is responsible and where, the rights). Texts sent to customers
# are Spanish field values (R74).
PRIVACY_NOTICE_TEXT = (
    "{empresa} usará los datos de esta conversación para atender su solicitud y "
    "los guardará en su sistema de atención al cliente. Responsable: {empresa}, "
    "{direccion}. Puede pedir acceso, corrección o eliminación de sus datos "
    "respondiendo a este chat."
)
# R44
ACK_TEXT = (
    "Recibimos su mensaje. Su número de caso es {numero}. Le responderemos por esta "
    "vía."
)
# R52
CLOSED_HOURS_TEXT = (
    "Gracias por escribirnos. Estamos fuera de horario y le responderemos a partir "
    "del {apertura}."
)
# R51: how far the next opening time is looked for
NEXT_OPENING_HORIZON = timedelta(days=60)
# R73
COMPLAINT_TEXT = (
    "Si desea presentar una reclamación, puede hacerlo por este mismo medio "
    "dentro de {dias} días."
)


class MailGateway(models.Model):
    _inherit = "mail.gateway"

    # R1
    whatsapp_route = fields.Selection(
        selection_add=[("support", "Create or continue a ticket")],
        ondelete={"support": "set default"},
    )
    # R2-R4: a gateway serves one support team; a team may serve several
    whatsapp_ticket_team_id = fields.Many2one(
        "helpdesk.ticket.team",
        string="Support team",
        help="With the route that creates tickets, a message that reaches no "
        "document goes to its contact's open ticket in this team, reopens a "
        "recently closed one or creates a ticket. With another route it only "
        "serves the /soporte command.",
    )
    # R23
    whatsapp_reopen_days = fields.Integer(
        string="Reopen tickets closed less than (days) ago",
        default=7,
        help="A customer message reopens the contact's last ticket closed within "
        "this many days. 0 never reopens.",
    )
    whatsapp_reopen_stage_id = fields.Many2one(
        "helpdesk.ticket.stage",
        string="Stage when reopened",
        domain="[('closed', '=', False)]",
        help="Empty: the first open stage of the support team.",
    )

    # ------------------------------------------------------------------
    # Unknown numbers and spam (R53-R55)
    # ------------------------------------------------------------------
    whatsapp_unknown_policy = fields.Selection(
        [
            ("create_contact", "Create a contact and a ticket"),
            ("conversation_only", "Conversation only; an agent decides"),
        ],
        string="Unknown numbers",
        default="create_contact",
        required=True,
        help="What a message from a number of no contact makes. With "
        "conversation only, an agent uses /soporte when it deserves a ticket.",
    )
    whatsapp_ticket_limit_per_day = fields.Integer(
        string="Tickets per number in 24 hours",
        default=3,
        help="Tickets that messages of one contact may open in 24 hours; over "
        "it, messages stay in the conversation. 0: no limit.",
    )
    whatsapp_unknown_limit_per_hour = fields.Integer(
        string="New contacts per hour",
        default=20,
        help="Contacts that messages of unknown numbers may create in one hour; "
        "over it, new numbers stay in their conversation and the server log "
        "says so. 0: no limit.",
    )

    @api.constrains("whatsapp_ticket_limit_per_day", "whatsapp_unknown_limit_per_hour")
    def _check_whatsapp_limits(self):
        if any(
            gateway.whatsapp_ticket_limit_per_day < 0
            or gateway.whatsapp_unknown_limit_per_hour < 0
            for gateway in self
        ):
            raise ValidationError(self.env._("Limits cannot be negative."))

    # ------------------------------------------------------------------
    # Ticket updates to the customer (R40-R46)
    # ------------------------------------------------------------------
    whatsapp_ack_text = fields.Text(
        string="Acknowledgement",
        default=ACK_TEXT,
        help="Sent once, as free text, when a customer's message opens a ticket. "
        "Empty sends nothing. Placeholders: {numero} ticket number, {empresa} "
        "company, {direccion} company address, {apertura} next opening time.",
    )
    whatsapp_update_assigned_template_id = fields.Many2one(
        "mail.whatsapp.template",
        string="Assignment notice",
        domain="[('gateway_id', '=', id), ('model', '=', 'helpdesk.ticket')]",
        help="Sent when a WhatsApp ticket is assigned to someone.",
    )
    whatsapp_update_solved_template_id = fields.Many2one(
        "mail.whatsapp.template",
        string="Solved notice",
        domain="[('gateway_id', '=', id), ('model', '=', 'helpdesk.ticket')]",
        help="Sent when a WhatsApp ticket moves from an open stage to one of the "
        "solved stages.",
    )
    whatsapp_solved_stage_ids = fields.Many2many(
        "helpdesk.ticket.stage",
        "mail_gateway_whatsapp_solved_stage_rel",
        "gateway_id",
        "stage_id",
        string="Solved stages",
        domain="[('closed', '=', True)]",
        help="Empty: every closed stage.",
    )
    whatsapp_update_reopened_template_id = fields.Many2one(
        "mail.whatsapp.template",
        string="Reopening notice",
        domain="[('gateway_id', '=', id), ('model', '=', 'helpdesk.ticket')]",
        help="Sent when a WhatsApp ticket moves from a closed stage to an open "
        "one, by hand or by a customer's message.",
    )
    whatsapp_update_rating_template_id = fields.Many2one(
        "mail.whatsapp.template",
        string="Rating request",
        domain="[('gateway_id', '=', id), ('model', '=', 'helpdesk.ticket')]",
        help="Sent right after a WhatsApp ticket is solved.",
    )

    @api.constrains(
        "whatsapp_update_assigned_template_id",
        "whatsapp_update_solved_template_id",
        "whatsapp_update_reopened_template_id",
        "whatsapp_update_rating_template_id",
        "whatsapp_solved_stage_ids",
    )
    def _check_whatsapp_updates(self):
        """R40: update templates are ticket templates of the same gateway;
        solved stages are closed stages."""
        for gateway in self:
            templates = (
                gateway.whatsapp_update_assigned_template_id
                | gateway.whatsapp_update_solved_template_id
                | gateway.whatsapp_update_reopened_template_id
                | gateway.whatsapp_update_rating_template_id
            )
            if any(
                template.gateway_id != gateway or template.model != "helpdesk.ticket"
                for template in templates
            ):
                raise ValidationError(
                    self.env._(
                        "A notice to customers must use a ticket template of this "
                        "WhatsApp number."
                    )
                )
            if any(not stage.closed for stage in gateway.whatsapp_solved_stage_ids):
                raise ValidationError(
                    self.env._("Solved stages must be closed stages.")
                )

    def _whatsapp_update_template(self, event):
        """R40: the template of an update event, or an empty recordset."""
        self.ensure_one()
        gateway = self.sudo()
        return {
            "assigned": gateway.whatsapp_update_assigned_template_id,
            "solved": gateway.whatsapp_update_solved_template_id,
            "reopened": gateway.whatsapp_update_reopened_template_id,
            "rating": gateway.whatsapp_update_rating_template_id,
        }[event]

    # ------------------------------------------------------------------
    # Opening hours (R50-R52)
    # ------------------------------------------------------------------
    whatsapp_support_calendar_id = fields.Many2one(
        "resource.calendar",
        string="Opening hours",
        domain="[('company_id', 'in', [company_id, False])]",
        help="Working hours of the support team, with the calendar's time off "
        "as holidays. Empty: always open.",
    )
    whatsapp_closed_hours_text = fields.Text(
        string="Out-of-hours reply",
        default=CLOSED_HOURS_TEXT,
        help="Sent once to a message received out of hours, until the next "
        "opening time. Empty sends nothing. Placeholder: {apertura} next opening "
        "time.",
    )

    @api.constrains("whatsapp_support_calendar_id", "company_id")
    def _check_whatsapp_support_calendar(self):
        """R50: the calendar is of the gateway's company, or of none."""
        for gateway in self:
            calendar = gateway.whatsapp_support_calendar_id
            if calendar.company_id and calendar.company_id != gateway.company_id:
                raise ValidationError(
                    self.env._(
                        "The opening hours must belong to the same company as the "
                        "WhatsApp number."
                    )
                )

    def _whatsapp_next_opening(self, date):
        """R51: None when ``date`` (UTC) falls in a working interval of the
        calendar (its global time off counted) or there is no calendar; else
        the start of the next working interval, in UTC, or False if none comes
        within the horizon."""
        self.ensure_one()
        calendar = self.sudo().whatsapp_support_calendar_id
        if not calendar:
            return None
        start = pytz.utc.localize(date)
        if calendar._work_intervals_batch(start, start + timedelta(minutes=1))[False]:
            return None
        horizon = start + NEXT_OPENING_HORIZON
        intervals = calendar._work_intervals_batch(start, horizon)[False]
        for begin, _end, _records in intervals:
            return begin.astimezone(pytz.utc).replace(tzinfo=None)
        return False

    def _whatsapp_format_opening(self, date):
        """R52: dd/mm/aaaa hh:mm in the calendar's time zone."""
        self.ensure_one()
        if not date:
            return ""
        tz = pytz.timezone(self.sudo().whatsapp_support_calendar_id.tz or "UTC")
        return pytz.utc.localize(date).astimezone(tz).strftime("%d/%m/%Y %H:%M")

    # ------------------------------------------------------------------
    # Legal choices (R70-R73), without default (section 7.2)
    # ------------------------------------------------------------------
    whatsapp_update_consent_basis = fields.Selection(
        [
            ("recorded_opt_in", "Only with a recorded opt-in"),
            ("service_relationship", "The customer wrote about this case"),
        ],
        string="Basis for ticket notices",
        help="Does a customer who writes to the support number about a problem "
        "agree, by doing so, to receive notices about that problem?",
    )
    whatsapp_update_consent_basis_by = fields.Many2one(
        "res.users", string="Basis chosen by", readonly=True, copy=False
    )
    whatsapp_update_consent_basis_date = fields.Datetime(
        string="Basis chosen on", readonly=True, copy=False
    )
    whatsapp_update_consent_basis_chosen = fields.Char(
        string="Basis choice", compute="_compute_whatsapp_legal_display"
    )
    whatsapp_update_consent_basis_sources = fields.Text(
        string="Basis sources", compute="_compute_whatsapp_legal_display"
    )
    whatsapp_privacy_notice_mode = fields.Selection(
        [
            ("first_contact", "Send a notice with the first message"),
            ("elsewhere", "Do not send: the notice is given another way"),
        ],
        string="Privacy notice",
        help="Is a WhatsApp support conversation a collection of data that needs "
        "the notice of the data protection law, or is it covered by an exception "
        "or by a notice the business gives elsewhere?",
    )
    whatsapp_privacy_notice_mode_by = fields.Many2one(
        "res.users", string="Privacy notice chosen by", readonly=True, copy=False
    )
    whatsapp_privacy_notice_mode_date = fields.Datetime(
        string="Privacy notice chosen on", readonly=True, copy=False
    )
    whatsapp_privacy_notice_mode_chosen = fields.Char(
        string="Privacy notice choice", compute="_compute_whatsapp_legal_display"
    )
    whatsapp_privacy_notice_mode_sources = fields.Text(
        string="Privacy notice sources", compute="_compute_whatsapp_legal_display"
    )
    whatsapp_privacy_notice_text = fields.Text(
        string="Privacy notice text",
        default=PRIVACY_NOTICE_TEXT,
        help="Placeholders: {empresa} company, {direccion} company address.",
    )
    whatsapp_complaint_notice_mode = fields.Selection(
        [
            ("in_ack", "State the period in the acknowledgement"),
            ("not_in_ack", "Do not state it on WhatsApp"),
        ],
        string="Complaint period",
        help="When support is given by WhatsApp for something sold at a "
        "distance, must the business state the period for complaints there?",
    )
    whatsapp_complaint_notice_mode_by = fields.Many2one(
        "res.users", string="Complaint period chosen by", readonly=True, copy=False
    )
    whatsapp_complaint_notice_mode_date = fields.Datetime(
        string="Complaint period chosen on", readonly=True, copy=False
    )
    whatsapp_complaint_notice_mode_chosen = fields.Char(
        string="Complaint period choice", compute="_compute_whatsapp_legal_display"
    )
    whatsapp_complaint_notice_mode_sources = fields.Text(
        string="Complaint period sources", compute="_compute_whatsapp_legal_display"
    )
    whatsapp_complaint_days = fields.Integer(string="Days to complain")
    whatsapp_complaint_text = fields.Text(
        string="Complaint period text",
        default=COMPLAINT_TEXT,
        help="Added after the acknowledgement. Placeholder: {dias} days.",
    )
    whatsapp_legal_missing = fields.Boolean(
        string="Legal choices missing", compute="_compute_whatsapp_legal_missing"
    )

    @api.model
    def _whatsapp_legal_field(self, setting):
        return f"whatsapp_{setting}"

    def _whatsapp_legal_sources(self, setting):
        """Section 7.2: the source shown next to each option."""
        return {
            "update_consent_basis": {
                "recorded_opt_in": self.env._(
                    "Law 172-13, art. 5, numeral 4 (express consent); Meta's "
                    "policy on prior opt-in."
                ),
                "service_relationship": self.env._(
                    "Law 172-13, art. 27, numeral 4 (data of a commercial or "
                    "contractual relationship, needed to fulfil it); Meta's "
                    "policy: the opt-in may be general if it complies with local "
                    "law."
                ),
            },
            "privacy_notice_mode": {
                "first_contact": self.env._("Law 172-13, art. 5, numeral 3."),
                "elsewhere": self.env._(
                    "Law 172-13, art. 27, numeral 4; the company's own notice."
                ),
            },
            "complaint_notice_mode": {
                "in_ack": self.env._("Law 358-05, art. 62, literal d)."),
                "not_in_ack": self.env._(
                    "Law 358-05, art. 62 (distance sales; the period may be given "
                    "in another document of the sale)."
                ),
            },
        }[setting]

    def _whatsapp_legal_options(self, setting):
        """Section 7.2: (value, label, source) of each option, in order."""
        field = self._fields[self._whatsapp_legal_field(setting)]
        sources = self._whatsapp_legal_sources(setting)
        return [
            (value, label, sources[value])
            for value, label in field._description_selection(self.env)
        ]

    @api.depends(
        "whatsapp_update_consent_basis_by",
        "whatsapp_update_consent_basis_date",
        "whatsapp_privacy_notice_mode_by",
        "whatsapp_privacy_notice_mode_date",
        "whatsapp_complaint_notice_mode_by",
        "whatsapp_complaint_notice_mode_date",
    )
    @api.depends_context("uid", "tz", "lang")
    def _compute_whatsapp_legal_display(self):
        """R71 and section 6: who chose and when, in the user's time zone,
        and each option with its source."""
        sources = {
            setting: "\n".join(
                f"{label}: {source}"
                for _value, label, source in self._whatsapp_legal_options(setting)
            )
            for setting in LEGAL_SETTINGS
        }
        for gateway in self:
            for setting in LEGAL_SETTINGS:
                field = self._whatsapp_legal_field(setting)
                user = gateway[f"{field}_by"]
                date = gateway[f"{field}_date"]
                chosen = False
                if user and date:
                    local = fields.Datetime.context_timestamp(gateway, date)
                    chosen = self.env._(
                        "Chosen by %(user)s on %(date)s",
                        user=user.sudo().name,
                        date=local.strftime("%d/%m/%Y %H:%M"),
                    )
                gateway[f"{field}_chosen"] = chosen
                gateway[f"{field}_sources"] = sources[setting]

    @api.depends(
        "whatsapp_route",
        "whatsapp_update_consent_basis",
        "whatsapp_privacy_notice_mode",
        "whatsapp_complaint_notice_mode",
    )
    def _compute_whatsapp_legal_missing(self):
        """Section 12: a support gateway without its choices sends nothing."""
        for gateway in self:
            gateway.whatsapp_legal_missing = (
                gateway.whatsapp_route == "support"
                and not gateway._whatsapp_legal_ready()
            )

    def _whatsapp_legal_ready(self):
        """Section 12: whether the three legal choices are made, so that
        notices, acknowledgements and updates may be sent."""
        self.ensure_one()
        gateway = self.sudo()
        return all(
            gateway[self._whatsapp_legal_field(setting)] for setting in LEGAL_SETTINGS
        )

    @api.model
    def _whatsapp_legal_lang(self):
        """R71: the log keeps the Spanish label and source of a choice; the
        user's language when no Spanish is installed."""
        codes = (
            self.env["res.lang"]
            .sudo()
            .search([("code", "=like", "es%")])
            .mapped("code")
        )
        if "es_DO" in codes:
            return "es_DO"
        return codes[0] if codes else self.env.lang

    @api.model_create_multi
    def create(self, vals_list):
        vals_list = [self._whatsapp_legal_stamp(vals) for vals in vals_list]
        gateways = super().create(vals_list)
        for gateway, vals in zip(gateways, vals_list, strict=True):
            gateway._whatsapp_legal_log(vals)
        return gateways

    def write(self, vals):
        vals = self._whatsapp_legal_stamp(vals)
        result = super().write(vals)
        for gateway in self:
            gateway._whatsapp_legal_log(vals)
        return result

    def _whatsapp_legal_stamp(self, vals):
        """R71: who made each choice of ``vals``, and when."""
        vals = dict(vals)
        now = fields.Datetime.now()
        for setting in LEGAL_SETTINGS:
            field = self._whatsapp_legal_field(setting)
            if field in vals:
                chosen = bool(vals[field])
                vals[f"{field}_by"] = self.env.uid if chosen else False
                vals[f"{field}_date"] = now if chosen else False
        return vals

    def _whatsapp_legal_log(self, vals):
        """R71: a log line per choice made, which nobody may change (R62)."""
        self.ensure_one()
        lines = []
        lang = self._whatsapp_legal_lang()
        in_lang = self.with_context(lang=lang)
        for setting in LEGAL_SETTINGS:
            field = self._whatsapp_legal_field(setting)
            value = vals.get(field)
            if not value:
                continue
            options = {
                option: (label, source)
                for option, label, source in in_lang._whatsapp_legal_options(setting)
            }
            label, source = options.get(value, (value, ""))
            lines.append(
                {
                    "gateway_id": self.id,
                    "setting": setting,
                    "value": value,
                    "value_label": label,
                    "source": source,
                    "user_id": vals[f"{field}_by"],
                    "date": vals[f"{field}_date"],
                }
            )
        if lines:
            # sudo: nobody but the superuser writes the log (R62)
            self.env["mail.gateway.legal.choice"].sudo().create(lines)

    def action_whatsapp_legal_history(self):
        """Section 6: the log of the gateway's legal choices."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Legal choices"),
            "res_model": "mail.gateway.legal.choice",
            "view_mode": "list,form",
            "views": [(False, "list"), (False, "form")],
            "domain": [("gateway_id", "=", self.id)],
            "context": {"create": False, "edit": False, "delete": False},
        }

    @api.constrains(
        "whatsapp_route",
        "whatsapp_update_consent_basis",
        "whatsapp_privacy_notice_mode",
        "whatsapp_complaint_notice_mode",
    )
    def _check_whatsapp_legal_choices(self):
        """R5: a gateway serves support only once the legal choices are
        made; each missing one is named."""
        for gateway in self.filtered(lambda g: g.whatsapp_route == "support"):
            missing = [
                gateway._fields[
                    self._whatsapp_legal_field(setting)
                ]._description_string(self.env)
                for setting in LEGAL_SETTINGS
                if not gateway[self._whatsapp_legal_field(setting)]
            ]
            if missing:
                raise ValidationError(
                    self.env._(
                        "Make the legal choices before this number serves "
                        "support: %(choices)s.",
                        choices=", ".join(missing),
                    )
                )

    @api.constrains("whatsapp_complaint_notice_mode", "whatsapp_complaint_days")
    def _check_whatsapp_complaint_days(self):
        """R73: the period stated in the acknowledgement has days."""
        for gateway in self:
            if (
                gateway.whatsapp_complaint_notice_mode == "in_ack"
                and gateway.whatsapp_complaint_days <= 0
            ):
                raise ValidationError(
                    self.env._("Give the number of days customers have to complain.")
                )

    @api.constrains("whatsapp_route", "whatsapp_ticket_team_id")
    def _check_whatsapp_ticket_team(self):
        """R2: the support route needs a support team. R3: the team is of the
        gateway's company, or of none."""
        for gateway in self:
            team = gateway.whatsapp_ticket_team_id
            if gateway.whatsapp_route == "support" and not team:
                raise ValidationError(
                    self.env._(
                        "Choose the support team that receives the tickets of "
                        "this number."
                    )
                )
            if team.company_id and team.company_id != gateway.company_id:
                raise ValidationError(
                    self.env._(
                        "The support team must belong to the same company as "
                        "the WhatsApp number."
                    )
                )

    @api.constrains("whatsapp_reopen_days")
    def _check_whatsapp_reopen_days(self):
        if any(gateway.whatsapp_reopen_days < 0 for gateway in self):
            raise ValidationError(
                self.env._("The number of days to reopen cannot be negative.")
            )

    @api.constrains("whatsapp_reopen_stage_id")
    def _check_whatsapp_reopen_stage(self):
        if any(gateway.whatsapp_reopen_stage_id.closed for gateway in self):
            raise ValidationError(
                self.env._("The stage of reopened tickets must be an open stage.")
            )
