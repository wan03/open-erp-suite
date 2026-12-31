# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models
from odoo.tools.misc import get_lang

from .resource_booking import TEMPLATES


class MailTemplate(models.Model):
    _inherit = "mail.template"

    def _booking_mail_kind(self):
        """The kind of booking email (R56) this template is, or None.

        A template that uses ``booking_mail`` and is not one of the four, such
        as a duplicate, counts as a confirmation. So does each of the four on a
        first install: Community checks it when it is created, before it gets
        its XML id (issue #242).
        """
        self.ensure_one()
        if self.model != "resource.booking":
            return None
        for kind, xmlid in TEMPLATES.items():
            if self == self.env.ref(xmlid, raise_if_not_found=False):
                return kind
        if any(
            "booking_mail" in str(self[fname] or "")
            for fname in self._get_dynamic_field_names()
        ):
            return "confirmation"
        return None

    def _render_field(self, field, res_ids, *args, add_context=None, **kwargs):
        """The booking templates show ``booking_mail``, the values that
        ``resource.booking._booking_send_email`` gives them (R57-R63).

        Community also renders a template without them: on the first booking
        when the template is saved (module install and update), in the
        preview and in the email composer. Then compute them here, for each
        booking, so that the template renders the same way (issue #242).
        """
        kind = self._booking_mail_kind() if len(self) == 1 else None
        if not kind or "booking_mail" in (add_context or {}):
            return super()._render_field(
                field, res_ids, *args, add_context=add_context, **kwargs
            )
        bookings = self.env["resource.booking"].browse(res_ids).exists()
        bookings.check_access("read")
        langs = self._booking_mail_langs(field, bookings, kwargs)
        result = dict.fromkeys(res_ids, "")
        for booking in bookings:
            lang = langs.get(booking.id) or get_lang(self.env).code
            values = (
                booking.sudo().with_context(lang=lang)._booking_mail_values(kind, lang)
            )
            result.update(
                super()._render_field(
                    field,
                    booking.ids,
                    *args,
                    add_context={**(add_context or {}), "booking_mail": values},
                    **kwargs,
                )
            )
        return result

    def _booking_mail_langs(self, field, bookings, kwargs):
        """The language each booking's email is rendered in, as
        ``_render_field`` chooses it."""
        if kwargs.get("compute_lang") and field != "lang":
            return self._render_lang(bookings.ids)
        if kwargs.get("res_ids_lang"):
            return kwargs["res_ids_lang"]
        lang = kwargs.get("set_lang") or self.env.context.get("lang")
        return dict.fromkeys(bookings.ids, lang)
