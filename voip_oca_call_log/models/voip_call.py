# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Calls linked to records, identification, outcome and chatter note.

Implements specs/voip_oca_crm.md R1-R3, R5-R7, R9-R30 on top of OCA
``voip_oca``'s ``voip.call``, by inheritance only.
"""

import logging
import re

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.fields import Domain

_logger = logging.getLogger(__name__)

try:
    import phonenumbers
except ImportError:  # pragma: no cover - declared in external_dependencies
    phonenumbers = None
    _logger.debug("Cannot import phonenumbers")

FINAL_STATES = ("terminated", "rejected", "missed", "aborted")

OUTCOMES = [
    ("answered", "Talked"),
    ("no_answer", "No answer"),
    ("busy", "Busy"),
    ("voicemail", "Left a voicemail"),
    ("wrong_number", "Wrong number"),
    ("failed", "Could not connect"),
    ("missed", "Missed"),
]

# R14: default outcome of a rejected outgoing call, by SIP final response code.
SIP_CODE_OUTCOMES = {
    486: "busy",
    600: "busy",
    404: "wrong_number",
    484: "wrong_number",
    485: "wrong_number",
    604: "wrong_number",
    408: "no_answer",
    480: "no_answer",
    487: "no_answer",
    603: "no_answer",
}

# R16: what a user may change through the form, list or RPC.
USER_EDITABLE_FIELDS = {"outcome", "note", "partner_id", "res_model", "res_id"}

IDENTIFICATION_LIMIT = 10


class VoipCall(models.Model):
    _inherit = "voip.call"
    _order = "create_date desc, id desc"

    company_id = fields.Many2one(
        "res.company",
        required=True,
        index=True,
        readonly=True,
        default=lambda self: self.env.company,
    )
    phone_e164 = fields.Char(
        string="Normalised number", readonly=True, help="E.164 form of the number."
    )
    phone_display = fields.Char(
        string="Number", compute="_compute_phone_display", store=True
    )
    dial_string = fields.Char(readonly=True, help="What the softphone dialled.")
    res_model = fields.Char(string="Linked model", index=True)
    res_id = fields.Many2oneReference(
        string="Linked record id", model_field="res_model", index=True
    )
    record_name = fields.Char(string="Linked record", readonly=True)
    res_model_name = fields.Char(
        string="Linked document type", compute="_compute_res_model_name", store=True
    )
    activity_id = fields.Many2one(
        "mail.activity",
        ondelete="set null",
        readonly=True,
        context={"active_test": False},
    )
    duration = fields.Integer(
        string="Duration (s)",
        compute="_compute_duration",
        store=True,
        aggregator="sum",
    )
    duration_display = fields.Char(string="Length", compute="_compute_duration_display")
    sip_status_code = fields.Integer(string="SIP status code", readonly=True)
    sip_call_id = fields.Char(string="SIP Call-ID", index=True, readonly=True)
    outcome = fields.Selection(OUTCOMES)
    note = fields.Text()
    message_id = fields.Many2one(
        "mail.message", string="Chatter note", ondelete="set null", readonly=True
    )
    candidate_partner_ids = fields.Many2many(
        "res.partner",
        "voip_call_candidate_partner_rel",
        "call_id",
        "partner_id",
        string="Possible contacts",
        readonly=True,
    )

    # ------------------------------------------------------------------
    # Computes
    # ------------------------------------------------------------------

    @api.depends("start_date", "end_date")
    def _compute_duration(self):
        for call in self:
            if call.start_date and call.end_date:
                delta = call.end_date - call.start_date
                call.duration = max(int(delta.total_seconds()), 0)
            else:
                call.duration = 0

    @api.depends("duration")
    def _compute_duration_display(self):
        for call in self:
            call.duration_display = self._call_duration_display(call.duration)

    @api.depends("phone_number", "phone_e164")
    def _compute_phone_display(self):
        for call in self:
            call.phone_display = self._call_display_number(
                call.phone_number, e164=call.phone_e164
            )

    @api.depends("res_model")
    def _compute_res_model_name(self):
        for call in self:
            call.res_model_name = (
                call.res_model and self.env["ir.model"]._get(call.res_model).name
            )

    # ------------------------------------------------------------------
    # Numbers (R1-R3)
    # ------------------------------------------------------------------

    @api.model
    def _call_normalise(self, number, record=None):
        """R1: E.164 form of ``number``, or False.

        The country is the one of ``record`` when it has one, else the current
        company's (Community's ``_phone_format`` does the fallback).
        """
        if not number:
            return False
        target = record if record and len(record) == 1 else self.env["res.partner"]
        return (
            target._phone_format(
                number=number, force_format="E164", raise_exception=False
            )
            or False
        )

    @api.model
    def _call_display_number(self, number, record=None, e164=None):
        """R2: international format when the number has a normalised form,
        else the number as received."""
        if not number:
            return number or ""
        e164 = e164 if e164 is not None else self._call_normalise(number, record)
        if not e164 or not phonenumbers:
            return number
        return phonenumbers.format_number(
            phonenumbers.parse(e164), phonenumbers.PhoneNumberFormat.INTERNATIONAL
        )

    @api.model
    def get_dial_string(self, phone_number, pbx_id=False):
        """R3: the string the softphone puts in the SIP request URI."""
        pbx = (
            self.env["voip.pbx"].browse(pbx_id) if pbx_id else self.env.user.voip_pbx_id
        )
        raw = phone_number or ""
        e164 = self._call_normalise(raw)
        if not e164:
            return re.sub(r"[\s\-.()]", "", raw)
        dial_format = pbx.dial_format or "e164_digits"
        if dial_format == "e164":
            result = e164
        elif dial_format == "local" and phonenumbers:
            country = self.env.company.country_id.code or "ZZ"
            result = re.sub(
                r"\D",
                "",
                phonenumbers.format_out_of_country_calling_number(
                    phonenumbers.parse(e164), country
                ),
            )
        else:
            result = e164.lstrip("+")
        return (pbx.outbound_prefix or "") + result

    @api.model
    def _call_duration_display(self, seconds):
        """R12: ``m:ss`` under one hour, ``h:mm:ss`` from one hour."""
        seconds = int(seconds or 0)
        hours, rest = divmod(seconds, 3600)
        minutes, secs = divmod(rest, 60)
        if hours:
            return f"{hours}:{minutes:02d}:{secs:02d}"
        return f"{minutes}:{secs:02d}"

    # ------------------------------------------------------------------
    # Identification (R9-R11)
    # ------------------------------------------------------------------

    @api.model
    def _call_identification_sources(self):
        """R9: registered identification sources.

        Each source is a dict with ``model`` (a model with ``phone_sanitized``),
        ``sequence`` and ``domain`` (extra domain). Modules add theirs by
        inheritance.
        """
        return [{"model": "res.partner", "sequence": 10, "domain": []}]

    @api.model
    def _call_identify(self, number):
        """R9-R10: find the records ``number`` belongs to.

        Searches run with the current user's rights and allowed companies, so
        a record the user cannot read is never found (R25).

        :return: dict with ``records`` ({model: recordset}, per source),
            ``partners`` and ``best_partner`` (recordsets)
        """
        sources = sorted(
            self._call_identification_sources(), key=lambda s: s["sequence"]
        )
        found = {source["model"]: self.env[source["model"]] for source in sources}
        e164 = self._call_normalise(number)
        if e164:
            national = phonenumbers.national_significant_number(
                phonenumbers.parse(e164)
            )
            for source in sources:
                found[source["model"]] = self._call_identify_search(
                    source,
                    Domain("phone_sanitized", "=", e164)
                    | self._call_unsanitized_domain(
                        source,
                        national,
                        lambda record, raw: self._call_normalise(raw, record) == e164,
                    ),
                )
        if not any(found.values()):
            digits = re.sub(r"\D", "", number or "")
            match_digits = self.env.company.call_match_digits
            if match_digits and len(digits) >= match_digits:
                suffix = digits[-match_digits:]
                for source in sources:
                    found[source["model"]] = self._call_identify_search(
                        source,
                        Domain("phone_sanitized", "=like", f"%{suffix}")
                        | self._call_unsanitized_domain(
                            source,
                            suffix,
                            lambda record, raw: re.sub(r"\D", "", raw).endswith(suffix),
                        ),
                    )
        partners = found.get("res.partner", self.env["res.partner"])
        return self._call_identification_extend(
            {
                "records": found,
                "partners": partners,
                "best_partner": self._call_best_partner(partners),
            }
        )

    @api.model
    def _call_unsanitized_domain(self, source, digits, matches):
        """R9 (issue #112): records of ``source`` that have no
        ``phone_sanitized`` and whose own number fields match.

        Community computes ``phone_sanitized`` with the record's country, else
        with the company that is current when the record is saved. A record
        with no country saved while that company had no country (or another
        one) keeps it empty, so searching ``phone_sanitized`` alone never finds
        it. Here the raw numbers are read instead: candidates are the records
        whose number, without separators, contains ``digits`` (Community's
        ``phone_mobile_search``), kept when ``matches(record, raw)`` is true.
        The search runs with the user's rights, like the main one (R25).

        TODO(#112): R9 of specs/voip_oca_crm.md does not state this rule yet;
        the question asked on issue #112 is for a spec session to add it.

        :return: a domain on the source's model
        """
        Model = self.env[source["model"]]
        # Community reads a term starting with "00" as an international
        # prefix; leading zeros only widen the substring search, and
        # ``matches`` checks the whole number afterwards.
        term = digits.lstrip("0")
        if "phone_mobile_search" not in Model._fields or len(term) < 3:
            return Domain.FALSE
        fnames = [
            fname
            for fname in Model._phone_get_number_fields()
            if fname in Model._fields
        ]
        candidates = Model.search(
            Domain("phone_sanitized", "=", False)
            & Domain("phone_mobile_search", "like", term)
            & Domain(source.get("domain") or [])
        )
        ids = [
            record.id
            for record in candidates
            if any(record[fname] and matches(record, record[fname]) for fname in fnames)
        ]
        return Domain("id", "in", ids) if ids else Domain.FALSE

    @api.model
    def _call_identify_search(self, source, domain):
        Model = self.env[source["model"]]
        return Model.search(
            domain & Domain(source.get("domain") or []),
            order="write_date desc, id desc",
            limit=IDENTIFICATION_LIMIT,
        )

    @api.model
    def _call_best_partner(self, partners):
        """R10: the only partner, or the commercial partner shared by all and
        found among them; else none."""
        if len(partners) == 1:
            return partners
        commercial = partners.commercial_partner_id
        if len(commercial) == 1 and commercial in partners:
            return commercial
        return self.env["res.partner"]

    @api.model
    def _call_identification_link(self, identification):
        """R11: the record a call created by identification is linked to."""
        return identification["best_partner"]

    @api.model
    def _call_identification_format(self, identification):
        """What the widget receives (R23)."""
        return {
            "partners": [
                dict(
                    partner.format_partner(),
                    company=partner.parent_id.name or "",
                )
                for partner in identification["partners"]
            ],
            "best_partner_id": identification["best_partner"].id or False,
        }

    # ------------------------------------------------------------------
    # Linked record (R5, R29)
    # ------------------------------------------------------------------

    @api.model
    def _call_readable_record(self, res_model, res_id):
        """R29: the record, if it may be linked and the user can read it."""
        if not res_model or not res_id or res_model not in self.env:
            return None
        Model = self.env[res_model]
        if Model._transient or Model._abstract:
            return None
        try:
            res_id = int(res_id)
        except (TypeError, ValueError):
            return None
        record = Model.browse(res_id).exists()
        if not record or not record._filtered_access("read"):
            return None
        return record

    @api.model
    def _call_record_partner(self, record):
        """R5: the partner of a linked record."""
        if record._name == "res.partner":
            return record
        if "activity_main_partner_id" in record._fields:
            return record.activity_main_partner_id
        partner_field = record._fields.get("partner_id")
        if partner_field and partner_field.comodel_name == "res.partner":
            return record.partner_id
        return self.env["res.partner"]

    def _call_link_values(self, record):
        if not record:
            return {"res_model": False, "res_id": False, "record_name": False}
        return {
            "res_model": record._name,
            "res_id": record.id,
            "record_name": record.display_name,
        }

    # ------------------------------------------------------------------
    # ORM
    # ------------------------------------------------------------------

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if vals.get("state") in FINAL_STATES and not vals.get("outcome"):
                vals["outcome"] = self._call_default_outcome(
                    vals.get("type_call") or "outgoing",
                    vals["state"],
                    vals.get("sip_status_code"),
                )
            if "phone_e164" not in vals and vals.get("phone_number"):
                vals["phone_e164"] = self._call_normalise(vals["phone_number"])
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.su:
            forbidden = set(vals) - USER_EDITABLE_FIELDS
            if forbidden:
                raise AccessError(
                    self.env._(
                        "Only the outcome, the note, the contact and the linked "
                        "record of a call can be changed (%(fields)s).",
                        fields=", ".join(sorted(forbidden)),
                    )
                )
            if "res_model" in vals or "res_id" in vals:
                return self._call_user_write_link(vals)
        if vals.get("partner_id"):
            vals = dict(vals, candidate_partner_ids=[fields.Command.clear()])
        res = super().write(vals)
        if "outcome" in vals or "note" in vals:
            self._call_update_note()
        return res

    def _call_user_write_link(self, vals):
        """R29: links written by a user need read access to the record."""
        other = {k: v for k, v in vals.items() if k not in ("res_model", "res_id")}
        if other:
            self.write(other)
        for call in self:
            res_model = vals.get("res_model", call.res_model)
            res_id = vals.get("res_id", call.res_id)
            record = self._call_readable_record(res_model, res_id)
            call.sudo().write(call._call_link_values(record))
            if record and call.state in FINAL_STATES and not call.message_id:
                call._call_log_note()
        return True

    # ------------------------------------------------------------------
    # Softphone RPC
    # ------------------------------------------------------------------

    @api.model
    def create_call(self, values):
        """Create a call from the softphone (R5-R7, R9-R11, R15, R24, R26).

        Extra keys: ``res_model``, ``res_id``, ``activity_id``,
        ``sip_call_id``. Returns ``format_call()`` plus ``identification``.
        """
        values = dict(values)
        values["user_id"] = self.env.uid
        sip_call_id = values.get("sip_call_id")
        if sip_call_id:
            existing = self.search(
                [("user_id", "=", self.env.uid), ("sip_call_id", "=", sip_call_id)],
                limit=1,
            )
            if existing:
                return existing._call_format_full(
                    existing._call_identify(existing.phone_number)
                )
        res_model = values.pop("res_model", False)
        res_id = values.pop("res_id", False)
        activity_id = values.pop("activity_id", False)
        explicit_partner = self.env["res.partner"].browse(
            values.pop("partner_id", False) or []
        )
        if explicit_partner and not explicit_partner._filtered_access("read"):
            explicit_partner = self.env["res.partner"]

        activity = self.env["mail.activity"]
        if activity_id:
            activity = (
                self.env["mail.activity"]
                .with_context(active_test=False)
                .browse(int(activity_id))
                .exists()
            )
            if activity and activity._filtered_access("read"):
                res_model, res_id = activity.res_model, activity.res_id
                values.setdefault(
                    "activity_name",
                    activity.summary or activity.activity_type_id.name,
                )
            else:
                activity = self.env["mail.activity"]

        number = values.get("phone_number") or ""
        identification = self._call_identify(number)
        record = self._call_readable_record(res_model, res_id)
        if res_model or activity:
            # Click-to-call, widget or activity (R5-R7).
            partner = explicit_partner
            if not partner and record:
                partner = self._call_record_partner(record)
            if not partner and len(identification["partners"]) == 1:
                partner = identification["partners"]
        else:
            # Incoming and keypad calls are linked by identification (R11).
            partner = explicit_partner or identification["best_partner"]
            if not explicit_partner:
                record = self._call_identification_link(identification) or None
            elif not record:
                record = explicit_partner
        values.update(self._call_link_values(record))
        values["activity_id"] = activity.id
        if partner:
            values["partner_id"] = partner.id
        elif len(identification["partners"]) > 1:
            values["candidate_partner_ids"] = [
                fields.Command.set(identification["partners"].ids)
            ]
        values["phone_e164"] = self._call_normalise(number, record)
        if values.get("type_call", "outgoing") == "outgoing":
            values["dial_string"] = self.get_dial_string(
                number, values.get("pbx_id") or False
            )
        values.pop("company_id", None)
        data = super().create_call(values)
        call = self.browse(data["id"])
        if call.state in FINAL_STATES:
            call.sudo().end_date = call.end_date or fields.Datetime.now()
            call._call_log_note()
        return call._call_format_full(identification)

    def _call_format_full(self, identification):
        data = self.format_call()
        data["identification"] = self._call_identification_format(identification)
        return data

    def format_call(self):
        data = super().format_call()
        # voip_oca sends an empty recordset (serialised as the text
        # "res.partner()") when the call has no partner; the widget then stores
        # a partner without id. Send False instead.
        data["partner"] = self.partner_id.format_partner() if self.partner_id else False
        record = self._call_linked_record_sudo()
        data.update(
            {
                "phoneDisplay": self.phone_display or self.phone_number,
                "dialString": self.dial_string or False,
                "outcome": self.outcome or False,
                "note": self.note or "",
                "durationDisplay": self._call_duration_display(self.duration),
                "linkedRecord": record
                and {
                    "model": self.res_model,
                    "id": self.res_id,
                    "name": self.record_name or "",
                },
                "activityId": self.activity_id.id or False,
                "candidates": [
                    dict(p.format_partner(), company=p.parent_id.name or "")
                    for p in self.candidate_partner_ids._filtered_access("read")
                ],
                "partnerDefaults": {"default_phone": self.phone_display or ""},
            }
        )
        if self.state in FINAL_STATES:
            data["wrapUp"] = self._call_wrap_up_data()
        return data

    def _call_linked_record_sudo(self):
        if not self.res_model or not self.res_id or self.res_model not in self.env:
            return None
        record = self.env[self.res_model].sudo().browse(self.res_id).exists()
        return record or None

    def _call_wrap_up_data(self):
        """R18: what the wrap-up panel offers."""
        record = self._call_linked_record_sudo()
        activity = self.activity_id.sudo().with_context(active_test=False)
        call_type = self.env.ref(
            "mail.mail_activity_data_call", raise_if_not_found=False
        )
        followup_date = (
            call_type._get_date_deadline()
            if call_type
            else fields.Date.context_today(self)
        )
        return {
            "outcome": self.outcome or False,
            "outcomes": [
                [value, label]
                for value, label in self._fields["outcome"]._description_selection(
                    self.env
                )
            ],
            "activityActive": bool(activity and activity.active),
            "followupAllowed": bool(
                record
                and hasattr(record, "activity_schedule")
                and self.env[record._name].browse(record.id)._filtered_access("write")
            ),
            "followupDate": fields.Date.to_string(followup_date),
            "followupSummary": self.env._("Follow-up call"),
        }

    def _call_check_owner(self):
        """R30: softphone methods act only on the user's own calls."""
        if self.env.su:
            return
        for call in self:
            if call.user_id != self.env.user:
                raise AccessError(
                    self.env._("You can only operate your own calls from the phone.")
                )

    def accept_call(self):
        self._call_check_owner()
        if self.state not in FINAL_STATES:
            self.sudo().write({"start_date": fields.Datetime.now(), "state": "ongoing"})
        return self.format_call()

    def terminate_call(self):
        """R13: answered calls end ``terminated``; an outgoing call never
        answered is ``aborted``; an incoming one declined is ``rejected``."""
        self._call_check_owner()
        if self.state in FINAL_STATES:
            return self.format_call()
        if self.start_date:
            state = "terminated"
        elif self.type_call == "incoming":
            state = "rejected"
        else:
            state = "aborted"
        return self._call_finish(state)

    def reject_call(self):
        self._call_check_owner()
        if self.state in FINAL_STATES:
            return self.format_call()
        if self.start_date:
            return self._call_finish("terminated")
        return self._call_finish("rejected")

    def miss_call(self):
        """R13: the caller hung up before the user answered."""
        self._call_check_owner()
        if self.state in FINAL_STATES:
            return self.format_call()
        if self.start_date:
            return self._call_finish("terminated")
        return self._call_finish("missed")

    def fail_call(self, sip_status_code=0):
        """R13: the far end sent a final error response."""
        self._call_check_owner()
        if self.state in FINAL_STATES:
            return self.format_call()
        try:
            code = int(sip_status_code or 0)
        except (TypeError, ValueError):
            code = 0
        return self._call_finish("rejected", sip_status_code=code)

    def _call_finish(self, state, sip_status_code=0):
        self.ensure_one()
        self.sudo().write(
            {
                "state": state,
                "end_date": fields.Datetime.now(),
                "sip_status_code": sip_status_code,
                "outcome": self._call_default_outcome(
                    self.type_call, state, sip_status_code
                ),
            }
        )
        self._call_log_note()
        return self.format_call()

    @api.model
    def _call_default_outcome(self, type_call, state, sip_status_code=0):
        """R14."""
        if state == "terminated":
            return "answered"
        if type_call == "incoming":
            return "missed"
        if state == "aborted":
            return "no_answer"
        if state == "rejected":
            return SIP_CODE_OUTCOMES.get(sip_status_code or 0, "failed")
        return False

    def set_linked_record(self, res_model, res_id):
        """R23, R29, R34, R36: link the call to a record picked in the
        pop-up; picking a contact also makes it the partner (R11 rules)."""
        self.ensure_one()
        self._call_check_owner()
        record = self._call_readable_record(res_model, res_id)
        if not record:
            return self.format_call()
        values = {}
        if record._name == "res.partner":
            values["partner_id"] = record.id
            identification = {
                "records": {},
                "partners": record,
                "best_partner": record,
            }
            identification = self._call_identification_extend(identification)
            record = self._call_identification_link(identification) or record
        elif not self.partner_id:
            partner = self._call_record_partner(record)
            if partner:
                values["partner_id"] = partner.id
        values.update(self._call_link_values(record))
        values["phone_e164"] = self._call_normalise(self.phone_number, record)
        self.sudo().write(values)
        if self.state in FINAL_STATES and not self.message_id:
            self._call_log_note()
        return self.format_call()

    @api.model
    def _call_link_created_record(self, call_id, record):
        """R36: a record created from the pop-up (the call id is in the
        context) becomes the call's linked record. Only for the user's own
        call; anything else is ignored."""
        try:
            call = self.browse(int(call_id)).exists()
        except (TypeError, ValueError):
            return
        if not call or call.sudo().user_id != self.env.user:
            return
        call.set_linked_record(record._name, record.id)

    @api.model
    def _call_identification_extend(self, identification):
        """Hook: complete an identification built from a known partner."""
        return identification

    def save_wrap_up(
        self,
        outcome,
        note,
        mark_activity_done=False,
        followup_date=False,
        followup_summary=False,
    ):
        """R19-R21: store the wrap-up, update the chatter note, mark the
        activity done and schedule the follow-up."""
        self.ensure_one()
        self._call_check_owner()
        valid = dict(self._fields["outcome"]._description_selection(self.env))
        if outcome not in valid:
            raise UserError(self.env._("Unknown call outcome %s.", outcome))
        self.sudo().write({"outcome": outcome, "note": note or False})
        activity = self.activity_id.with_context(active_test=False)
        if mark_activity_done and activity and activity.active:
            activity.action_feedback(feedback=note or valid[outcome])
        record = self._call_readable_record(self.res_model, self.res_id)
        if followup_date and record and hasattr(record, "activity_schedule"):
            record.activity_schedule(
                "mail.mail_activity_data_call",
                date_deadline=fields.Date.to_date(followup_date),
                summary=followup_summary or self.env._("Follow-up call"),
                user_id=self.env.uid,
            )
        return self.format_call()

    # ------------------------------------------------------------------
    # Chatter note (R17, R19, R22)
    # ------------------------------------------------------------------

    def _call_note_body(self):
        self.ensure_one()
        user = self.user_id
        env = self.with_context(lang=user.lang or self.env.lang).env
        outcome_label = dict(self._fields["outcome"]._description_selection(env)).get(
            self.outcome, ""
        )
        params = {
            "number": self.phone_display or self.phone_number,
            "user": user.name,
            "duration": self._call_duration_display(self.duration),
            "outcome": outcome_label,
        }
        if self.type_call == "incoming":
            text = env._(
                "Incoming call from %(number)s to %(user)s, %(duration)s, %(outcome)s.",
                **params,
            )
        else:
            text = env._(
                "Outgoing call to %(number)s by %(user)s, %(duration)s, %(outcome)s.",
                **params,
            )
        body = Markup("<p>%s</p>") % text
        if self.note:
            body += Markup("<p>%s</p>") % self.note
        return body

    def _call_log_note(self):
        """R17: one internal note on the linked record, by the call's user."""
        for call in self.sudo():
            if call.message_id or call.state not in FINAL_STATES:
                continue
            record = call._call_linked_record_sudo()
            if not record or not hasattr(record, "_message_log"):
                continue
            message = record._message_log(
                body=call._call_note_body(),
                author_id=call.user_id.partner_id.id,
                message_type="comment",
            )
            call.message_id = message

    def _call_update_note(self):
        """R19, R22: replace the body of the call's note."""
        for call in self.sudo():
            message = call.message_id
            if not message or not message.model or message.model not in self.env:
                continue
            record = self.env[message.model].sudo().browse(message.res_id).exists()
            if not record:
                continue
            record._message_update_content(message, body=call._call_note_body())

    # ------------------------------------------------------------------
    # Views
    # ------------------------------------------------------------------

    def action_open_record(self):
        """R40: open the linked record."""
        self.ensure_one()
        record = self._call_readable_record(self.res_model, self.res_id)
        if not record:
            return False
        return {
            "type": "ir.actions.act_window",
            "res_model": record._name,
            "res_id": record.id,
            "views": [(False, "form")],
            "target": "current",
        }
