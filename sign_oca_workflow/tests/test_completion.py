# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Completion (I4): final stamp, evidence package and offline check, certificate,
completion e-mails, downloads and the public check page: tests 35-41."""

import base64
import io
import json
import os
import subprocess
import sys
import tempfile

from odoo.tests import freeze_time, tagged
from odoo.tools.misc import file_path
from odoo.tools.pdf import PdfReader

from .common import SEND_AT, sha256
from .test_flow import mails_to
from .test_signer_page import SignerPageCommon

REF = "FIRMA-2027-00001"
H_RE = r"^[0-9a-f]{64}$"
CODE_RE = r"^[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}$"
NOT_FOUND = (
    "No encontramos un documento firmado con ese código o esa huella. Esto no prueba "
    "que el documento sea falso: compruebe que eligió el archivo que recibió por "
    "correo, sin abrirlo y guardarlo de nuevo."
)
SUBJECT = f"Documento firmado: Contrato de servicios ({REF})"


def pdf_texts(raw):
    reader = PdfReader(io.BytesIO(raw), strict=False)
    texts = []
    for page in reader.pages:
        extract = getattr(page, "extract_text", None) or page.extractText
        texts.append(extract() or "")
    return texts


class CompletionCommon(SignerPageCommon):
    def complete_q1(self, **values):
        q1 = self.make_q1(**values)
        self.send(q1)
        with self.mock_mail_gateway():
            self.sign_all(q1)
            self.env["mail.mail"].sudo().process_email_queue()
            self.completion_mails = list(self._mails)
        return q1

    def attachment(self, request, name):
        return (
            self.env["ir.attachment"]
            .sudo()
            .search(
                [
                    ("res_model", "=", "sign.oca.request"),
                    ("res_id", "=", request.id),
                    ("name", "=", name),
                ]
            )
        )

    def check(self, **params):
        return self.rpc("/verificar-firma/consulta", **params)


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestCompletion(CompletionCommon):
    def test_35_evidence_package_and_script(self):
        """R80, R81 (test 35): the package, and the offline script on it."""
        q1 = self.complete_q1()
        self.assertEqual(q1.state, "2_signed")
        package = self.attachment(q1, f"Evidencia {REF}.json")
        self.assertEqual(len(package), 1)
        raw = package.raw
        values = json.loads(raw)
        self.assertEqual(values["format"], "sign_oca_workflow.evidence/1")
        self.assertEqual(len(values["signers"]), 2)
        completed = self.events(q1, "completed")
        self.assertEqual(values["chain_head"], completed.hash)
        final = base64.b64decode(q1.data)
        self.assertEqual(values["documents"]["final_sha256"], sha256(final))
        self.assertEqual(values["documents"]["original_sha256"], self.h0)
        self.assertEqual(q1.package_sha256, sha256(raw))
        self.assertEqual(values["events"][-1]["hash"], completed.hash)
        self.assertEqual(values["request"]["reference"], REF)
        signer = values["signers"][0]
        self.assertEqual(signer["key"], "S1")
        self.assertEqual(signer["consent"]["version"], 1)
        self.assertEqual(signer["code"]["channel"], "email")
        self.assertEqual(signer["code"]["destination"], "c*****e@example.com")
        script = file_path("sign_oca_workflow/tools/verificar_evidencia.py")
        with tempfile.TemporaryDirectory() as folder:
            json_path = os.path.join(folder, "evidencia.json")
            pdf_path = os.path.join(folder, "documento.pdf")
            with open(json_path, "wb") as handle:
                handle.write(raw)
            with open(pdf_path, "wb") as handle:
                handle.write(final)
            run = subprocess.run(
                [sys.executable, "-I", script, json_path, pdf_path],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
            self.assertIn("coincide", run.stdout)
            # One character of one event's address changed.
            values["events"][2]["ip"] = values["events"][2]["ip"] + "9"
            with open(json_path, "w", encoding="utf-8") as handle:
                json.dump(values, handle, ensure_ascii=False, indent=2)
            run = subprocess.run(
                [sys.executable, "-I", script, json_path],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(run.returncode, 1, run.stdout + run.stderr)
            self.assertIn(f"evento {values['events'][2]['seq']}", run.stdout)

    def test_38_final_stamp(self):
        """R86 (test 38): verification code, footer on every page, final hash."""
        q1 = self.complete_q1()
        self.assertRegex(q1.verification_code, CODE_RE)
        final = base64.b64decode(q1.data)
        texts = pdf_texts(final)
        self.assertTrue(texts)
        for text in texts:
            flat = " ".join(text.split())
            self.assertIn(
                f"Firmado electrónicamente · {REF} · Verificación: "
                "https://erp.example.com/verificar-firma · Código",
                flat,
            )
            self.assertIn(q1.verification_code, flat)
        self.assertEqual(q1.final_sha256, sha256(final))
        self.assertEqual(q1.current_sha256, q1.final_sha256)
        event = self.events(q1, "completed")
        data = self.event_data(event)
        self.assertEqual(data["final_sha256"], q1.final_sha256)
        self.assertEqual(data["verification_code"], q1.verification_code)
        self.assertEqual(data["signers"], 2)

    def test_38b_no_stamp(self):
        """R86 (test 38): with «Sellar las páginas» off, the last signature is the
        final document."""
        self.company.sign_workflow_stamp_pages = False
        q1 = self.complete_q1()
        final = base64.b64decode(q1.data)
        for text in pdf_texts(final):
            self.assertNotIn("Firmado electrónicamente", text)
        self.assertEqual(q1.final_sha256, sha256(final))
        self.assertEqual(q1.final_sha256, self.signer(q1, self.p2).sha256_after)
        self.assertRegex(q1.verification_code, CODE_RE)

    def test_39_certificate(self):
        """R87, R88, R90 (test 39): what the certificate shows."""
        q1 = self.complete_q1()
        html = (
            self.env["ir.actions.report"]
            ._render_qweb_html("sign_oca_workflow.action_report_certificate", q1.ids)[0]
            .decode()
        )
        completed = self.events(q1, "completed")
        for expected in (
            self.h0,
            q1.final_sha256,
            q1.package_sha256,
            completed.hash,
            REF,
            "Cliente Ficticio SRL",
            "Gerente Ficticio",
            "Sin código",
            "c*****e@example.com",
            "Este certificado describe cómo se firmó el documento indicado.",
            "Cómo comprobar este documento",
            "Qué prueba este certificado y qué no",
        ):
            self.assertIn(expected, html)
        certificate = self.attachment(q1, f"Certificado {REF}.pdf")
        self.assertEqual(len(certificate), 1)
        event = self.events(q1, "certificate_issued")
        self.assertEqual(len(event), 1)
        data = self.event_data(event)
        self.assertEqual(data["certificate_sha256"], sha256(certificate.raw))
        self.assertEqual(data["package_sha256"], q1.package_sha256)
        self.assertRegex(data["certificate_sha256"], H_RE)


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestCompletionMails(CompletionCommon):
    def sign_through_the_page(self, request):
        """Both signers act on their pages, so that their addresses are kept."""
        p1 = self.signer(request, self.p1)
        self.open_page(p1)
        self.accept(p1)
        with self.patch_codes():
            self.send_code(p1)
        self.assertTrue(self.verify(p1, "482913").get("ok"))
        self.assertNotIn("error", self.sign_by_route(p1) or {})
        # P2's invitation leaves now: only what P2's signature sends is counted.
        with self.mock_mail_gateway():
            self.env["mail.mail"].sudo().process_email_queue()
        p2 = self.signer(request, self.p2)
        self.open_page(p2)
        self.accept(p2)
        with self.mock_mail_gateway():
            self.assertNotIn("error", self.sign_by_route(p2) or {})
            self.env["mail.mail"].sudo().process_email_queue()
            return list(self._mails)

    def certificate_of(self, mail):
        names = [attachment[0] for attachment in mail["attachments"]]
        self.assertEqual(
            sorted(names), sorted([f"Certificado {REF}.pdf", "contrato.pdf"])
        )
        content = dict((a[0], a[1]) for a in mail["attachments"])
        raw = content[f"Certificado {REF}.pdf"]
        return raw.decode() if isinstance(raw, bytes) else raw

    def test_40_completion_mails(self):
        """R91, R109 (test 40): three e-mails with two attachments; signers get
        the masked version, the responsible the complete one."""
        q1 = self.make_q1()
        self.send(q1)
        mails = self.sign_through_the_page(q1)
        q1.invalidate_recordset()
        self.assertEqual(q1.state, "2_signed")
        completed = [m for m in mails if m["subject"] == SUBJECT]
        self.assertEqual(
            sorted(m["email_to"][0] for m in completed),
            ["ana@example.com", "cliente@example.com", "gerente@example.com"],
        )
        body = completed[0]["body"]
        self.assertIn(
            "Todos los firmantes firmaron «Contrato de servicios». Adjuntamos el "
            "documento firmado y el certificado de finalización. Guarde ambos "
            "archivos: el certificado le permite comprobar más adelante que el "
            "documento no cambió.",
            body,
        )
        # sign_oca's own copy is not sent.
        self.assertFalse([m for m in mails if m["subject"] not in (SUBJECT,)])
        to_p1 = mails_to(completed, "cliente@example.com")[0]
        p1_certificate = self.certificate_of(to_p1)
        self.assertIn("g*****e@example.com", p1_certificate)
        self.assertIn("127.0.0.x", p1_certificate)
        self.assertNotIn("gerente@example.com", p1_certificate)
        # P1's own data is complete.
        self.assertIn("cliente@example.com", p1_certificate)
        to_u1 = mails_to(completed, "ana@example.com")[0]
        u1_certificate = self.certificate_of(to_u1)
        self.assertIn("gerente@example.com", u1_certificate)
        self.assertIn("127.0.0.1", u1_certificate)

    def test_40b_full_party_data(self):
        """R109 (test 40): with L3 `full`, P1's certificate shows P2's e-mail."""
        self.company.sudo().write({"sign_workflow_certificate_party_data": "full"})
        q1 = self.make_q1()
        self.send(q1)
        mails = self.sign_through_the_page(q1)
        to_p1 = mails_to(
            [m for m in mails if m["subject"] == SUBJECT], "cliente@example.com"
        )[0]
        self.assertIn("gerente@example.com", self.certificate_of(to_p1))

    def test_40c_copy_flag_off(self):
        """R91: with the copy flag off, only the responsible gets the e-mail."""
        self.company.sign_oca_send_sign_request_copy = False
        q1 = self.complete_q1()
        completed = [m for m in self.completion_mails if m["subject"] == SUBJECT]
        self.assertEqual([m["email_to"] for m in completed], [["ana@example.com"]])
        self.assertEqual(q1.state, "2_signed")

    def test_41_downloads(self):
        """R92 (test 41): downloads from the signer link for 30 days."""
        q1 = self.complete_q1()
        p1 = self.signer(q1, self.p1)
        with freeze_time("2027-03-30 13:00:00"):
            page = self.open_page(p1)
            self.assertIn("Documento firmado", page.text)
            for kind in ("document", "certificate"):
                url = f"/sign_oca_workflow/download/{p1.id}/{p1.access_token}/{kind}"
                self.assertIn(url, page.text)
                response = self.get(url)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.content)
            self.assertEqual(response.content, self.attachment_of_signer(p1).raw)
        downloads = self.events(q1, "downloaded")
        self.assertEqual(
            [self.event_data(e)["file"] for e in downloads], ["document", "certificate"]
        )
        with freeze_time("2027-04-01 13:00:00"):
            page = self.open_page(p1)
            self.assertIn(
                "El enlace para descargar venció. Pida una copia a firmas@example.com.",
                page.text,
            )
            response = self.get(
                f"/sign_oca_workflow/download/{p1.id}/{p1.access_token}/document"
            )
            self.assertEqual(response.status_code, 403)
        self.assertEqual(len(self.events(q1, "downloaded")), 2)

    def attachment_of_signer(self, signer):
        return (
            self.env["ir.attachment"]
            .sudo()
            .search(
                [
                    ("res_model", "=", "sign.oca.request.signer"),
                    ("res_id", "=", signer.id),
                ]
            )
        )


@tagged("post_install", "-at_install")
@freeze_time(SEND_AT)
class TestCheckPage(CompletionCommon):
    def test_36_check_page(self):
        """R82 (test 36): by code or final fingerprint; nothing for the original
        or for a cancelled request."""
        q1 = self.complete_q1()
        response = self.get("/verificar-firma")
        self.assertEqual(response.status_code, 200)
        self.assertIn("Código de verificación", response.text)
        self.assertEqual(response.headers.get("Referrer-Policy"), "no-referrer")
        expected = (
            f"Coincide con el documento firmado {REF} de Firmas de Prueba SRL, "
            f"completado el 01/03/2027. Firmantes: 2. Huella del documento firmado: "
            f"{q1.final_sha256}."
        )
        result = self.check(code=q1.verification_code).json()["result"]
        self.assertEqual(result, {"found": True, "message": expected})
        self.assertNotIn("Cliente Ficticio", json.dumps(result, ensure_ascii=False))
        lower = q1.verification_code.replace("-", "").lower()
        self.assertEqual(self.check(code=lower).json()["result"]["found"], True)
        result = self.check(sha256=q1.final_sha256.upper()).json()["result"]
        self.assertEqual(result, {"found": True, "message": expected})
        result = self.check(sha256=self.h0).json()["result"]
        self.assertEqual(result, {"found": False, "message": NOT_FOUND})
        cancelled = self.make_q1()
        self.send(cancelled)
        internal_code = "ABCD-EFGH-JKLM"
        self.env.cr.execute(
            "UPDATE sign_oca_request SET verification_code = %s WHERE id = %s",
            [internal_code, cancelled.id],
        )
        cancelled.with_user(self.u1).cancel(reason="Error en el anexo")
        result = self.check(code=internal_code).json()["result"]
        self.assertEqual(result, {"found": False, "message": NOT_FOUND})

    def test_37_rate_limit(self):
        """R83 (test 37): the 11th lookup in a minute answers 429."""
        for _number in range(10):
            response = self.check(code="AAAA-BBBB-CCCC")
            self.assertEqual(response.status_code, 200)
        response = self.check(code="AAAA-BBBB-CCCC")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(
            response.json()["result"],
            {"found": False, "message": "Demasiadas consultas. Espere un minuto."},
        )
        with freeze_time("2027-03-01 13:01:01"):
            self.assertEqual(self.check(code="AAAA-BBBB-CCCC").status_code, 200)

    def test_r82_no_code_no_lookup(self):
        """R82: an empty question is not a lookup of every request."""
        self.complete_q1()
        result = self.check(code="", sha256="").json()["result"]
        self.assertEqual(result["found"], False)
