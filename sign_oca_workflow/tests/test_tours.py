# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys: test 60 (signing in order), 61 (refusing) and 62 (the
public check page).

sign_oca's signer page loads its own asset bundle, without Odoo's tour runner, so
each journey is a short script of steps run in the browser by `browser_js`: wait
for an element, click or type, and finally check the text the signer sees.
"""

import base64
import json
from unittest.mock import patch

from odoo.http import request as http_request
from odoo.tests import freeze_time, tagged

from .common import SEND_AT
from .test_completion import SUBJECT, CompletionCommon

STEP_RUNNER = """
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
function root(step) {
    if (!step.frame) {
        return document;
    }
    const frame = document.querySelector("iframe.o_sign_oca_iframe");
    return frame && frame.contentDocument;
}
async function waitFor(selector, test, step) {
    for (let i = 0; i < 300; i++) {
        const where = root(step || {});
        const el = where && where.querySelector(selector);
        if (el && (!test || test(el))) {
            return el;
        }
        await sleep(100);
    }
    throw new Error("Step not reached: " + selector);
}
function typeIn(el, value) {
    el.value = value;
    el.dispatchEvent(new Event("input", {bubbles: true}));
    el.dispatchEvent(new Event("change", {bubbles: true}));
}
function pickFile(el, base64, name) {
    const bytes = Uint8Array.from(atob(base64), (c) => c.charCodeAt(0));
    const transfer = new DataTransfer();
    transfer.items.add(new File([bytes], name, {type: "application/pdf"}));
    el.files = transfer.files;
    el.dispatchEvent(new Event("change", {bubbles: true}));
}
async function run(steps) {
    try {
        for (const step of steps) {
            const el = await waitFor(
                step.selector,
                step.contains
                    ? (node) => node.textContent.includes(step.contains)
                    : (node) => !node.disabled,
                step
            );
            if (step.type !== undefined) {
                typeIn(el, step.type);
            } else if (step.file) {
                pickFile(el, step.file, step.name);
            } else if (step.unload) {
                // The page reloads after signing: success is the reload itself,
                // unless the page shows an error first.
                const unloaded = new Promise((resolve) =>
                    window.addEventListener("beforeunload", resolve)
                );
                el.click();
                const failed = waitFor(".o_sign_workflow_error").then((node) => {
                    throw new Error(node.textContent);
                });
                await Promise.race([unloaded, failed]);
            } else if (step.click) {
                el.click();
            }
            if (step.pause) {
                await sleep(step.pause);
            }
        }
        console.log("test successful");
    } catch (error) {
        console.error(error.message || String(error));
    }
}
"""


def journey(steps):
    return STEP_RUNNER + f"run({json.dumps(steps)});"


@tagged("post_install", "-at_install")
# The clock ticks: the browser's shutdown waits on real time.
@freeze_time(SEND_AT, tick=True)
class TestSignerPageJourneys(CompletionCommon):
    browser_size = "1366x768"

    def signer_steps(self, name, code=None, text=None):
        steps = [
            {
                "selector": ".o_sign_workflow_identity",
                "contains": f"Esta solicitud es para {name}",
            },
            {"selector": "#o_sign_workflow_consent_check", "click": True},
            {"selector": ".o_sign_workflow_accept", "click": True},
        ]
        if code:
            steps += [
                {"selector": ".o_sign_workflow_send_code", "click": True},
                {"selector": ".o_sign_workflow_message", "contains": "Le enviamos"},
                {"selector": "#o_sign_workflow_code_input", "type": code},
                {"selector": ".o_sign_workflow_verify", "click": True},
                {"selector": ".o_sign_workflow_message", "contains": "verificado"},
            ]
        if text:
            steps.append(
                {
                    "selector": ".o_sign_oca_field input[type='text']",
                    "frame": True,
                    "type": text,
                }
            )
        steps += [
            # The signature field: the dialog draws the signer's name.
            {
                "selector": ".o_sign_oca_field:not(:has(input)) > div",
                "frame": True,
                "click": True,
            },
            {"selector": ".modal .modal-footer .btn-primary", "click": True},
            {"selector": "#sign_oca_button", "unload": True},
        ]
        return steps

    def test_60a_sending_from_the_back_end(self):
        """R15-R17 (test 60, back end): U1 sends T1 to P1 and P2 from the
        templates list; the request is sent with its reference and only P1, at
        step 1, is invited."""
        with self.mock_mail_gateway():
            self.start_tour(
                "/odoo/action-sign_oca.sign_oca_template_act_window",
                "sign_oca_workflow_send",
                login=self.u1.login,
                timeout=180,
            )
            self.env["mail.mail"].sudo().process_email_queue()
            mails = list(self._mails)
        request = self.env["sign.oca.request"].search(
            [("template_id", "=", self.t1.id)], order="id desc", limit=1
        )
        self.assertEqual(request.state, "0_sent")
        self.assertTrue(request.workflow_ref.startswith("FIRMA-"))
        p1, p2 = self.signer(request, self.p1), self.signer(request, self.p2)
        self.assertEqual((p1.workflow_state, p2.workflow_state), ("invited", "waiting"))
        self.assertEqual((p1.otp_channel, p2.otp_channel), ("email", "none"))
        self.assertEqual(
            [m["email_to"] for m in mails if "Documento para firmar" in m["subject"]],
            [["cliente@example.com"]],
        )

    def test_60_signing_in_order(self):
        """R15-R18, R33, R39, R43, R51, R91 (test 60): P1 accepts, verifies the
        code, fills the text, signs; then P2 (no code) accepts and signs. The
        request completes and the signers get the signed document."""
        q1 = self.make_q1()
        self.send(q1)
        p1, p2 = self.signer(q1, self.p1), self.signer(q1, self.p2)
        with self.patch_codes():
            self.browser_js(
                self.page_url(p1),
                journey(
                    self.signer_steps(
                        "Cliente Ficticio SRL",
                        code="482913",
                        text="Cliente Ficticio SRL",
                    )
                ),
                timeout=180,
            )
        p1.invalidate_recordset()
        self.assertEqual(p1.workflow_state, "signed")
        self.assertEqual(p2.workflow_state, "invited")
        with self.mock_mail_gateway():
            self.env["mail.mail"].sudo().process_email_queue()
            self.browser_js(
                self.page_url(p2),
                journey(self.signer_steps("Gerente Ficticio")),
                timeout=180,
            )
            self.env["mail.mail"].sudo().process_email_queue()
            mails = list(self._mails)
        q1.invalidate_recordset()
        self.assertEqual(q1.state, "2_signed")
        to_signers = [
            m["email_to"][0]
            for m in mails
            if m["subject"] == SUBJECT and m["email_to"][0] != "ana@example.com"
        ]
        self.assertEqual(
            sorted(to_signers), ["cliente@example.com", "gerente@example.com"]
        )
        signed = self.event_data(self.events(q1, "signed")[0])
        self.assertTrue(signed["fields"][0]["value_sha256"])

    def test_62_check_page(self):
        """R82 (test 62): the visitor picks the final PDF; the page shows the
        «Coincide…» text, and only the fingerprint reached the server."""
        q1 = self.complete_q1()
        final = base64.b64decode(q1.data)
        Request = self.env.registry["sign.oca.request"]
        original = Request._sign_workflow_check_lookup
        bodies = []

        def spy(records, code=None, fingerprint=None):
            bodies.append(http_request.httprequest.get_data())
            return original(records, code=code, fingerprint=fingerprint)

        steps = [
            {
                "selector": "#o_sign_workflow_check_pdf",
                "file": base64.b64encode(final).decode(),
                "name": "contrato.pdf",
            },
            {
                "selector": "#o_sign_workflow_check_sha256",
                "contains": "",
                "pause": 500,
            },
            {"selector": ".o_sign_workflow_check_submit", "click": True},
            {
                "selector": ".o_sign_workflow_check_result",
                "contains": "Coincide con el documento firmado FIRMA-2027-00001",
            },
        ]
        with patch.object(Request, "_sign_workflow_check_lookup", spy):
            self.browser_js("/verificar-firma", journey(steps), timeout=120)
        self.assertEqual(len(bodies), 1)
        params = json.loads(bodies[0])["params"]
        self.assertEqual(params, {"code": "", "sha256": q1.final_sha256})
        self.assertLess(len(bodies[0]), 300)

    def test_61_refuse_in_the_browser(self):
        """R33, R39, R43, R61 (test 61): P1 opens the link, accepts, verifies the
        code, refuses with a reason and sees the refusal text."""
        q1 = self.make_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        steps = [
            {
                "selector": ".o_sign_workflow_identity",
                "contains": "Esta solicitud es para Cliente Ficticio SRL",
            },
            {
                "selector": ".o_sign_workflow_consent_text",
                "contains": "Acuerdo para firmar por medios electrónicos",
            },
            {"selector": "#o_sign_workflow_consent_check", "click": True},
            {"selector": ".o_sign_workflow_accept", "click": True},
            {"selector": ".o_sign_workflow_send_code", "click": True},
            {
                "selector": ".o_sign_workflow_message",
                "contains": "Le enviamos un código de 6 dígitos a c*****e@example.com.",
            },
            {"selector": "#o_sign_workflow_code_input", "type": "482913"},
            {"selector": ".o_sign_workflow_verify", "click": True},
            {"selector": ".o_sign_workflow_message", "contains": "Código verificado."},
            {"selector": ".o_sign_workflow_refuse_open", "click": True},
            {"selector": "#o_sign_workflow_reason", "type": "Los montos no coinciden"},
            {"selector": ".o_sign_workflow_refuse_confirm", "click": True},
            {
                "selector": ".o_sign_workflow_message",
                "contains": "Rechazó la firma. Avisamos a Firmas de Prueba SRL.",
            },
        ]
        with self.patch_codes():
            self.browser_js(self.page_url(p1), journey(steps), timeout=120)
        q1.invalidate_recordset()
        p1.invalidate_recordset()
        self.assertEqual(q1.state, "4_refused")
        self.assertEqual(p1.refusal_reason, "Los montos no coinciden")
        self.assertEqual(len(self.events(q1, "consent_accepted")), 1)
        self.assertEqual(len(self.events(q1, "otp_verified")), 1)
