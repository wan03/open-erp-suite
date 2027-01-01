# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""Suggestions on opportunities (spec crm_lead_suggestion section F)."""

import copy
import re
from datetime import timedelta

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import html2plaintext
from odoo.tools.misc import format_datetime

from odoo.addons.language_model_provider.tools.masking import Masker
from odoo.addons.language_model_provider.tools.request import (
    LanguageModelError,
    LanguageModelRequest,
)

from . import prompt
from .res_company import PERSONAL_FIELDS, SENDABLE_FIELDS

GROUP = "crm_lead_suggestion.group_lead_suggestion_user"
PURPOSE = "crm_lead_suggestion"
# R113 step 2: the first key of the advisory lock.
LOCK_KEY = "crm_lead_suggestion"
# R112
MESSAGE_TYPES = ("email", "comment", "email_outgoing")
BREAKS_RE = re.compile(r"\n{3,}")
LINE_BREAK_RE = re.compile(r"\r\n|\r|\n")
CUT_MARK = " […]"


def text_to_html(text):
    """R152, R153: plain text as one HTML paragraph: escaped, line breaks as
    ``<br/>``, links not made clickable."""
    lines = LINE_BREAK_RE.split(text or "")
    return Markup("<p>%s</p>") % Markup("<br/>").join(escape(line) for line in lines)


def language_short(code, default="es"):
    """R115: ``es`` for ``es*``, ``en`` for ``en*``, else ``default``."""
    code = (code or "").lower()
    if code.startswith("es"):
        return "es"
    if code.startswith("en"):
        return "en"
    return default


# R111: how each kind of value is written, for the field types of R122.
def _text_value(lead, field, value):
    return value or ""


def _html_value(lead, field, value):
    return html2plaintext(value or "", include_references=False).strip()


def _many2one_value(lead, field, value):
    return (value.display_name or "") if value else ""


def _many2many_value(lead, field, value):
    return ", ".join(name for name in value.mapped("display_name") if name)


def _monetary_value(lead, field, value):
    currency = lead[field.get_currency_field(lead)]
    if not currency:
        return f"{value:g}"
    return f"{value:.{currency.decimal_places}f} {currency.name}"


def _float_value(lead, field, value):
    # TODO(question 1 of issue #259): a number is never "empty", so 0 is sent;
    # Odoo does not tell an empty number from 0.
    return f"{value:g}"


def _selection_value(lead, field, value):
    """The English label of the value."""
    if not value:
        return ""
    labels = dict(field._description_selection(lead.with_context(lang="en_US").env))
    return labels.get(value) or value


def _date_value(lead, field, value):
    return value.isoformat() if value else ""


VALUE_FORMATTERS = {
    "char": _text_value,
    "text": _text_value,
    "html": _html_value,
    "many2one": _many2one_value,
    "many2many": _many2many_value,
    "monetary": _monetary_value,
    "float": _float_value,
    "selection": _selection_value,
    "date": _date_value,
}


