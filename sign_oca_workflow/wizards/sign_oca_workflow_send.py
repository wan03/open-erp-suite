# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import base64

from odoo import api, fields, models
from odoo.exceptions import UserError


class SignOcaWorkflowSend(models.TransientModel):
    """R116: «Enviar a firmar» from a record that uses the source mixin."""

    _name = "sign.oca.workflow.send"
    _description = "Send a record to sign"

    res_model = fields.Char(
        required=True, default=lambda self: self.env.context.get("active_model")
    )
    res_id = fields.Integer(
        required=True, default=lambda self: self.env.context.get("active_id")
    )
    document = fields.Selection(
        [
            ("record", "Document of the record with a signature page"),
            ("template", "Template"),
        ],
        required=True,
        default="record",
    )
    template_id = fields.Many2one(
        "sign.oca.template",
        domain="[('model', '=', res_model)]",
    )
    line_ids = fields.One2many(
        "sign.oca.workflow.send.line", "wizard_id", string="Signers"
    )
    message = fields.Html()
    # R116: expiry and reminders (R20, R23).
    expiry_date = fields.Date(string="Deadline")
    reminder_interval_days = fields.Integer(
        string="Remind every (days)",
        default=lambda self: self.env.company.sign_workflow_reminder_interval,
    )
    reminder_limit = fields.Integer(
        string="Maximum number of reminders",
        default=lambda self: self.env.company.sign_workflow_reminder_limit,
    )

    @api.model
    def default_get(self, fields_list):
        values = super().default_get(fields_list)
        record = self._sign_workflow_record_from(values)
        if record and "expiry_date" in fields_list and "expiry_date" not in values:
            values["expiry_date"] = record._sign_workflow_default_expiry()
        if record and "line_ids" in fields_list and not values.get("line_ids"):
            values["line_ids"] = [
                (
                    0,
                    0,
                    {
                        "role_id": line["role"].id,
                        "partner_id": line["partner"].id,
                        "step": line.get("step", 1),
                        "otp_channel": line.get("otp_channel")
                        or record._sign_workflow_company().sign_workflow_otp_channel,
                    },
                )
                for line in record._sign_workflow_default_signers()
            ]
        return values

    def _sign_workflow_record_from(self, values):
        model = values.get("res_model") or self.env.context.get("active_model")
        res_id = values.get("res_id") or self.env.context.get("active_id")
        if not model or not res_id or model not in self.env:
            return None
        record = self.env[model].browse(res_id).exists()
        if not record or not hasattr(record, "_sign_workflow_default_signers"):
            return None
        return record

    def _sign_workflow_record(self):
        self.ensure_one()
        record = self.env[self.res_model].browse(self.res_id).exists()
        if not record:
            raise UserError(self.env._("The record to sign no longer exists."))
        return record

    def _request_values(self, record):
        """The new request's values (R116)."""
        lines = self.line_ids
        if not lines:
            raise UserError(self.env._("Add at least one signer."))
        # Any record can be the subject of a template request (R116); records of
        # models with the source mixin name their document and company themselves.
        has_mixin = hasattr(record, "_sign_workflow_document_name")
        if has_mixin:
            name = record._sign_workflow_document_name()
            company = record._sign_workflow_company()
        else:
            name = self.template_id.name or record.display_name
            company = self.env.company
        values = {
            "name": name,
            "record_ref": f"{record._name},{record.id}",
            "company_id": company.id,
            "user_id": self.env.user.id,
            "expiry_date": self.expiry_date,
            "reminder_interval_days": self.reminder_interval_days,
            "reminder_limit": self.reminder_limit,
            "signer_ids": [
                (0, 0, line._signer_values()) for line in lines.sorted("step")
            ],
        }
        if self.document == "template":
            if not self.template_id:
                raise UserError(self.env._("Choose a template."))
            values.update(
                {
                    "template_id": self.template_id.id,
                    "data": self.template_id.data,
                    "filename": self.template_id.filename,
                    "signatory_data": self.template_id._get_signatory_data(),
                    "ask_location": self.template_id.ask_location,
                }
            )
            return values
        if len(lines.role_id) != len(lines):
            # sign_oca places fields per role: one block per signer needs one role
            # per signer.
            raise UserError(
                self.env._("Each signer needs a different role on the signature page.")
            )
        report = record._sign_workflow_report()
        if not report:
            raise UserError(self.env._("This record has no document to print."))
        pdf, _type = (
            self.env["ir.actions.report"]
            .with_context(force_report_rendering=True)
            ._render_qweb_pdf(report, record.ids)
        )
        # The signature pages are read by every signer: in their language (R146).
        company = self.env["res.company"].browse(values["company_id"])
        Request = self.env["sign.oca.request"].with_context(
            lang=company._sign_workflow_lang()
        )
        document_date = record._sign_workflow_document_date()
        pdf, items = Request._sign_workflow_signature_pages(
            pdf,
            [
                {"role": line.role_id, "partner": line.partner_id, "step": line.step}
                for line in lines
            ],
            values["name"],
            record._sign_workflow_document_reference(),
            Request._sign_workflow_format_date(document_date),
        )
        values.update(
            {
                "data": base64.b64encode(pdf),
                "filename": f"{values['name']}.pdf",
                "signatory_data": items,
            }
        )
        return values

    def action_send(self):
        self.ensure_one()
        record = self._sign_workflow_record()
        values = self._request_values(record)
        sign_request = self.env["sign.oca.request"].create(values)
        sign_request.action_send(message=self.message or "")
        return {
            "type": "ir.actions.act_window",
            "res_model": "sign.oca.request",
            "res_id": sign_request.id,
            "view_mode": "form",
            "target": "current",
        }


class SignOcaWorkflowSendLine(models.TransientModel):
    _name = "sign.oca.workflow.send.line"
    _description = "Signer to send a record to"
    _order = "step, id"

    wizard_id = fields.Many2one(
        "sign.oca.workflow.send", required=True, ondelete="cascade"
    )
    role_id = fields.Many2one("sign.oca.role", required=True)
    partner_id = fields.Many2one("res.partner", string="Contact", required=True)
    step = fields.Integer(default=1, required=True)
    otp_channel = fields.Selection(
        selection=lambda self: self.env[
            "sign.oca.request.signer"
        ]._sign_workflow_channels(),
        string="Verification code",
        default="email",
        required=True,
    )

    def _signer_values(self):
        self.ensure_one()
        values = {
            "partner_id": self.partner_id.id,
            "role_id": self.role_id.id,
            "otp_channel": self.otp_channel,
            "sign_step": self.step,
        }
        return values
