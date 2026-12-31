# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys on the signer page: test 61 (refusing).

sign_oca's signer page loads its own asset bundle, without Odoo's tour runner, so
each journey is a short script of steps run in the browser by `browser_js`: wait
for an element, click or type, and finally check the text the signer sees.
"""

import json

from odoo.tests import freeze_time, tagged

from .common import SEND_AT
from .test_signer_page import SignerPageCommon

STEP_RUNNER = """
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
async function waitFor(selector, test) {
    for (let i = 0; i < 300; i++) {
        const el = document.querySelector(selector);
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
}
async function run(steps) {
    try {
        for (const step of steps) {
            const el = await waitFor(
                step.selector,
                step.contains
                    ? (node) => node.textContent.includes(step.contains)
                    : (node) => !node.disabled
            );
            if (step.type !== undefined) {
                typeIn(el, step.type);
            } else if (step.click) {
                el.click();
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
class TestSignerPageJourneys(SignerPageCommon):
    browser_size = "1366x768"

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
