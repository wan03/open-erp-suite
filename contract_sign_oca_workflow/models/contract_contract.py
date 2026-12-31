# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""OCA contracts sent to sign (specs/sign_oca_workflow.md R129-R132)."""

from odoo import fields, models
from odoo.exceptions import UserError


class ContractContract(models.Model):
    _name = "contract.contract"
    _inherit = ["contract.contract", "sign.oca.workflow.source.mixin"]

    # R131: when the contract was signed, and by which request.
    signed_on = fields.Datetime(
        string="Signed on",
        readonly=True,
        copy=False,
        index=True,
        help="Time of the last signature of the latest completed signature request.",
    )
    sign_request_id = fields.Many2one(
        "sign.oca.request",
        string="Signature request",
        readonly=True,
        copy=False,
        index="btree_not_null",
        ondelete="set null",
    )

    # Hooks of the source mixin (R115, R129, R130) -------------------------------------
    def _sign_workflow_report(self):
        return self.env.ref("contract.report_contract")

    def _sign_workflow_default_signers(self):
        """R129: the customer at step 1 with the company's code channel, and the
        contract's responsible for the company at step 2, without code."""
        self.ensure_one()
        lines = [
            {
                "role": self.env.ref("sign_oca_workflow.sign_role_cliente"),
                "partner": self.partner_id,
                "step": 1,
            }
        ]
        if self.user_id:
            lines.append(
                {
                    "role": self.env.ref("sign_oca_workflow.sign_role_empresa"),
                    "partner": self.user_id.partner_id,
                    "step": 2,
                    "otp_channel": "none",
                }
            )
        return lines

    def _sign_workflow_watched_fields(self):
        """R130: what the signer agreed to. The responsible is not part of it."""
        return [
            "partner_id",
            "invoice_partner_id",
            "contract_line_ids",
            "payment_term_id",
            "fiscal_position_id",
            "currency_id",
            "note",
            "date_end",
            "name",
            "code",
            "date",
        ]

    def _sign_workflow_document_name(self):
        """R129: «Contrato %(nombre)s», in the signers' language (R146)."""
        self.ensure_one()
        env = self.with_context(lang=self.company_id._sign_workflow_lang()).env
        return env._("Contract %(name)s", name=self.name or self.code or "")

    def _sign_workflow_document_reference(self):
        self.ensure_one()
        return self.code or self.name

    def _sign_workflow_document_date(self):
        self.ensure_one()
        return self.date or super()._sign_workflow_document_date()

    def _sign_workflow_company(self):
        self.ensure_one()
        return self.company_id

    # Sending (R116, R129) -----------------------------------------------------------
    def _sign_workflow_check_can_send(self):
        """R116, R129: only active contracts, and one request waiting at a time."""
        self.ensure_one()
        contract = self.sudo()
        if not contract.active:
            raise UserError(self.env._("An archived contract cannot be sent to sign."))
        requests = self.env["sign.oca.request"]._sign_workflow_requests_of(
            contract, states=["0_sent"]
        )
        if requests:
            raise UserError(
                self.env._(
                    "This contract already has a signature request waiting for "
                    "signatures: %(ref)s.",
                    ref=requests[0].workflow_ref,
                )
            )
        return True

    def action_sign_workflow_send(self):
        self._sign_workflow_check_can_send()
        return super().action_sign_workflow_send()

    # Changes after sending (R119, R130) ---------------------------------------------
    def _sign_workflow_lines_changed(self):
        """R130: a line of the contract was added, changed or removed, for example
        when a line is renewed."""
        contracts = self.filtered("id")
        if contracts:
            self.env["sign.oca.request"]._sign_workflow_source_changed(contracts)

    # Completion (R121, R131) --------------------------------------------------------
    def _sign_workflow_on_completed(self, request):
        """R131: the time of the last signature and the request; a note with the
        final document and the certificate. Nothing else changes."""
        self.ensure_one()
        contract = self.sudo()
        signed = request._sign_workflow_signers().filtered("signed_on")
        last = max(signed.mapped("signed_on")) if signed else fields.Datetime.now()
        contract.write({"signed_on": last, "sign_request_id": request.id})
        contract._sign_workflow_post_signed(request)
        return {"signed_on": fields.Datetime.to_string(last)}

    def _sign_workflow_post_signed(self, request):
        Attachment = self.env["ir.attachment"].sudo()
        certificate = Attachment.search(
            [
                ("res_model", "=", request._name),
                ("res_id", "=", request.id),
                ("name", "=", f"Certificado {request.workflow_ref}.pdf"),
            ],
            order="id",
            limit=1,
        )
        attachments = [
            (request._sign_workflow_final_filename(), request._sign_workflow_data_raw())
        ]
        if certificate:
            attachments.append((certificate.name, certificate.raw))
        env = request._sign_workflow_es().env
        body = env._(
            "Contract signed electronically (%(ref)s).", ref=request.workflow_ref
        )
        return self.message_post(
            body=body,
            message_type="comment",
            subtype_xmlid="mail.mt_note",
            attachments=attachments,
        )
