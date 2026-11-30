# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from lxml import etree
from markupsafe import Markup

from odoo import api, fields, models
from odoo.tools import email_normalize, escape_psql, format_datetime

from ..const import (
    CONSENT_LABEL_CLASS,
    CONSENT_TEXT_SIZE,
    FORM_PAGE_SIZE,
    PARAM_CONSENT_LIST,
    UTM_NOTE_VALUE_SIZE,
)

UTM_NOTE_KEYS = (
    ("source_id", "source"),
    ("medium_id", "medium"),
    ("campaign_id", "campaign"),
)


def _normalize_space(text):
    return " ".join((text or "").split())


class CrmLead(models.Model):
    _inherit = "crm.lead"

    # R75, R77: read-only, set only by the website form and by merges.
    marketing_consent = fields.Boolean("Marketing consent", readonly=True, copy=False)
    marketing_consent_date = fields.Datetime("Consent date", readonly=True, copy=False)
    marketing_consent_list_id = fields.Many2one(
        "mailing.list", "Consent list", readonly=True, copy=False, ondelete="set null"
    )
    marketing_consent_text = fields.Char(
        "Consent text", size=CONSENT_TEXT_SIZE, readonly=True, copy=False
    )
    # R73
    website_form_page = fields.Char("Form page", size=FORM_PAGE_SIZE, readonly=True)

    # ------------------------------------------------------------------
    # Website form (R71-R76)
    # ------------------------------------------------------------------

    @api.model
    def _lead_capture_prepare_values(self, values, private):
        """Set the lead's UTM values and form page before it is created.

        R72: for each of source, medium and campaign, an accepted UTM cookie
        wins (Community's default_get reads it), then the matching UTM record
        of the value in the page URL. R71: then the form's own source and
        campaign; the medium stays Community's "website".

        :return: the values, and the "Landing page UTM" line to add to the
            description when a URL value matched no record (or "")
        """
        values = dict(values)
        cookies = private["utm_cookies"]
        url_values = private["utm"]
        used, used_ids, unmatched = {}, set(), False
        for field, _key in UTM_NOTE_KEYS:
            if field in cookies:
                if field != "medium_id":
                    # Let Community's default_get fill it from the cookie.
                    values.pop(field, None)
                continue
            name = url_values.get(field)
            if not name:
                if field != "medium_id":
                    # The form's value, or nothing; never a refused cookie.
                    values[field] = values.get(field) or False
                continue
            used[field] = name
            record = self._lead_capture_match_utm(field, name)
            if record:
                values[field] = record.id
                used_ids.add(field)
            else:
                unmatched = True
                if field != "medium_id":
                    values[field] = values.get(field) or False
        if (
            "medium_id" not in cookies
            and (not values.get("medium_id") or private.get("utm_cookies_refused"))
            and "medium_id" not in used_ids
        ):
            values["medium_id"] = (
                self.env["utm.medium"]._fetch_or_create_utm_medium("website").id
            )
        values["website_form_page"] = private["form_page"] or False
        utm_note = ""
        if unmatched:
            utm_note = "Landing page UTM: " + ", ".join(
                f"{key}={used[field][:UTM_NOTE_VALUE_SIZE]}"
                for field, key in UTM_NOTE_KEYS
                if field in used
            )
        return values, utm_note

    @api.model
    def _lead_capture_match_utm(self, field, name):
        """R72: the existing UTM record with this name, case-insensitive and
        trimmed. Never creates one."""
        Model = self.env[self._fields[field].comodel_name].sudo()
        return Model.with_context(active_test=False).search(
            [("name", "=ilike", escape_psql(name.strip()))], order="id", limit=1
        )

    def _lead_capture_after_create(self, private, utm_note, website, lang):
        self.ensure_one()
        if utm_note:
            self.description = Markup(self.description or "") + Markup("<p>%s</p>") % (
                utm_note,
            )
        if private["consent"] and private["consent_list_id"]:
            self._lead_capture_record_consent(private, website, lang)

    def _lead_capture_record_consent(self, private, website, lang):
        """R75: subscribe the lead's email to the form's list and record the
        consent on the lead. R76: nothing happens when the box is not ticked."""
        mailing_list = (
            self.env["mailing.list"].sudo().browse(private["consent_list_id"]).exists()
        )
        email = email_normalize(self.email_from)
        if not mailing_list or not email:
            return
        Contact = self.env["mailing.contact"].sudo()
        contact = Contact.search(
            [("email_normalized", "=", email)], order="id", limit=1
        )
        if not contact:
            contact = Contact.create(
                {"name": self.contact_name or email, "email": self.email_from}
            )
        Subscription = self.env["mailing.subscription"].sudo()
        subscription = Subscription.search(
            [("contact_id", "=", contact.id), ("list_id", "=", mailing_list.id)],
            limit=1,
        )
        if not subscription:
            Subscription.create({"contact_id": contact.id, "list_id": mailing_list.id})
        elif subscription.opt_out:
            subscription.write({"opt_out": False, "opt_out_reason_id": False})
        blacklisted = bool(
            self.env["mail.blacklist"].sudo().search_count([("email", "=", email)])
        )
        consent_text = self._lead_capture_consent_text(
            mailing_list, website, private["consent_text"], private["form_page"]
        )
        now = fields.Datetime.now()
        self.write(
            {
                "marketing_consent": True,
                "marketing_consent_date": now,
                "marketing_consent_list_id": mailing_list.id,
                "marketing_consent_text": consent_text[:CONSENT_TEXT_SIZE],
            }
        )
        self._lead_capture_log_consent(email, mailing_list, now, blacklisted, website)

    def _lead_capture_log_consent(
        self, email, mailing_list, date, blacklisted, website
    ):
        lead = self.with_context(lang=website.default_lang_id.code or self.env.lang)
        env = lead.env
        body = Markup(
            "<p>%s</p><ul><li>%s</li><li>%s</li><li>%s</li><li>%s</li></ul>"
        ) % (
            env._("Marketing consent given on the website form."),
            env._("Email: %(email)s", email=email),
            env._(
                "Consent date: %(date)s (UTC)",
                date=format_datetime(
                    env, date, tz="UTC", dt_format="yyyy-MM-dd HH:mm:ss"
                ),
            ),
            env._("Consent list: %(list)s", list=mailing_list.name),
            env._("Consent text: %(text)s", text=lead.marketing_consent_text),
        )
        if blacklisted:
            body += Markup("<p>%s</p>") % env._(
                "This email address is on the blacklist. It was subscribed to the "
                "list, but the blacklist entry was kept, so mass mailings are not "
                "sent to it until someone removes that entry."
            )
        lead._message_log(body=body)

    # ------------------------------------------------------------------
    # Consent text (R75)
    # ------------------------------------------------------------------

    @api.model
    def _lead_capture_consent_text(self, mailing_list, website, submitted, form_page):
        """The consent label as the visitor saw it, if it is one of the saved
        translations of the form's label; else the saved label in the website's
        default language."""
        labels_by_view = self._lead_capture_saved_labels(
            mailing_list, website, form_page
        )
        default_lang = website.default_lang_id.code or "en_US"
        if labels_by_view:
            accepted = {label for labels in labels_by_view for label in labels.values()}
            first = labels_by_view[0]
            default = (
                first.get(default_lang)
                or first.get("en_US")
                or next(iter(first.values()))
            )
        else:
            # The form is not in a view we can read (for example in a product
            # description): only the module's own label is known.
            langs = website.language_ids.mapped("code") or [default_lang]
            translations = {
                code: self.with_context(lang=code).env._(
                    "Send me news and offers by email. I can unsubscribe at any time."
                )
                for code in langs
            }
            accepted = set(translations.values())
            default = translations.get(default_lang) or next(iter(accepted))
        submitted = _normalize_space(submitted)
        return submitted if submitted and submitted in accepted else default

    @api.model
    def _lead_capture_saved_labels(self, mailing_list, website, form_page):
        """Saved consent labels of forms on this list, one {lang: label} dict
        per view, the view of the form's page first."""
        self.env.cr.execute(
            "SELECT id, arch_db FROM ir_ui_view WHERE arch_db::text LIKE %s",
            [f"%{PARAM_CONSENT_LIST}%"],
        )
        arch_by_view = dict(self.env.cr.fetchall())
        views = (
            self.env["ir.ui.view"]
            .sudo()
            .browse(list(arch_by_view))
            .filtered(
                lambda v: v.active and v.website_id in (website, website.browse())
            )
        )
        page_view = self._lead_capture_page_view(website, form_page)
        views = views.sorted(lambda v: (v != page_view, not v.website_id, v.id))
        result = []
        for view in views:
            labels = {}
            for lang, arch in (arch_by_view[view.id] or {}).items():
                label = self._lead_capture_label_in_arch(arch, mailing_list)
                if label:
                    labels[lang] = label
            if labels:
                result.append(labels)
        return result

    @api.model
    def _lead_capture_page_view(self, website, form_page):
        path = form_page or ""
        parts = path.split("/")
        url_codes = website.language_ids.mapped("url_code")
        if len(parts) > 2 and parts[1] in url_codes:
            path = "/" + "/".join(parts[2:])
        page = (
            self.env["website.page"]
            .sudo()
            .search(
                [("url", "=", path)] + website.website_domain(),
                order="website_id asc, id",
                limit=1,
            )
        )
        return page.view_id

    @api.model
    def _lead_capture_label_in_arch(self, arch, mailing_list):
        try:
            root = etree.fromstring(arch.encode())
        except etree.XMLSyntaxError:
            root = etree.fromstring(arch, etree.HTMLParser())
        if root is None:
            return ""
        for form in root.iter("form"):
            if not form.xpath(
                ".//input[@name=$name and @value=$value]",
                name=PARAM_CONSENT_LIST,
                value=str(mailing_list.id),
            ):
                continue
            for label in form.xpath(
                ".//*[contains(concat(' ', normalize-space(@class), ' '), $cls)]",
                cls=f" {CONSENT_LABEL_CLASS} ",
            ):
                text = _normalize_space("".join(label.itertext()))
                if text:
                    return text
        return ""

    # ------------------------------------------------------------------
    # Merge (R82)
    # ------------------------------------------------------------------

    def _merge_get_fields_specific(self):
        fields_info = super()._merge_get_fields_specific()

        def earliest_consent(leads):
            consented = leads.filtered("marketing_consent")
            return consented.sorted(
                lambda lead: (
                    lead.marketing_consent_date or fields.Datetime.now(),
                    lead.id,
                )
            )[:1]

        fields_info.update(
            {
                "marketing_consent": lambda fname, leads: bool(earliest_consent(leads)),
                "marketing_consent_date": lambda fname, leads: (
                    earliest_consent(leads).marketing_consent_date
                ),
                "marketing_consent_list_id": lambda fname, leads: (
                    earliest_consent(leads).marketing_consent_list_id.id
                ),
                "marketing_consent_text": lambda fname, leads: (
                    earliest_consent(leads).marketing_consent_text
                ),
                "website_form_page": lambda fname, leads: next(
                    (
                        lead.website_form_page
                        for lead in leads
                        if lead.website_form_page
                    ),
                    False,
                ),
            }
        )
        return fields_info
