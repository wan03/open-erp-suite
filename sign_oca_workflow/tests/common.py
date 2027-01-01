# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Common data of the acceptance tests (specs/sign_oca_workflow.md, "Common data").

Everything here is fictional: the companies, people, e-mail addresses (example.com),
phone numbers (555) and tax ids (199...) do not name anyone real.
"""

import base64
import hashlib
import io
import json
from contextlib import contextmanager
from datetime import date
from unittest.mock import patch

from PIL import Image
from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from odoo import Command
from odoo.tests import new_test_user

from odoo.addons.mail.tests.common import MailCase

LANG = "es_DO"
SEND_AT = "2027-03-01 13:00:00"
UA = "Mozilla/5.0 (Prueba)"
CODES = ["482913", "105577", "730004", "611820", "902417", "350068", "274159"]
# The session of a signer who acts "by method" (R44): any fixed made-up digest.
SESSION_DIGEST = hashlib.sha256(b"prueba-sesion-por-metodo").hexdigest()


def make_png(row=8):
    """A small black stroke on white, drawn as the signature image; `row` gives
    different images."""
    image = Image.new("RGB", (40, 16), "white")
    for x_pos in range(4, 36):
        image.putpixel((x_pos, row), (0, 0, 0))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


SIGNATURE_PNG = make_png()


def make_pdf(text="Contrato de servicios de prueba", pages=1):
    """PDF0: a Letter PDF with one line of text per page, always the same bytes."""
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=letter, invariant=1)
    for number in range(pages):
        pdf.setFont("Helvetica", 14)
        pdf.drawString(72, 700, text if not number else f"{text} ({number + 1})")
        pdf.showPage()
    pdf.save()
    return buffer.getvalue()


def sha256(data):
    return hashlib.sha256(data).hexdigest()


class SignWorkflowCommon(MailCase):
    """C, C2, U1-U4, P1-P5, PDF0/H0, T1, and the builders of Q1 and Q2."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=False))
        cls.env["res.lang"]._activate_lang(LANG)
        cls.env["ir.module.module"]._load_module_terms(
            ["sign_oca", "sign_oca_workflow"], [LANG], overwrite=True
        )
        cls.env["ir.config_parameter"].sudo().set_param(
            "web.base.url", "https://erp.example.com"
        )
        cls.env["ir.config_parameter"].sudo().set_param("web.base.url.freeze", True)
        cls.country_do = cls.env.ref("base.do")
        cls.company = cls.env.company
        cls.company.write(
            {
                "name": "Firmas de Prueba SRL",
                "vat": "199009101",
                "email": "firmas@example.com",
                "street": "Calle Ficticia 1",
                "city": "Santo Domingo",
                "country_id": cls.country_do.id,
            }
        )
        cls.company.partner_id.write({"tz": "America/Santo_Domingo", "lang": LANG})
        cls.sign_user = cls.env.ref("sign_oca.sign_oca_group_user")
        cls.sign_manager = cls.env.ref("sign_oca.sign_oca_group_manager")
        cls.sign_admin = cls.env.ref("sign_oca.sign_oca_group_admin")
        cls.u1 = new_test_user(
            cls.env,
            "u1_ana",
            name="Ana Prueba",
            email="ana@example.com",
            groups="base.group_user,sign_oca.sign_oca_group_manager",
            tz="America/Santo_Domingo",
            lang=LANG,
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )
        cls.u2 = new_test_user(
            cls.env,
            "u2_luis",
            name="Luis Administrador",
            email="luis@example.com",
            groups="base.group_user,base.group_system,sign_oca.sign_oca_group_admin",
            tz="America/Santo_Domingo",
            lang=LANG,
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )
        cls.u3 = new_test_user(
            cls.env,
            "u3_marta",
            name="Marta Ventas",
            email="marta@example.com",
            groups="base.group_user,sign_oca.sign_oca_group_user",
            tz="America/Santo_Domingo",
            lang=LANG,
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )
        cls.p1 = cls.env["res.partner"].create(
            {
                "name": "Cliente Ficticio SRL",
                "email": "cliente@example.com",
                "phone": "+1 809 555 0101",
                "country_id": cls.country_do.id,
                "lang": LANG,
                "is_company": True,
            }
        )
        cls.u4 = new_test_user(
            cls.env,
            "u4_pedro",
            # new_test_user writes its name and e-mail on the partner it is given.
            name="Cliente Ficticio SRL",
            email="cliente@example.com",
            groups="base.group_portal",
            partner_id=cls.p1.id,
        )
        # P2 is the partner of an internal user of C (test 26): «Gerente Ficticio».
        cls.p2 = cls.env["res.partner"].create(
            {
                "name": "Gerente Ficticio",
                "email": "gerente@example.com",
                "phone": "+1 829 555 0102",
                "lang": LANG,
            }
        )
        cls.u5 = new_test_user(
            cls.env,
            "u5_gerente",
            name="Gerente Ficticio",
            email="gerente@example.com",
            groups="base.group_user",
            partner_id=cls.p2.id,
            company_id=cls.company.id,
            company_ids=[Command.set(cls.company.ids)],
        )
        cls.p3 = cls.env["res.partner"].create(
            {"name": "Testigo Ficticio", "email": "testigo@example.com", "lang": LANG}
        )
        cls.p4 = cls.env["res.partner"].create(
            {
                "name": "Reemplazo Ficticio",
                "email": "reemplazo@example.com",
                "lang": LANG,
            }
        )
        cls.p5 = cls.env["res.partner"].create({"name": "Sin Correo Ficticio"})
        cls.role_cliente = cls.env.ref("sign_oca_workflow.sign_role_cliente")
        cls.role_empresa = cls.env.ref("sign_oca_workflow.sign_role_empresa")
        cls.field_signature = cls.env.ref("sign_oca.sign_field_signature")
        cls.field_text = cls.env.ref("sign_oca.sign_field_text")
        cls.pdf0 = make_pdf()
        cls.h0 = sha256(cls.pdf0)
        cls._setup_legal_choices()
        cls.t1 = cls._make_t1()

    # Setup ---------------------------------------------------------------------
    @classmethod
    def _setup_legal_choices(cls, company=None):
        """L1 in_flow, L2 ip_browser, L3 masked, L4 10 years, chosen by U2; consent
        text v1 (the shipped draft) and statement v1 active."""
        company = company or cls.company
        if company not in cls.u2.company_ids:
            cls.u2.sudo().write({"company_ids": [Command.link(company.id)]})
        company.with_user(cls.u2).sudo(False).write(
            {
                "sign_workflow_agreement_basis": "in_flow",
                "sign_workflow_technical_data": "ip_browser",
                "sign_workflow_certificate_party_data": "masked",
                "sign_workflow_retention": "10",
            }
        )
        text = cls.env["sign.oca.consent.text"].search(
            [("company_id", "=", company.id), ("state", "=", "draft")], limit=1
        )
        text.with_user(cls.u2).with_company(company).action_activate()
        return text

    @classmethod
    def _make_company_c2(cls):
        """C2, with a bank journal when Accounting is installed (OCA's
        account_payment_base_oca refuses a payment provider without one)."""
        c2 = cls.env["res.company"].create(
            {"name": "Otra Empresa de Prueba SRL", "vat": "199009102"}
        )
        if "account.journal" in cls.env:
            cls.env["account.journal"].with_company(c2).create(
                {"name": "Banco C2", "type": "bank", "code": "BNKC2"}
            )
        return c2

    @classmethod
    def _make_t1(cls):
        template = cls.env["sign.oca.template"].create(
            {
                "name": "Contrato de servicios",
                "data": base64.b64encode(cls.pdf0),
                "filename": "contrato.pdf",
                "item_ids": [
                    Command.create(
                        {
                            "field_id": cls.field_signature.id,
                            "role_id": cls.role_cliente.id,
                            "required": True,
                            "page": 1,
                            "position_x": 10,
                            "position_y": 60,
                            "width": 30,
                            "height": 8,
                        }
                    ),
                    Command.create(
                        {
                            "field_id": cls.field_text.id,
                            "role_id": cls.role_cliente.id,
                            "required": False,
                            "page": 1,
                            "position_x": 10,
                            "position_y": 70,
                            "width": 30,
                            "height": 4,
                        }
                    ),
                    Command.create(
                        {
                            "field_id": cls.field_signature.id,
                            "role_id": cls.role_empresa.id,
                            "required": True,
                            "page": 1,
                            "position_x": 55,
                            "position_y": 60,
                            "width": 30,
                            "height": 8,
                        }
                    ),
                ],
            }
        )
        cls._set_template_steps(template)
        return template

    @classmethod
    def _set_template_steps(cls, template):
        """The step table of R14 (Cliente 1, Empresa 2) and validity 0."""
        if "step_ids" not in template._fields:
            return template
        steps = {cls.role_cliente: 1, cls.role_empresa: 2}
        for line in template.step_ids:
            line.step = steps.get(line.role_id, 1)
        template.validity_days = 0
        return template

    # Requests ------------------------------------------------------------------
    def make_q1(self, **values):
        """Q1 from T1: Cliente P1 (code by e-mail), Empresa P2 (no code), expiry
        2027-03-10, reminders every 3 days, at most 2, responsible U1."""
        vals = {
            "name": self.t1.name,
            "template_id": self.t1.id,
            "data": self.t1.data,
            "filename": "contrato.pdf",
            "signatory_data": self.t1._get_signatory_data(),
            "user_id": self.u1.id,
            "signer_ids": [
                Command.create(
                    dict(
                        {"partner_id": self.p1.id, "role_id": self.role_cliente.id},
                        **self._signer_extra(step=1, channel="email"),
                    )
                ),
                Command.create(
                    dict(
                        {"partner_id": self.p2.id, "role_id": self.role_empresa.id},
                        **self._signer_extra(step=2, channel="none"),
                    )
                ),
            ],
        }
        vals.update(self._request_extra(expiry=date(2027, 3, 10), interval=3, limit=2))
        vals.update(values)
        Request = self.env["sign.oca.request"].with_user(self.u1)
        if vals.get("company_id"):
            Request = Request.with_company(vals["company_id"])
        return Request.create(vals).sudo()

    def make_q2(self, **values):
        """Q2 (a group): PDF0, Cliente P1 and P3 at step 1, Empresa P2 at step 2, all
        without code, no expiry."""
        data = {}
        for number, (role, x_pos) in enumerate(
            [(self.role_cliente, 10), (self.role_empresa, 55)], 1
        ):
            data[str(number)] = {
                "id": number,
                "field_id": self.field_signature.id,
                "field_type": "signature",
                "name": "Firma",
                "role_id": role.id,
                "page": 1,
                "position_x": x_pos,
                "position_y": 60,
                "width": 30,
                "height": 8,
                "required": True,
                "value": False,
                "default_value": False,
                "placeholder": "",
            }
        vals = {
            "name": "Acuerdo de grupo",
            "data": base64.b64encode(self.pdf0),
            "filename": "grupo.pdf",
            "signatory_data": data,
            "user_id": self.u1.id,
            "signer_ids": [
                Command.create(
                    dict(
                        {"partner_id": self.p1.id, "role_id": self.role_cliente.id},
                        **self._signer_extra(step=1, channel="none"),
                    )
                ),
                Command.create(
                    dict(
                        {"partner_id": self.p3.id, "role_id": self.role_cliente.id},
                        **self._signer_extra(step=1, channel="none"),
                    )
                ),
                Command.create(
                    dict(
                        {"partner_id": self.p2.id, "role_id": self.role_empresa.id},
                        **self._signer_extra(step=2, channel="none"),
                    )
                ),
            ],
        }
        vals.update(self._request_extra(expiry=False, interval=3, limit=2))
        vals.update(values)
        Request = self.env["sign.oca.request"].with_user(self.u1)
        if vals.get("company_id"):
            Request = Request.with_company(vals["company_id"])
        return Request.create(vals).sudo()

    def _signer_extra(self, step=1, channel="none"):
        """Fields of the signer that later phases add (step, code channel)."""
        extra = {}
        fields = self.env["sign.oca.request.signer"]._fields
        if "sign_step" in fields:
            extra["sign_step"] = step
        if "otp_channel" in fields:
            extra["otp_channel"] = channel
        return extra

    def _request_extra(self, expiry=False, interval=3, limit=2):
        extra = {}
        fields = self.env["sign.oca.request"]._fields
        if "expiry_date" in fields:
            extra["expiry_date"] = expiry
        if "reminder_interval_days" in fields:
            extra["reminder_interval_days"] = interval
            extra["reminder_limit"] = limit
        return extra

    def send(self, request, user=None):
        request.with_user(user or self.u1).sudo(False).action_send()
        return request

    def signer(self, request, partner, role=None):
        signers = request.signer_ids.filtered(lambda s: s.partner_id == partner)
        if role:
            signers = signers.filtered(lambda s: s.role_id == role)
        return signers.filtered(lambda s: s.workflow_state != "replaced")[:1]

    def items_for(self, signer, text="Cliente Ficticio SRL", image=None):
        """The values a signer's page posts: a drawn image for signature fields and
        `text` for text fields of the signer's role."""
        items = {}
        image = (
            "data:image/png;base64," + base64.b64encode(image or SIGNATURE_PNG).decode()
        )
        for key, item in (signer.request_id.signatory_data or {}).items():
            if item["role_id"] != signer.role_id.id:
                continue
            value = image if item["field_type"] == "signature" else text
            items[key] = dict(item, value=value)
        return items

    def sign_by_method(self, signer, text="Cliente Ficticio SRL", image=None):
        """The signer signs by method, as their own verified caller (no HTTP)."""
        prepared = self.prepare_signer(signer)
        return self.acting(prepared).action_sign(
            self.items_for(signer, text, image=image)
        )

    def sign_all(self, request):
        """Every active signer signs by method, in step order."""
        for signer in request.signer_ids.sorted(
            lambda s: (s._sign_workflow_step(), s.id)
        ):
            if signer.workflow_state not in ("signed", "replaced"):
                self.sign_by_method(signer)
        return request

    def acting(self, signer):
        """The signer as their own verified caller, in the "by method" session."""
        return signer._sign_workflow_as_signer(SESSION_DIGEST)

    def prepare_signer(self, signer):
        """What the signer does on the page before signing (R33, R43): open the
        page, accept the consent and, when the signer has a channel, verify a code
        in the "by method" session. Steps already done are not repeated, so tests
        that count e-mails can prepare the signer first."""
        if "consent_acceptance_ids" not in signer._fields:
            return signer
        acting = self.acting(signer)
        if acting._sign_workflow_act_gate():
            # Not the signer's turn, or closed: the test checks the refusal.
            return signer
        acting._sign_workflow_on_page_open()
        result = acting._sign_workflow_accept_consent()
        self.assertTrue(result.get("ok"), result)
        if not acting._sign_workflow_code_verified():
            with self.patch_codes(["246810"]):
                result = acting._sign_workflow_send_code()
            self.assertTrue(result.get("ok"), result)
            result = acting._sign_workflow_verify_code("246810")
            self.assertTrue(result.get("ok"), result)
        return signer

    def events(self, request, kind=None):
        events = request.evidence_event_ids.sorted("seq")
        if kind:
            events = events.filtered(lambda e: e.type == kind)
        return events

    def event_data(self, event):
        return json.loads(event.data)

    @contextmanager
    def patch_codes(self, codes=None):
        """R41: the code generator returns 482913, then 105577, then 730004, ..."""
        sequence = list(codes or CODES)
        Otp = self.env.registry["sign.oca.otp"]
        with patch.object(
            Otp, "_sign_workflow_new_code", autospec=True, side_effect=sequence
        ) as mocked:
            yield mocked

    def es(self, record):
        return record.with_context(lang=LANG)
