from datetime import timedelta

from lxml import etree

from odoo import Command
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import tagged

from odoo.addons.l10n_do_ecf.tests.xmlsec_tools import verify
from odoo.addons.l10n_do_ecf.tools import xmltools

from . import fixtures
from .common import ReceiverCommon
from .fake_services import SUPPLIER_HOST

SUPPLIER_URL = f"https://{SUPPLIER_HOST}"


@tagged("post_install_l10n", "post_install", "-at_install")
class TestReviewAndApproval(ReceiverCommon):
    """Acceptance tests 24-28."""

    def setUp(self):
        super().setUp()
        self.fake.directory[fixtures.SUPPLIER_RNC] = (
            200,
            [
                {
                    "nombre": "Suministros Ficticios SRL",
                    "urlRecepcion": SUPPLIER_URL,
                    "urlAceptacion": SUPPLIER_URL,
                    "urlOpcional": None,
                }
            ],
        )

    def accepted_record(self, values=None):
        record = self.bill_of(self.signed(values))
        record.sudo().write({"dgii_state": "accepted", "dgii_next_check_at": False})
        return record

    def assertAcecf(self, data, estado):
        """R54, R64: valid against the patched ACECF XSD, verified by xmlsec."""
        root = etree.fromstring(data)
        self.assertEqual(root.tag, "ACECF")
        self.assertEqual(xmltools.validate(root, "ACECF"), [])
        self.assertTrue(verify(data, self.company_cert()), "R64: xmlsec verifies")
        detail = root.find("DetalleAprobacionComercial")
        self.assertEqual(
            [child.tag for child in detail][:7],
            [
                "Version",
                "RNCEmisor",
                "eNCF",
                "FechaEmision",
                "MontoTotal",
                "RNCComprador",
                "Estado",
            ],
        )
        expected = {
            "RNCEmisor": fixtures.SUPPLIER_RNC,
            "eNCF": fixtures.F31_ENCF,
            "FechaEmision": "10-11-2026",
            "MontoTotal": "3950.00",
            "RNCComprador": fixtures.COMPANY_RNC,
            "Estado": estado,
        }
        for tag, value in expected.items():
            self.assertEqual(detail.findtext(tag), value, tag)
        return detail

    def test_24_review_flow(self):
        """R48: an invoicing user marks the bill as reviewed; then it posts."""
        values = fixtures.f31()
        values["Encabezado"]["Totales"]["TotalITBISRetenido"] = "135.00"
        record = self.accepted_record(values)
        bill = record.bill_id
        self.assertTrue(bill.l10n_do_ecf_rcv_needs_review)
        with self.assertRaisesRegex(UserError, "needs review"):
            bill.action_post()
        bill.with_user(self.ana).action_l10n_do_ecf_rcv_mark_reviewed()
        reason = record.reason_ids
        self.assertFalse(reason.is_open)
        self.assertEqual(reason.closed_by_id, self.ana)
        self.assertTrue(reason.closed_at)
        self.assertIn("Marked as reviewed by Ana Ficticia", bill.message_ids[0].body)
        bill.action_post()
        self.assertEqual(bill.state, "posted")

    def test_31_clear_dgii_mismatch(self):
        """R31, R48, R49, R60 (test 31): "Mark as reviewed" leaves a DGII data
        mismatch open; only an accounting manager clears it, with a reason that
        goes to the chatter; saving does not reopen it."""
        manager = self.env["res.users"].create(
            {
                "name": "Marta Ficticia",
                "login": "marta.ficticia",
                "company_id": self.company.id,
                "company_ids": [Command.set(self.company.ids)],
                "group_ids": [
                    Command.set(
                        [
                            self.env.ref("account.group_account_manager").id,
                            self.env.ref("base.group_user").id,
                        ]
                    )
                ],
            }
        )
        values = fixtures.f31()
        values["Encabezado"]["Totales"]["TotalITBISRetenido"] = "135.00"
        record = self.bill_of(self.signed(values))
        bill = record.bill_id
        self.fake.status_default = {
            "codigo": 1,
            "estado": "Aceptado",
            "montoTotal": 3960.00,
            "fechaEmision": "10-11-2026",
            "codigoSeguridad": record.security_code,
        }
        record.action_check_dgii_status()
        self.assertEqual(record.dgii_state, "accepted")
        mismatch = record.reason_ids.filtered(lambda r: r.code == "dgii_data_mismatch")
        self.assertTrue(mismatch.is_open)
        self.assertIn("3950.00", mismatch.message)
        self.assertIn("3960.00", mismatch.message)

        bill.with_user(self.ana).action_l10n_do_ecf_rcv_mark_reviewed()
        self.assertEqual(
            record.reason_ids.filtered("is_open"), mismatch, "R48: only it stays"
        )
        with self.assertRaisesRegex(UserError, "3960.00"):
            bill.action_post()

        # The invoicing user neither sees nor can call the action.
        arch = bill.with_user(self.ana).get_views([(False, "form")])["views"]["form"][
            "arch"
        ]
        self.assertNotIn("action_l10n_do_ecf_rcv_clear_mismatch", arch)
        with self.assertRaises(AccessError):
            bill.with_user(self.ana).action_l10n_do_ecf_rcv_clear_mismatch()
        with self.assertRaises(AccessError):
            record.with_user(self.ana)._clear_dgii_mismatch("Lo digo yo")
        self.assertTrue(mismatch.is_open)

        action = bill.with_user(manager).action_l10n_do_ecf_rcv_clear_mismatch()
        Wizard = self.env[action["res_model"]].with_user(manager)
        context = action["context"]
        for reason in ("", "   ", "x" * 501):
            with self.assertRaises(ValidationError):
                Wizard.with_context(**context).create({"reason": reason}).action_clear()
        self.assertTrue(mismatch.is_open)
        Wizard.with_context(**context).create(
            {"reason": "Supplier confirmed the amount by phone"}
        ).action_clear()
        self.assertFalse(mismatch.is_open)
        self.assertEqual(mismatch.closed_by_id, manager)
        self.assertTrue(mismatch.closed_at)
        self.assertEqual(
            mismatch.clear_reason, "Supplier confirmed the amount by phone"
        )
        messages = bill.message_ids.filtered(
            lambda m: "Supplier confirmed the amount by phone" in (m.body or "")
        )
        self.assertEqual(len(messages), 1)
        for text in ("Marta Ficticia", "3950.00", "3960.00"):
            self.assertIn(text, messages.body)
        # Saving the bill does not re-evaluate it.
        bill.narration = "Revisado"
        self.assertFalse(mismatch.is_open)
        self.assertFalse(bill.l10n_do_ecf_rcv_needs_review)
        bill.action_post()
        self.assertEqual(bill.state, "posted")

    def test_25_approve(self):
        """R53-R56: one ACECF, to the supplier and to DGII."""
        record = self.accepted_record()
        self.assertTrue(record.can_decide)
        self.assertTrue(record.bill_id.l10n_do_ecf_rcv_can_decide)
        record.bill_id.with_user(self.ana).action_l10n_do_ecf_rcv_approve()
        self.run_postcommit()
        detail = self.assertAcecf(
            self.attachment_bytes(record.acecf_attachment_id), "1"
        )
        self.assertIsNone(detail.find("DetalleMotivoRechazo"))
        self.assertEqual(record.acecf_attachment_id.name, "199009012E310000000101.xml")
        [(filename, data, _headers)] = self.fake.supplier_approvals
        self.assertEqual(filename, "199009012E310000000101.xml")
        self.assertEqual(data, self.attachment_bytes(record.acecf_attachment_id))
        call = next(c for c in self.fake.calls if c["operation"] == "buyer_approval")
        self.assertTrue(call["url"].endswith("/fe/aprobacioncomercial/api/ecf"))
        [(_filename, dgii_data, headers)] = self.fake.dgii_approvals
        self.assertEqual(dgii_data, data)
        self.assertTrue(headers["Authorization"].startswith("Bearer "))
        call = next(c for c in self.fake.calls if c["operation"] == "dgii_approval")
        self.assertTrue(
            call["url"].endswith("/ecf/aprobacioncomercial/api/aprobacioncomercial")
        )
        self.assertEqual(record.supplier_state, "sent")
        self.assertEqual(record.dgii_approval_state, "registered")
        self.assertEqual(record.approval_decided_by_id, self.ana)
        self.assertFalse(record.can_decide)
        with self.assertRaises(UserError):
            record.action_approve()
        with self.assertRaises(UserError):
            record.action_reset_decision()

    def test_26_reject(self):
        """R53-R56: a rejection with its reason escaped; refusals are kept; the
        bill is commercially rejected."""
        record = self.accepted_record()
        self.fake.supplier_answer = (400, "Documento ya rechazado")
        self.fake.dgii_approval_answers.append(
            {
                "mensaje": ["El e-CF no requiere aprobación"],
                "estado": "",
                "codigo": "02",
            }
        )
        Wizard = self.env["l10n_do_ecf.received.reject"]
        with self.assertRaises(ValidationError):
            Wizard.create({"received_id": record.id, "reason": " "})
        with self.assertRaises(ValidationError):
            Wizard.create({"received_id": record.id, "reason": "x" * 251})
        action = record.action_reject()
        self.assertEqual(action["res_model"], "l10n_do_ecf.received.reject")
        reason = 'Precio "incorrecto" & tarde'
        Wizard.with_user(self.ana).create(
            {"received_id": record.id, "reason": reason}
        ).action_confirm()
        self.run_postcommit()
        data = self.attachment_bytes(record.acecf_attachment_id)
        self.assertIn(b"Precio &quot;incorrecto&quot; &amp; tarde", data)
        detail = self.assertAcecf(data, "2")
        self.assertEqual(detail.findtext("DetalleMotivoRechazo"), reason)
        self.assertEqual(record.supplier_state, "refused")
        self.assertIn("Documento ya rechazado", record.supplier_answer)
        self.assertEqual(record.dgii_approval_state, "refused")
        self.assertIn("no requiere", record.dgii_approval_answer)
        bill = record.bill_id
        self.assertEqual(bill.l10n_do_ecf_rcv_decision, "rejected")
        with self.assertRaisesRegex(UserError, "rejected commercially"):
            bill.action_post()

    def test_26b_hidden_before_dgii(self):
        """R53: no decision before DGII accepts the e-CF."""
        record = self.bill_of(self.signed())
        self.assertEqual(record.dgii_state, "pending")
        self.assertFalse(record.can_decide)
        self.assertFalse(record.bill_id.l10n_do_ecf_rcv_can_decide)
        with self.assertRaises(UserError):
            record.action_approve()

    def test_27_supplier_authentication(self):
        """R55: authentication through urlOpcional before the send."""
        self.fake.directory[fixtures.SUPPLIER_RNC][1][0]["urlOpcional"] = SUPPLIER_URL
        self.fake.buyer_requires_auth = True
        record = self.accepted_record()
        record.action_approve()
        self.run_postcommit()
        self.assertEqual(
            [op for op in self.fake.operations() if op.startswith("buyer_")],
            ["buyer_seed", "buyer_validate", "buyer_approval"],
        )
        [(_filename, _data, headers)] = self.fake.supplier_approvals
        self.assertTrue(headers["Authorization"].startswith("Bearer buyer-token-"))
        self.assertEqual(record.supplier_state, "sent")

    def test_27b_supplier_down(self):
        """R55: transport errors are retried with issuer R51's back-off, then
        flagged after 72 hours."""
        record = self.accepted_record()
        self.fake.buyer_down = 1000
        start = self.now()
        with self.frozen(start):
            record.action_approve()
            self.run_postcommit()
        self.assertEqual(record.supplier_state, "to_send")
        self.assertEqual(record.supplier_count, 1)
        self.assertEqual(record.supplier_next_at, start + timedelta(minutes=1))
        self.assertEqual(record.dgii_approval_state, "registered")
        with self.frozen(start + timedelta(minutes=1)):
            self.run_cron()
        self.assertEqual(record.supplier_count, 2)
        self.assertEqual(record.supplier_next_at, start + timedelta(minutes=3))
        record.sudo().supplier_next_at = start + timedelta(hours=72)
        with self.frozen(start + timedelta(hours=72)):
            self.run_cron()
        self.assertEqual(record.supplier_state, "failed")
        self.assertTrue(record.approval_needs_review)
        self.assertIn(self.ana, record.bill_id.activity_ids.user_id)

    def test_27c_supplier_not_listed(self):
        """R55: a supplier missing from the directory gets no send."""
        self.fake.directory.pop(fixtures.SUPPLIER_RNC)
        record = self.accepted_record()
        record.action_approve()
        self.run_postcommit()
        self.assertEqual(record.supplier_state, "not_listed")
        self.assertFalse(self.fake.supplier_approvals)
        self.assertEqual(record.dgii_approval_state, "registered")

    def test_28_retention_and_access(self):
        """R57, R58: records are never deleted; per-company access; the log and
        the tax mapping are the manager's."""
        record = self.bill_of(self.signed())
        with self.assertRaises(UserError):
            record.unlink()
        with self.assertRaises(UserError):
            record.sudo().unlink()
        reason = record._add_reason("withholding_declared", "Prueba")
        with self.assertRaises(UserError):
            reason.sudo().unlink()

        other = self.setup_second_company()["company"]
        clerk = self.env["res.users"].create(
            {
                "name": "Empleado Ficticio",
                "login": "empleado.ficticio",
                "company_id": other.id,
                "company_ids": [Command.set(other.ids)],
                "group_ids": [
                    Command.set([self.env.ref("account.group_account_invoice").id])
                ],
            }
        )
        self.assertFalse(self.env["l10n_do_ecf.received"].with_user(clerk).search([]))
        with self.assertRaises(AccessError):
            record.with_user(clerk).read(["encf"])
        self.assertTrue(record.with_user(self.ana).read(["encf"]))
        with self.assertRaises(AccessError):
            record.with_user(self.ana).write({"encf": "E310000000999"})
        with self.assertRaises(AccessError):
            self.env["l10n_do_ecf.inbound_log"].with_user(self.ana).search([])
        tax_map = self.env["l10n_do_ecf.received.tax_map"].search(
            [("company_id", "=", self.company.id)], limit=1
        )
        self.assertTrue(tax_map)
        with self.assertRaises(AccessError):
            tax_map.with_user(self.ana).write({"goods_services": "any"})

    def test_36_default_tax_mapping(self):
        """R36: the defaults come from the l10n_do purchase taxes."""
        rows = self.env["l10n_do_ecf.received.tax_map"].search(
            [("company_id", "=", self.company.id)]
        )
        self.assertEqual(
            {(r.indicator, r.goods_services, r.tax_id) for r in rows},
            {
                ("1", "1", self.tax_18_purch),
                ("1", "2", self.tax_18_purch_serv),
                (
                    "2",
                    "any",
                    self.env["account.chart.template"]
                    .with_company(self.company)
                    .ref("tax_16_purch"),
                ),
                ("4", "any", self.tax_0_purch),
            },
        )

    def test_01_settings(self):
        """R1: reception needs issuing, a certificate and a journal."""
        self.company.l10n_do_ecf_rcv_enabled = False
        self.company.l10n_do_ecf_rcv_journal_id = False
        self.company.l10n_do_ecf_rcv_enabled = True
        self.assertEqual(
            self.company.l10n_do_ecf_rcv_journal_id,
            self.company._l10n_do_ecf_rcv_default_journal(),
        )
        self.company.l10n_do_ecf_rcv_enabled = False
        with self.assertRaisesRegex(ValidationError, "issuing"):
            self.company.write(
                {"l10n_do_ecf_enabled": False, "l10n_do_ecf_rcv_enabled": True}
            )
        self.assertIn("/fe/recepcion/api/ecf", self.company.l10n_do_ecf_service_urls)

    def test_29_log_purge(self):
        """R29: log lines older than 90 days are deleted by a scheduled action."""
        Log = self.env["l10n_do_ecf.inbound_log"].sudo()
        values = {"service": "reception", "client_ip": "192.0.2.1", "http_status": 200}
        old = Log.create({**values, "request_time": self.now() - timedelta(days=91)})
        recent = Log.create({**values, "request_time": self.now() - timedelta(days=89)})
        Log._cron_purge()
        self.assertFalse(old.exists())
        self.assertTrue(recent.exists())
