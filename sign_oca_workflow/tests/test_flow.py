# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Signing order, groups, reminders and expiry (I2): tests 2 (steps), 4-13."""

import io

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import freeze_time, tagged
from odoo.tools.pdf import PdfReader

from .common import SEND_AT, make_png
from .test_public import PublicCommon

TURN = "Todavía no es su turno. Le avisaremos por correo cuando le toque firmar."


def count_images(resources, seen=None):
    """Image XObjects of a page's resources, looking inside form XObjects."""
    seen = set() if seen is None else seen
    resources = resources.get_object() if resources else {}
    xobjects = resources.get("/XObject") if resources else None
    if not xobjects:
        return 0
    count = 0
    for name in xobjects.get_object():
        reference = xobjects.get_object().raw_get(name)
        key = getattr(reference, "idnum", None) or id(reference)
        if key in seen:
            continue
        seen.add(key)
        xobject = reference.get_object()
        if xobject.get("/Subtype") == "/Image":
            count += 1
        elif xobject.get("/Subtype") == "/Form":
            count += count_images(xobject.get("/Resources"), seen)
    return count


def mails_to(mails, address):
    return [m for m in mails if m["email_to"] == [address]]


class FlowCommon(PublicCommon):
    def send(self, request, user=None):
        """Send, and deliver the invitations at once, so that later counts of
        e-mails only see what came after."""
        with self.mock_mail_gateway():
            super().send(request, user=user)
            self.env["mail.mail"].sudo().process_email_queue()
            self.sent_mails = list(self._mails)
        return request

    def send_and_collect(self, request):
        self.send(request)
        return self.sent_mails


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestFlow(FlowCommon):
    def run_job(self, at):
        with freeze_time(at), self.mock_mail_gateway():
            self.env["sign.oca.request"]._cron_sign_workflow()
            self.env["mail.mail"].sudo().process_email_queue()
            return list(self._mails)

    def test_02_only_the_open_step_is_invited(self):
        """R15, R16, R17 (test 2): exactly one e-mail, to P1, with «Paso 1 de 2» and
        the deadline; P2 waits."""
        q1 = self.make_q1()
        mails = self.send_and_collect(q1)
        self.assertEqual(len(mails), 1)
        self.assertEqual(mails[0]["email_to"], ["cliente@example.com"])
        self.assertIn("Paso 1 de 2", mails[0]["body"])
        self.assertIn("Fecha límite: 10/03/2027", mails[0]["body"])
        self.assertEqual(self.signer(q1, self.p1).workflow_state, "invited")
        p2 = self.signer(q1, self.p2)
        self.assertEqual(p2.workflow_state, "waiting")
        self.assertFalse(p2.invited_on)
        self.assertFalse(
            self.events(q1, "invited").filtered(lambda e: e.signer_key == "S2")
        )

    def test_04_template_steps(self):
        """R14 (test 4): a request generated from T1 gives each signer its role's
        step."""
        wizard = (
            self.env["sign.oca.template.generate"]
            .with_user(self.u1)
            .create(
                {
                    "template_id": self.t1.id,
                    "signer_ids": [
                        Command.create(
                            {"role_id": self.role_cliente.id, "partner_id": self.p1.id}
                        ),
                        Command.create(
                            {"role_id": self.role_empresa.id, "partner_id": self.p2.id}
                        ),
                    ],
                }
            )
        )
        request = wizard._generate()
        self.assertEqual(self.signer(request, self.p1).sign_step, 1)
        self.assertEqual(self.signer(request, self.p2).sign_step, 2)
        lines = {line.role_id: line.step for line in self.t1.step_ids}
        self.assertEqual(lines, {self.role_cliente: 1, self.role_empresa: 2})

    def test_04b_template_defaults(self):
        """R20, R23: a request takes the template's validity and reminders, else the
        company's; 0 days of validity means no expiry."""
        self.t1.write(
            {"validity_days": 5, "reminder_interval_days": 2, "reminder_limit": 4}
        )
        request = self.env["sign.oca.request"].create(
            {
                "name": "Con plantilla",
                "template_id": self.t1.id,
                "data": self.t1.data,
                "signatory_data": self.t1._get_signatory_data(),
            }
        )
        self.assertEqual(str(request.expiry_date), "2027-03-06")
        self.assertEqual(request.reminder_interval_days, 2)
        self.assertEqual(request.reminder_limit, 4)
        self.t1.validity_days = 0
        request = self.env["sign.oca.request"].create(
            {"name": "Sin vencimiento", "template_id": self.t1.id, "data": self.t1.data}
        )
        self.assertFalse(request.expiry_date)
        request = self.env["sign.oca.request"].create(
            {"name": "Sin plantilla", "data": self.t1.data}
        )
        self.assertEqual(str(request.expiry_date), "2027-03-31")
        self.assertEqual(request.reminder_interval_days, 3)
        self.assertEqual(request.reminder_limit, 3)

    def test_04c_past_deadline_cannot_be_sent(self):
        """R20: the expiry date cannot be before today at sending."""
        q1 = self.make_q1()
        q1.expiry_date = "2027-02-28"
        with self.assertRaises(UserError) as error:
            self.send(self.es(q1))
        self.assertEqual(str(error.exception), "La fecha límite ya pasó.")

    def test_05_next_step(self):
        """R18 (test 5): when P1 signs, P2 is invited with «Paso 2 de 2»; P1 gets no
        new e-mail."""
        q1 = self.make_q1()
        self.send(q1)
        # Consent and code first: the code e-mail is not what this test counts.
        p1 = self.prepare_signer(self.signer(q1, self.p1))
        with self.mock_mail_gateway():
            self.sign_by_method(p1)
            self.env["mail.mail"].sudo().process_email_queue()
        p2 = self.signer(q1, self.p2)
        self.assertEqual(p2.workflow_state, "invited")
        to_p2 = mails_to(self._mails, "gerente@example.com")
        self.assertEqual(len(to_p2), 1)
        self.assertIn("Paso 2 de 2", to_p2[0]["body"])
        self.assertFalse(mails_to(self._mails, "cliente@example.com"))

    def test_06_groups(self):
        """R13, R18 (test 6): both signers of step 1 are invited; step 2 opens when
        the last of them signs."""
        q2 = self.make_q2()
        self.send(q2)
        p1, p3, p2 = (self.signer(q2, p) for p in (self.p1, self.p3, self.p2))
        self.assertEqual((p1 | p3).mapped("workflow_state"), ["invited", "invited"])
        self.assertEqual(p2.workflow_state, "waiting")
        self.sign_by_method(p1)
        self.assertEqual(p2.workflow_state, "waiting")
        self.sign_by_method(p3)
        self.assertEqual(p2.workflow_state, "invited")

    def test_07_turn_enforced(self):
        """R19 (test 7): before their turn, a signer sees the turn page, cannot get
        the document and cannot sign by method."""
        q1 = self.make_q1()
        self.send(q1)
        p2 = self.signer(q1, self.p2)
        page = self.get(self.page_url(p2))
        self.assertEqual(page.status_code, 200)
        self.assertIn(TURN, page.text)
        self.assertEqual(self.get(self.page_url(p2, route="content")).status_code, 403)
        with self.assertRaises(ValidationError) as error:
            p2.with_user(self.u5).action_sign(self.items_for(p2))
        self.assertEqual(str(error.exception), TURN)
        self.assertFalse(p2.signed_on)

    def test_08_group_signatures_on_one_pdf(self):
        """R54 (test 8): two signers of a group sign one after the other; the PDF
        holds both images and the fingerprints follow each other."""
        q2 = self.make_q2()
        self.send(q2)
        p1, p3 = self.signer(q2, self.p1), self.signer(q2, self.p3)
        self.sign_by_method(p1, image=make_png(row=4))
        self.sign_by_method(p3, image=make_png(row=12))
        self.assertEqual(p3.sha256_before, p1.sha256_after)
        page = PdfReader(io.BytesIO(q2._sign_workflow_data_raw())).pages[0]
        self.assertEqual(count_images(page["/Resources"]), 2)

    def test_09_reminders(self):
        """R23, R24, R25 (test 9): reminders every 3 days up to the limit, only to
        invited signers."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        self.assertFalse(self.run_job("2027-03-04 12:59:00"))
        mails = self.run_job("2027-03-04 13:00:00")
        self.assertEqual(len(mails), 1)
        self.assertEqual(mails[0]["email_to"], ["cliente@example.com"])
        self.assertTrue(mails[0]["subject"].startswith("Recordatorio:"))
        self.assertIn("Todavía falta su firma.", mails[0]["body"])
        self.assertIn("La solicitud vence el 10/03/2027", mails[0]["body"])
        self.assertEqual(p1.reminders_sent, 1)
        self.assertEqual(str(p1.last_reminder_on), "2027-03-04 13:00:00")
        self.assertEqual(len(self.run_job("2027-03-07 13:00:00")), 1)
        self.assertEqual(p1.reminders_sent, 2)
        self.assertFalse(self.run_job("2027-03-10 13:00:00"))
        self.assertEqual(len(self.events(q1, "reminded")), 2)
        self.assertFalse(
            self.events(q1, "reminded").filtered(lambda e: e.signer_key == "S2")
        )

    def test_10_resend(self):
        """R26 (test 10): «Reenviar invitación» sends at once, past the limit."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        self.run_job("2027-03-04 13:00:00")
        self.run_job("2027-03-07 13:00:00")
        with freeze_time("2027-03-08 10:00:00"), self.mock_mail_gateway():
            p1.with_user(self.u1).action_sign_workflow_resend()
            self.env["mail.mail"].sudo().process_email_queue()
        self.assertEqual(len(mails_to(self._mails, "cliente@example.com")), 1)
        self.assertEqual(p1.reminders_sent, 3)
        reminded = self.events(q1, "reminded")
        self.assertEqual(len(reminded), 3)
        self.assertEqual(self.event_data(reminded[-1])["to"], "c*****e@example.com")
        with self.assertRaises(UserError):
            self.signer(q1, self.p2).with_user(self.u1).action_sign_workflow_resend()

    def test_11_expiry_without_the_job(self):
        """R21 (test 11): the request can be signed until the end of its expiry date
        in the company's time zone, even before the job runs."""
        q1 = self.make_q1()
        self.send(q1)
        with freeze_time("2027-03-11 03:30:00"):
            self.sign_by_method(self.signer(q1, self.p1))
        self.assertTrue(self.signer(q1, self.p1).signed_on)
        other = self.make_q1()
        self.send(other)
        p1 = self.signer(other, self.p1)
        with (
            freeze_time("2027-03-11 04:00:00"),
            self.assertRaises(ValidationError) as e,
        ):
            self.sign_by_method(self.es(p1))
        self.assertEqual(str(e.exception), "Esta solicitud ya no se puede firmar.")
        self.assertFalse(p1.signed_on)

    def test_12_expiry_job(self):
        """R22 (test 12): the job expires the request, writes the event, e-mails the
        responsible and the invited signers, and gives the responsible an
        activity; the signer's link says when it expired."""
        q1 = self.make_q1()
        self.send(q1)
        mails = self.run_job("2027-03-11 04:05:00")
        self.assertEqual(q1.state, "5_expired")
        self.assertEqual(len(self.events(q1, "expired")), 1)
        self.assertEqual(len(mails_to(mails, "ana@example.com")), 1)
        to_p1 = mails_to(mails, "cliente@example.com")
        self.assertEqual(len(to_p1), 1)
        self.assertEqual(
            to_p1[0]["subject"],
            "Solicitud vencida: Contrato de servicios (FIRMA-2027-00001)",
        )
        self.assertIn(
            "La solicitud venció el 10/03/2027 sin completarse.", to_p1[0]["body"]
        )
        self.assertFalse(mails_to(mails, "gerente@example.com"))
        activity = q1.activity_ids.filtered(lambda a: a.user_id == self.u1)
        self.assertIn("Solicitud de firma vencida", activity.mapped("summary"))
        self.assertTrue(q1.closed_on)
        with freeze_time("2027-03-11 05:00:00"):
            page = self.get(self.page_url(self.signer(q1, self.p1)))
        self.assertIn("Esta solicitud venció el 10/03/2027.", page.text)
        # Running again changes nothing.
        self.assertFalse(self.run_job("2027-03-11 05:05:00"))
        self.assertEqual(len(self.events(q1, "expired")), 1)

    def test_13_change_expiry(self):
        """R27 (test 13): «Cambiar fecha límite» writes an event; an expired
        request cannot be reopened."""
        q1 = self.make_q1()
        self.send(q1)
        wizard = (
            self.env["sign.oca.workflow.expiry"]
            .with_user(self.u1)
            .create(
                {
                    "request_id": q1.id,
                    "expiry_date": "2027-03-20",
                    "reason": "Cliente de viaje",
                }
            )
        )
        wizard.action_apply()
        self.assertEqual(str(q1.expiry_date), "2027-03-20")
        event = self.events(q1, "expiry_changed")
        self.assertEqual(
            self.event_data(event),
            {"old": "2027-03-10", "new": "2027-03-20", "reason": "Cliente de viaje"},
        )
        self.run_job("2027-03-21 04:05:00")
        self.assertEqual(q1.state, "5_expired")
        wizard = (
            self.env["sign.oca.workflow.expiry"]
            .with_user(self.u1)
            .create({"request_id": q1.id, "expiry_date": False, "reason": "Otra vez"})
        )
        with self.assertRaises(UserError) as error:
            self.es(wizard).action_apply()
        self.assertEqual(
            str(error.exception),
            "Una solicitud vencida no se puede reabrir. Cree una nueva.",
        )

    def test_13b_expiry_only_later(self):
        """R27: the new date is later than the current one, or empty."""
        q1 = self.make_q1()
        self.send(q1)
        wizard = (
            self.env["sign.oca.workflow.expiry"]
            .with_user(self.u1)
            .create(
                {"request_id": q1.id, "expiry_date": "2027-03-05", "reason": "x y z"}
            )
        )
        with self.assertRaises(UserError):
            wizard.action_apply()
        wizard.expiry_date = False
        wizard.action_apply()
        self.assertFalse(q1.expiry_date)

    def test_r143_own_documents_only(self):
        """R143: a user of «Own Documents Only» manages only the requests they are
        responsible for."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        with self.assertRaises(UserError):
            p1.with_user(self.u3).action_sign_workflow_resend()