class CrmLead(models.Model):
    _inherit = "crm.lead"

    suggestion_ids = fields.One2many(
        "crm.lead.suggestion", "lead_id", string="Suggestions"
    )
    suggestion_id = fields.Many2one(
        "crm.lead.suggestion",
        string="Latest suggestion",
        compute="_compute_suggestion_id",
    )
    suggestion_visible = fields.Boolean(
        string="Suggestions available",
        compute="_compute_suggestion_visible",
    )
    suggestion_stale = fields.Boolean(
        string="Suggestion out of date",
        compute="_compute_suggestion_stale",
    )
    suggestion_can_regenerate = fields.Boolean(
        string="Can generate again",
        compute="_compute_suggestion_stale",
    )
    suggestion_header = fields.Char(
        string="About the suggestion",
        compute="_compute_suggestion_texts",
    )
    # R151: editable in place, saved with the lead form; they write the latest
    # suggestion (plain text only, R135).
    suggestion_next_step = fields.Text(
        string="Next step",
        compute="_compute_suggestion_texts",
        inverse="_inverse_suggestion_next_step",
    )
    suggestion_summary = fields.Text(
        string="Summary of the conversation",
        compute="_compute_suggestion_texts",
        inverse="_inverse_suggestion_summary",
    )
    suggestion_reply = fields.Text(
        string="Draft reply",
        compute="_compute_suggestion_texts",
        inverse="_inverse_suggestion_reply",
    )

    # -- fields ----------------------------------------------------------------

    @api.depends("suggestion_ids.date")
    def _compute_suggestion_id(self):
        """R150: the latest suggestion by date, then id."""
        Suggestion = self.env["crm.lead.suggestion"]
        readable = Suggestion.has_access("read")
        for lead in self:
            latest = Suggestion
            if readable and lead._origin.id:
                latest = Suggestion.search(
                    [("lead_id", "=", lead._origin.id)],
                    order="date desc, id desc",
                    limit=1,
                )
            lead.suggestion_id = latest

    @api.depends("type", "company_id")
    @api.depends_context("uid", "company")
    def _compute_suggestion_visible(self):
        for lead in self:
            lead.suggestion_visible = lead._suggestion_allowed()

    @api.depends(
        "suggestion_ids.input_hash", "suggestion_ids.date", "type", "company_id"
    )
    @api.depends_context("uid", "company")
    def _compute_suggestion_stale(self):
        """R138: the latest suggestion's input hash differs from the one the
        current data gives; R137: "Generate again" is offered only when it
        does not."""
        for lead in self:
            stale = False
            latest = lead.suggestion_id
            origin = lead._origin
            if latest and origin.id and lead.suggestion_visible:
                provider = origin._suggestion_provider()
                if provider:
                    built = origin._suggestion_build(provider)
                    stale = built["input_hash"] != latest.input_hash
            lead.suggestion_stale = stale
            company = lead._suggestion_company().sudo()
            lead.suggestion_can_regenerate = bool(
                latest and not stale and company.lead_suggestion_allow_regenerate
            )

    @api.depends(
        "suggestion_ids.next_step",
        "suggestion_ids.summary",
        "suggestion_ids.reply",
        "suggestion_ids.date",
    )
    @api.depends_context("lang", "tz")
    def _compute_suggestion_texts(self):
        for lead in self:
            latest = lead.suggestion_id
            lead.suggestion_next_step = latest.next_step
            lead.suggestion_summary = latest.summary
            lead.suggestion_reply = latest.reply
            if latest:
                lead.suggestion_header = self.env._(
                    "Text generated automatically by %(model)s (%(provider)s) on "
                    "%(date)s. Please review it before using it.",
                    model=latest.model_name or "",
                    provider=latest.provider_id.sudo().name or "",
                    date=format_datetime(self.env, latest.date, dt_format="short"),
                )
            else:
                lead.suggestion_header = self.env._(
                    "There are no suggestions for this opportunity yet."
                )

    def _inverse_suggestion_next_step(self):
        self._suggestion_write_text("suggestion_next_step", "next_step")

    def _inverse_suggestion_summary(self):
        self._suggestion_write_text("suggestion_summary", "summary")

    def _inverse_suggestion_reply(self):
        self._suggestion_write_text("suggestion_reply", "reply")

    def _suggestion_write_text(self, lead_field, suggestion_field):
        """R150, R151: the user of R123 who can write the lead edits the
        latest suggestion's text. The input hash does not change."""
        for lead in self:
            latest = lead.suggestion_id
            if not latest:
                continue
            value = lead[lead_field] or False
            if value == (latest[suggestion_field] or False):
                continue
            lead._suggestion_check_use()
            lead.check_access("write")
            latest.sudo().write({suggestion_field: value})

    # -- who and where (R5, R110, R123) ---------------------------------------

    def _suggestion_company(self):
        """R5: the lead's company, or the user's current company."""
        self.ensure_one()
        return self.company_id or self.env.company

    def _suggestion_allowed(self):
        """R110: an opportunity, of a company with the suggestions on, and a
        user of the group of R123."""
        self.ensure_one()
        return bool(
            self.type == "opportunity"
            and self.env.user.has_group(GROUP)
            and self._suggestion_company().sudo().lead_suggestion_enabled
        )

    def _suggestion_check_use(self):
        """R113 step 1: the conditions of R110, else an access error."""
        self.ensure_one()
        self.check_access("read")
        if not self._suggestion_allowed():
            raise AccessError(
                self.env._("Suggestions are not available on this opportunity.")
            )

    def _suggestion_provider(self):
        """The company's provider, seen by the current user (R12)."""
        self.ensure_one()
        provider = self._suggestion_company().sudo().lead_suggestion_provider_id
        return provider.with_env(self.env)

    def _suggestion_try_lock(self):
        """R113 step 2: one generation at a time per opportunity."""
        self.ensure_one()
        self.env.cr.execute(
            "SELECT pg_try_advisory_xact_lock(hashtext(%s), %s)",
            [LOCK_KEY, self.id],
        )
        return bool(self.env.cr.fetchone()[0])

    def _suggestion_block(self, provider):
        """R113 steps 3 and 4: None, or ``(reason, message)``."""
        self.ensure_one()
        lead = self.sudo()
        company = self._suggestion_company().sudo()
        partner = lead.partner_id
        excluded_message = self.env._(
            "This contact asked not to be processed with language models. "
            "Nothing was sent."
        )
        if partner and partner._language_model_is_excluded():
            return "excluded", excluded_message
        if company.lead_suggestion_mailing_optout and (
            lead.is_blacklisted
            or lead.partner_is_blacklisted
            or lead.phone_sanitized_blacklisted
        ):
            return "mailing_optout", excluded_message
        reason = company._language_model_partner_block(partner, provider)
        if not reason:
            return None
        messages = {
            "excluded": excluded_message,
            "no_consent": self.env._(
                "The contact has not given consent. Nothing was sent."
            ),
            "transfer_not_allowed": self.env._(
                "Your company does not allow sending data to services in another "
                "country."
            ),
            "transfer_no_consent": self.env._(
                "The contact did not authorise sending their data to another "
                "country. Nothing was sent."
            ),
        }
        return reason, messages[reason]

    # -- what is sent (R111 to R115, R130 to R136, R141) ----------------------

    def _suggestion_languages(self):
        """R115: (language of next step and summary, language of the reply)."""
        self.ensure_one()
        lead = self.sudo()
        company = self._suggestion_company().sudo()
        user_lang = language_short(self.env.user.lang)
        customer = lead.lang_code or lead.partner_id.lang
        reply_lang = language_short(
            customer, default=company.lead_suggestion_default_reply_lang or "es"
        )
        return user_lang, reply_lang

    def _suggestion_masker(self, authors):
        """R114: the values masked in one request, in the spec's order."""
        self.ensure_one()
        lead = self.sudo()
        partner = lead.partner_id
        commercial = partner.commercial_partner_id
        masker = Masker()
        masker.add_person(lead.contact_name)
        if partner and not partner.is_company:
            masker.add_person(partner.name)
        masker.add_person(lead.user_id.name)
        for author in authors:
            masker.add_person(author.name)
        masker.add_company(lead.partner_name)
        if commercial and commercial.is_company:
            masker.add_company(commercial.name)
        masker.add_email(lead.email_from)
        masker.add_email(partner.email)
        masker.add_phone(lead.phone)
        masker.add_phone(partner.phone)
        masker.add_identifier(partner.vat)
        masker.add_identifier(commercial.vat)
        return masker

    def _suggestion_field_names(self):
        """R111, R122: the fields to send, in the order of the spec's table."""
        self.ensure_one()
        company = self._suggestion_company().sudo()
        chosen = set(company.lead_suggestion_field_ids.mapped("name"))
        names = [name for name in SENDABLE_FIELDS if name in chosen]
        if company.language_model_personal_data_basis != "dissociated":
            personal = set(company.lead_suggestion_personal_field_ids.mapped("name"))
            names += [name for name in PERSONAL_FIELDS if name in personal]
        return [name for name in names if name in self._fields]

    def _suggestion_value(self, name):
        """R111: the text of one field's value, or "" when it is empty."""
        self.ensure_one()
        lead = self.sudo()
        field = lead._fields[name]
        value = lead[name]
        formatter = VALUE_FORMATTERS.get(field.type)
        if formatter:
            return formatter(lead, field, value)
        return str(value) if value else ""

    @staticmethod
    def _suggestion_plain(body):
        """R112: a message's text."""
        text = html2plaintext(body or "", include_references=False).strip()
        return BREAKS_RE.sub("\n\n", text)

    def _suggestion_candidate_messages(self):
        """R112: the latest messages that may be sent, newest first, with their
        texts."""
        self.ensure_one()
        company = self._suggestion_company().sudo()
        if not company.lead_suggestion_send_messages:
            return []
        note = self.env.ref("mail.mt_note")
        messages = (
            self.env["mail.message"]
            .sudo()
            .search(
                [
                    ("model", "=", "crm.lead"),
                    ("res_id", "=", self.id),
                    ("message_type", "in", MESSAGE_TYPES),
                ],
                order="date desc, id desc",
            )
        )
        candidates = []
        for message in messages:
            if not company.lead_suggestion_include_notes and (
                message.subtype_id == note or message.is_internal
            ):
                continue
            text = self._suggestion_plain(message.body)
            if not text:
                continue
            candidates.append((message, text))
            if len(candidates) >= company.lead_suggestion_max_messages:
                break
        return candidates

    @staticmethod
    def _suggestion_sender(message):
        """R112: ``us`` for an internal user's message, else ``customer``."""
        users = message.author_id.sudo().user_ids
        return "us" if any(user._is_internal() for user in users) else "customer"

    def _suggestion_build(self, provider):
        """R113 step 5: the request, and what the answer needs (the masker and
        the reply's language). Sends nothing and writes nothing."""
        self.ensure_one()
        company = self._suggestion_company().sudo()
        provider = provider.sudo()
        candidates = list(reversed(self._suggestion_candidate_messages()))
        masked = company._lead_suggestion_masking()
        masker = (
            self._suggestion_masker([message.author_id for message, _ in candidates])
            if masked
            else None
        )

        def clean(text):
            # R141 first, then R114. Masking comes before the cut of R112, so that a
            # cut never leaves half an address unmasked (TODO: question 2 of issue
            # #259).
            text = prompt.neutralize(text)
            return masker.mask(text) if masker else text

        data_lines = []
        fields_sent = []
        for name in self._suggestion_field_names():
            value = self._suggestion_value(name)
            if not value:
                continue
            data_lines.append(f"{name}: {clean(value)}")
            fields_sent.append(name)

        max_chars = company.lead_suggestion_max_message_chars
        entries = []
        for message, text in candidates:
            text = clean(text)
            if len(text) > max_chars:
                text = text[:max_chars] + CUT_MARK
            attachments = []
            if company.lead_suggestion_attachment_names:
                attachments = [
                    f"[attachment: {clean(attachment.name or '')}]"
                    for attachment in message.sudo().attachment_ids
                ]
            entries.append([message, text, attachments])
        while entries and (
            sum(len(entry[1]) for entry in entries)
            > company.lead_suggestion_max_total_chars
        ):
            entries.pop(0)
        conversation = [
            (
                prompt.message_header(
                    number,
                    message.date,
                    self._suggestion_sender(message),
                    message.message_type,
                ),
                [text, *attachments],
            )
            for number, (message, text, attachments) in enumerate(entries, start=1)
        ]

        user_lang, reply_lang = self._suggestion_languages()
        system_text = prompt.system_text(user_lang, reply_lang)
        user_text = prompt.user_text(data_lines, conversation)
        input_hash = prompt.input_hash(provider, system_text, user_text)
        request = LanguageModelRequest(
            purpose=PURPOSE,
            res_model=self._name,
            res_id=self.id,
            system_text=system_text,
            user_text=user_text,
            json_schema=copy.deepcopy(prompt.JSON_SCHEMA),
            schema_name=prompt.SCHEMA_NAME,
            fields_sent=tuple(fields_sent),
            message_count=len(conversation),
            masked=bool(masker),
            request_hash=input_hash,
        )
        return {
            "request": request,
            "masker": masker,
            "input_hash": input_hash,
            "reply_lang": reply_lang,
            "user_lang": user_lang,
        }

    def _suggestion_bare_request(self):
        """The request of a log row written before anything is built (R51)."""
        self.ensure_one()
        return LanguageModelRequest(
            purpose=PURPOSE,
            res_model=self._name,
            res_id=self.id,
            system_text="",
            user_text="",
        )

    # -- buttons (R113, R117, R137) ------------------------------------------

    def _suggestion_notify(self, notification_type, message, reload=False):
        """R117: a notification instead of an exception."""
        params = {"type": notification_type, "message": message, "sticky": False}
        if reload:
            params["next"] = {"type": "ir.actions.client", "tag": "soft_reload"}
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": params,
        }

    def action_suggestion_generate(self):
        """R113: "Generate suggestions"."""
        self.ensure_one()
        return self._suggestion_generate(reuse=True)

    def action_suggestion_regenerate(self):
        """R137: "Generate again", skipping the reuse check."""
        self.ensure_one()
        self._suggestion_check_use()
        company = self._suggestion_company().sudo()
        if not company.lead_suggestion_allow_regenerate:
            raise UserError(
                self.env._("Generating again with the same data is not allowed.")
            )
        return self._suggestion_generate(reuse=False)

    def _suggestion_generate(self, reuse=True):
        self.ensure_one()
        # Step 1.
        self._suggestion_check_use()
        # Step 2.
        if not self._suggestion_try_lock():
            return self._suggestion_notify(
                "warning",
                self.env._(
                    "Suggestions are already being generated for this opportunity."
                ),
            )
        company = self._suggestion_company()
        provider = self._suggestion_provider()
        if not provider:
            raise UserError(self.env._("Choose a provider."))
        # Steps 3 and 4.
        block = self._suggestion_block(provider)
        if block:
            reason, message = block
            provider._log_without_call(
                self._suggestion_bare_request(),
                "excluded",
                reason=reason,
                company=company,
            )
            return self._suggestion_notify("warning", message)
        # Step 5.
        built = self._suggestion_build(provider)
        request = built["request"]
        # Step 6.
        latest = self.suggestion_id.sudo()
        reuse_days = company.sudo().lead_suggestion_reuse_days
        if (
            reuse
            and reuse_days
            and latest
            and latest.input_hash == built["input_hash"]
            and latest.date > fields.Datetime.now() - timedelta(days=reuse_days)
        ):
            provider._log_without_call(request, "cache", company=company)
            return self._suggestion_notify(
                "info",
                self.env._(
                    "The data has not changed since the last suggestion; the same "
                    "one is shown."
                ),
            )
        # Step 7: the provider writes the log row itself.
        try:
            result = provider._generate(request, company=company)
        except LanguageModelError as error:
            return self._suggestion_notify("warning", error.user_message(self.env))
        # R133
        texts = prompt.parse_answer(result.text)
        if texts is None:
            kind = "truncated" if result.finish_reason == "length" else "bad_response"
            result.log.sudo().write({"status": "error", "error_kind": kind})
            return self._suggestion_notify(
                "warning", LanguageModelError(kind).user_message(self.env)
            )
        masker = built["masker"]
        values = {}
        for key, text in texts.items():
            text = text.strip()
            if masker:
                text = masker.unmask(text)
            values[key] = text[: prompt.MAX_TEXT_CHARS]
        # R134: the only records written are the suggestion and the log row.
        self.env["crm.lead.suggestion"].sudo().create(
            {
                "lead_id": self.id,
                "company_id": company.id,
                "user_id": self.env.user.id,
                "date": fields.Datetime.now(),
                "provider_id": provider.id,
                "model_name": provider.sudo().model_name,
                "prompt_version": prompt.PROMPT_VERSION,
                "input_hash": built["input_hash"],
                "request_log_id": result.log.id,
                "next_step": values["next_step"],
                "summary": values["summary"],
                "reply": values["reply"],
                "reply_lang": built["reply_lang"],
            }
        )
        self.invalidate_recordset(
            [
                "suggestion_id",
                "suggestion_stale",
                "suggestion_can_regenerate",
                "suggestion_next_step",
                "suggestion_summary",
                "suggestion_reply",
                "suggestion_header",
            ]
        )
        return self._suggestion_notify(
            "success", self.env._("Suggestions ready."), reload=True
        )

    def action_suggestion_preview(self):
        """R116: "Preview what will be sent". Sends nothing, logs nothing."""
        self.ensure_one()
        self._suggestion_check_use()
        provider = self._suggestion_provider()
        if not provider:
            raise UserError(self.env._("Choose a provider."))
        sudo_provider = provider.sudo()
        env = self.env
        locations = dict(sudo_provider._fields["location"]._description_selection(env))
        values = {
            "lead_id": self.id,
            "provider_name": sudo_provider.name,
            "location_label": locations.get(sudo_provider.location, ""),
        }
        block = self._suggestion_block(provider)
        if block:
            values["blocked_message"] = block[1]
        else:
            built = self._suggestion_build(provider)
            request = built["request"]
            labels = [
                self._fields[name]._description_string(env)
                for name in request.fields_sent
            ]
            values.update(
                {
                    "field_labels": "\n".join(labels),
                    "message_count": request.message_count,
                    "masked": request.masked,
                    "system_text": request.system_text,
                    "user_text": request.user_text,
                }
            )
        preview = self.env["crm.lead.suggestion.preview"].create(values)
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("What will be sent"),
            "res_model": preview._name,
            "res_id": preview.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
        }

    def _suggestion_latest_or_raise(self):
        self.ensure_one()
        self._suggestion_check_use()
        latest = self.suggestion_id
        if not latest:
            raise UserError(self.env._("There is no suggestion yet."))
        return latest

    def action_suggestion_use_reply(self):
        """R152: open the mail composer with the draft. Nothing is sent until
        the user presses its send button."""
        self.ensure_one()
        latest = self._suggestion_latest_or_raise()
        company = self._suggestion_company().sudo()
        body = text_to_html(latest.reply)
        if company.lead_suggestion_disclosure == "footer":
            notice = company._lead_suggestion_disclosure_for(latest.reply_lang or "es")
            body += Markup("<p>%s</p>") % notice
        latest.sudo().reply_used = True
        context = {
            "default_model": self._name,
            "default_res_ids": [self.id],
            "default_composition_mode": "comment",
            "default_subtype_xmlid": "mail.mt_comment",
            "default_template_id": False,
            "default_body": str(body),
        }
        if self.partner_id:
            context["default_partner_ids"] = [self.partner_id.id]
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Reply"),
            "res_model": "mail.compose.message",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": context,
        }

    def action_suggestion_create_activity(self):
        """R153: open an activity form with the next step. The activity exists
        only once the user saves it."""
        self.ensure_one()
        latest = self._suggestion_latest_or_raise()
        next_step = (latest.next_step or "").strip()
        summary = (LINE_BREAK_RE.split(next_step) or [""])[0][:80]
        latest.sudo().activity_created = True
        view = self.env.ref("mail.mail_activity_view_form_popup")
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Schedule an activity"),
            "res_model": "mail.activity",
            "view_mode": "form",
            "views": [(view.id, "form")],
            "target": "new",
            "context": {
                "default_res_model_id": self.env["ir.model"]._get_id(self._name),
                "default_res_model": self._name,
                "default_res_id": self.id,
                "default_activity_type_id": self.env.ref(
                    "mail.mail_activity_data_todo"
                ).id,
                "default_summary": summary,
                "default_note": str(text_to_html(next_step)),
                "default_user_id": (self.user_id or self.env.user).id,
            },
        }

    def action_suggestion_useful(self):
        """R154: "Useful"."""
        self.ensure_one()
        latest = self._suggestion_latest_or_raise()
        latest._set_feedback("useful")
        return self._suggestion_notify("success", self.env._("Rating saved."))

    def action_suggestion_not_useful(self):
        """R154: "Not useful" opens a dialog for the reason."""
        self.ensure_one()
        latest = self._suggestion_latest_or_raise()
        return {
            "type": "ir.actions.act_window",
            "name": self.env._("Not useful"),
            "res_model": "crm.lead.suggestion.feedback",
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "context": {"default_suggestion_id": latest.id},
        }
