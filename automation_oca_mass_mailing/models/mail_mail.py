# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from markupsafe import Markup

from odoo import models, tools

# Local links that are never shortened: Community's mailings skip the same
# ones. The unsubscribe placeholder must reach ``_prepare_outgoing_list``
# intact, where it is replaced by the recipient's own opt-out link (R44).
SHORTEN_BLACKLIST = ["/unsubscribe_from_list", "/view", "/cards"]
# Context key read by ``mail.render.mixin._shorten_links``: extra local links
# to leave alone. automation_oca shortens every link of the body at sending
# time, with no skip list of its own.
SHORTEN_SKIP_KEY = "automation_shorten_skip"
UNSUBSCRIBE_PLACEHOLDER = "/unsubscribe_from_list"


class MailMail(models.Model):
    _inherit = "mail.mail"

    def _is_automation_email(self):
        """An email sent by an email participant step. It has no
        ``mailing_id`` (R34), so Community's mailing code skips it."""
        self.ensure_one()
        return bool(self.automation_record_step_id and not self.mailing_id)

    def _prepare_outgoing_body(self):
        if not self._is_automation_email():
            return super()._prepare_outgoing_body()
        return super(
            MailMail, self.with_context(**{SHORTEN_SKIP_KEY: SHORTEN_BLACKLIST})
        )._prepare_outgoing_body()

    def _prepare_outgoing_list(self, mail_server=False, doc_to_followers=None):
        """R44: Community's unsubscribe header and opt-out link, for the step
        mailing of the email's trace. Community adds them only to emails that
        have a ``mailing_id``, which automation emails keep empty (R34)."""
        email_list = super()._prepare_outgoing_list(
            mail_server=mail_server, doc_to_followers=doc_to_followers
        )
        if not self.res_id or not self.model or not self._is_automation_email():
            return email_list
        mailing = self.sudo().mailing_trace_ids.mass_mailing_id[:1]
        if not mailing:
            return email_list
        recipient = self.env[self.model].browse(self.res_id)
        base_url = recipient.get_base_url()
        mailing = mailing.with_context(mailing_recipient_record=recipient)
        placeholder = f"{base_url}{UNSUBSCRIBE_PLACEHOLDER}"
        for email_values in email_list:
            if not email_values["email_to"]:
                continue
            email_to = (
                tools.email_normalize(email_values["email_to"][0], strict=False)
                or email_values["email_to"][0]
            )
            unsubscribe_url = mailing._get_unsubscribe_url(email_to, self.res_id)
            oneclick_url = mailing._get_unsubscribe_oneclick_url(email_to, self.res_id)
            body = email_values["body"]
            if not tools.is_html_empty(body):
                if placeholder in body:
                    body = body.replace(placeholder, unsubscribe_url)
                else:
                    body = tools.mail.append_content_to_html(
                        body,
                        self._get_automation_optout_paragraph(unsubscribe_url),
                        plaintext=False,
                    )
                email_values["body"] = body
                email_values["body_alternative"] = tools.html2plaintext(body)
            # The headers dict is shared by all recipients of the email: give
            # each its own copy with its own URL.
            email_values["headers"] = dict(
                email_values["headers"],
                **{
                    "List-Unsubscribe": f"<{oneclick_url}>",
                    "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
                    "Precedence": "list",
                    "X-Auto-Response-Suppress": "OOF",
                },
            )
        return email_list

    def _get_automation_optout_paragraph(self, unsubscribe_url):
        """The opt-out paragraph appended to emails whose template has no
        unsubscribe placeholder (R44)."""
        return Markup(
            '<p style="font-size: 12px; color: #6c757d;">%(question)s '
            '<a href="%(url)s">%(label)s</a></p>'
        ) % {
            "question": self.env._("Don't want these emails any more?"),
            "url": unsubscribe_url,
            "label": self.env._("Opt out here."),
        }

    def _postprocess_sent_message(
        self, success_pids, success_emails, failure_reason=False, failure_type=None
    ):
        """Update the traces of automation emails once they leave the queue
        (R30). Community does it only for emails that have a ``mailing_id``;
        automation emails keep it empty (R34)."""
        automation_mails = self.filtered(
            lambda mail: mail.automation_record_step_id and not mail.mailing_id
        )
        traces = automation_mails.sudo().mailing_trace_ids
        if failure_type:
            traces.set_failed(failure_type=failure_type)
        else:
            traces.set_sent()
        return super()._postprocess_sent_message(
            success_pids,
            success_emails,
            failure_reason=failure_reason,
            failure_type=failure_type,
        )
