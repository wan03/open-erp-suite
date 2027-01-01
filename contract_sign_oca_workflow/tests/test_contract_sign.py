# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Contracts (I7): acceptance tests 69 and 70 of specs/sign_oca_workflow.md, and
a contract that renews while its request waits and after it was signed."""

import base64
from datetime import date, datetime

from lxml import etree

from odoo import Command
from odoo.exceptions import UserError
from odoo.tests import freeze_time, tagged
from odoo.tools.safe_eval import safe_eval

from odoo.addons.sign_oca_workflow.tests.common import LANG, SEND_AT
from odoo.addons.sign_oca_workflow.tests.test_completion import pdf_texts

from .common import ContractSignCommon

CHANGED = "El documento de origen cambió después de enviarse a firmar."


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestContractSign(ContractSignCommon):
    def sign_in_order(self, request, times):
        """Each active signer signs by method at its own time, in step order."""
        signers = request._sign_workflow_signers().sorted(
            lambda s: (s._sign_workflow_step(), s.id)
        )
        with self.mock_mail_gateway():
            for signer, when in zip(signers, times, strict=True):
                with freeze_time(when):
                    self.sign_by_method(signer)
            self.env["mail.mail"].sudo().process_email_queue()
        return request

    def test_69_send_and_sign(self):
        """R129, R131 (test 69): the wizard proposes the customer at step 1 and
        the responsible at step 2; both sign; the contract records the time of
        the last signature and the request, with a note carrying the signed
        document and the certificate."""
        k1 = self.make_k1()
        self.assertTrue(k1.sign_workflow_can_send)
        wizard = self.wizard_for(k1)
        lines = wizard.line_ids.sorted("step")
        self.assertEqual(lines.mapped("role_id.name"), ["Cliente", "Empresa"])
        self.assertEqual(lines.mapped("partner_id"), self.p1 | self.u1.partner_id)
        self.assertEqual(lines.mapped("step"), [1, 2])
        self.assertEqual(lines.mapped("otp_channel"), ["email", "none"])
        self.assertEqual(wizard.expiry_date, date(2027, 3, 31))
        request = self.send_contract(k1)
        self.assertEqual(request.state, "0_sent")
        self.assertEqual(request.name, "Contrato Mantenimiento anual")
        self.assertEqual(request.record_ref, k1)
        texts = pdf_texts(base64.b64decode(request.original_data))
        self.assertIn("Página de firmas de Contrato Mantenimiento anual", texts[-1])
        self.assertIn("Cliente Ficticio SRL", texts[-1])
        self.assertIn("Ana Prueba", texts[-1])
        self.assertEqual(
            [m["email_to"] for m in self.sent_mails], [["cliente@example.com"]]
        )
        self.assertFalse(k1.signed_on)
        self.sign_in_order(request, ["2027-03-01 14:00:00", "2027-03-01 16:30:00"])
        self.assertEqual(request.state, "2_signed")
        u1_signer = self.signer(request, self.u1.partner_id)
        self.assertEqual(u1_signer.signed_on, datetime(2027, 3, 1, 16, 30))
        self.assertEqual(k1.signed_on, u1_signer.signed_on)
        self.assertEqual(k1.sign_request_id, request)
        note = self.signed_notes(k1)
        self.assertEqual(len(note), 1)
        self.assertIn(
            f"Contrato firmado electrónicamente ({request.workflow_ref}).", note.body
        )
        self.assertEqual(len(note.attachment_ids), 2)
        self.assertIn(
            f"Certificado {request.workflow_ref}.pdf",
            note.attachment_ids.mapped("name"),
        )
        self.assertEqual(
            self.source_data(request),
            {"model": "contract.contract", "signed_on": "2027-03-01 16:30:00"},
        )
        k1.invalidate_recordset()
        self.assertEqual(k1.sign_workflow_request_count, 1)
        self.assertTrue(k1.sign_workflow_can_send)

    def test_70_line_added_cancels(self):
        """R119, R130 (test 70): adding a line while the request is sent cancels
        it with the reason, and P1 is told."""
        k1 = self.make_k1()
        request = self.send_contract(k1)
        with self.mock_mail_gateway():
            k1.with_user(self.u1).write(
                {
                    "contract_line_ids": [
                        Command.create(
                            {
                                "product_id": self.maintenance.id,
                                "name": "Visita adicional",
                                "quantity": 1,
                                "uom_id": self.maintenance.uom_id.id,
                                "price_unit": 500.0,
                                "recurring_rule_type": "yearly",
                                "recurring_interval": 1,
                                "date_start": date(2027, 3, 1),
                                "date_end": date(2028, 2, 29),
                            }
                        )
                    ]
                }
            )
            self.env["mail.mail"].sudo().process_email_queue()
            mails = list(self._mails)
        self.assertEqual(request.state, "3_cancel")
        self.assertEqual(request.cancel_reason, CHANGED)
        notices = [m for m in mails if m["email_to"] == ["cliente@example.com"]]
        self.assertEqual(len(notices), 1)
        self.assertIn(CHANGED, notices[0]["body"])
        self.assertFalse(k1.signed_on)

    def test_r130_renewal_while_waiting_cancels(self):
        """R119, R130: the contract renews while its request waits (the line's
        end date moves a year, as OCA's renewal does): the request is cancelled,
        since the document sent no longer says what the contract says."""
        k1 = self.make_k1()
        request = self.send_contract(k1)
        k1.contract_line_ids.write({"date_end": date(2029, 2, 28)})
        self.assertEqual(k1.date_end, date(2029, 2, 28))
        self.assertEqual(request.state, "3_cancel")
        self.assertEqual(request.cancel_reason, CHANGED)

    def test_r130_invoicing_keeps_the_request(self):
        """R130: invoicing moves the line's invoicing dates, which are not part of
        the document: the request keeps waiting. Other watched fields cancel."""
        k1 = self.make_k1()
        request = self.send_contract(k1)
        k1.contract_line_ids.write(
            {
                "last_date_invoiced": date(2027, 3, 31),
                "recurring_next_date": date(2028, 3, 1),
            }
        )
        tag = self.env["contract.tag"].create({"name": "Prioritario"})
        k1.with_user(self.u1).write({"tag_ids": [Command.link(tag.id)]})
        self.assertEqual(request.state, "0_sent")
        k1.with_user(self.u1).write({"note": "Incluye dos visitas al año."})
        self.assertEqual(request.state, "3_cancel")

    def test_r130_agreed_header_fields_cancel(self):
        """R119, R130 (#311): the contract's name, reference and date are part of
        what the signer agreed to: changing any of them cancels the waiting
        request."""
        changes = {
            "name": "Mantenimiento anual ampliado",
            "code": "K-PRUEBA-2",
            "date": date(2027, 3, 15),
        }
        k1 = self.make_k1(code="K-PRUEBA-1")
        for field, value in changes.items():
            with self.subTest(field=field):
                self.assertIn(field, k1._sign_workflow_watched_fields())
                request = self.send_contract(k1)
                k1.with_user(self.u1).write({field: value})
                self.assertEqual(request.state, "3_cancel")
                self.assertEqual(request.cancel_reason, CHANGED)

    def test_r130_responsible_keeps_the_request(self):
        """R130 (#311): another responsible for the contract is not something the
        customer agreed to: the request keeps waiting."""
        k1 = self.make_k1()
        request = self.send_contract(k1)
        k1.with_user(self.u1).write({"user_id": self.u2.id})
        self.assertEqual(k1.user_id, self.u2)
        self.assertEqual(request.state, "0_sent")
        self.assertNotIn("user_id", k1._sign_workflow_watched_fields())

    def test_r131_renewal_after_signing(self):
        """R131: a signed contract that renews (its line extended, then a new line
        for the following term) keeps its signature date and request; sent and
        signed again for the new term, it records the new request."""
        k1 = self.make_k1()
        first = self.send_contract(k1)
        self.sign_in_order(first, [SEND_AT, SEND_AT])
        signed_on = k1.signed_on
        events = len(self.events(first))
        with freeze_time("2028-02-15 12:00:00"):
            k1.contract_line_ids.write({"date_end": date(2029, 2, 28)})
            k1.contract_line_ids.create(
                {
                    "contract_id": k1.id,
                    "product_id": self.maintenance.id,
                    "name": "Mantenimiento anual de equipos (renovación)",
                    "quantity": 1,
                    "uom_id": self.maintenance.uom_id.id,
                    "price_unit": 12600.0,
                    "recurring_rule_type": "yearly",
                    "recurring_interval": 1,
                    "date_start": date(2029, 3, 1),
                    "date_end": date(2030, 2, 28),
                }
            )
        self.assertEqual(first.state, "2_signed")
        self.assertEqual(len(self.events(first)), events)
        self.assertEqual(k1.signed_on, signed_on)
        self.assertEqual(k1.sign_request_id, first)
        with freeze_time("2028-02-20 13:00:00"):
            second = self.send_contract(k1)
            self.sign_in_order(second, ["2028-02-20 14:00:00", "2028-02-21 15:00:00"])
        self.assertEqual(second.state, "2_signed")
        self.assertEqual(k1.sign_request_id, second)
        self.assertEqual(k1.signed_on, datetime(2028, 2, 21, 15, 0))
        self.assertEqual(len(self.signed_notes(k1)), 2)
        self.assertEqual(first.state, "2_signed")

    def test_r129_one_request_at_a_time(self):
        """R116, R129: no second request while one waits, by any path; an archived
        contract is not sent."""
        k1 = self.make_k1()
        request = self.send_contract(k1)
        with self.assertRaisesRegex(UserError, request.workflow_ref):
            k1.with_user(self.u1).action_sign_workflow_send()
        other = self.make_q2(record_ref=f"contract.contract,{k1.id}")
        with self.assertRaises(UserError):
            self.send(other)
        self.assertEqual(other.state, "1_draft")
        request.with_user(self.u1).cancel(reason="Prueba")
        k1.active = False
        with self.assertRaises(UserError):
            k1.with_user(self.u1).action_sign_workflow_send()

    def test_r132_filters(self):
        """R132: «Firmados» and «Sin firmar» find signed and unsigned contracts."""
        signed, unsigned = self.make_k1(), self.make_k1(name="Soporte mensual")
        request = self.send_contract(signed)
        self.sign_in_order(request, [SEND_AT, SEND_AT])
        Contract = self.env["contract.contract"].with_context(lang=LANG)
        arch = etree.fromstring(Contract.get_view(view_type="search")["arch"])
        both = [("id", "in", (signed | unsigned).ids)]
        for name, label, expected in (
            ("sign_workflow_signed", "Firmados", signed),
            ("sign_workflow_unsigned", "Sin firmar", unsigned),
        ):
            node = arch.xpath(f"//filter[@name='{name}']")[0]
            self.assertEqual(node.get("string"), label)
            domain = safe_eval(node.get("domain"))
            self.assertEqual(Contract.search(domain + both), expected)
