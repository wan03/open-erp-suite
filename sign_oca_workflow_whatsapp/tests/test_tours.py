# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Browser journeys of the WhatsApp code on the signer page (R133, R140, R141).

sign_oca's signer page loads its own asset bundle, without Odoo's tour runner, so
each journey is a short script run in the browser by `browser_js`, as in
sign_oca_workflow's journeys: wait for an element, click, type, or post a status
notification the way Meta would, and check the text the signer sees.
"""

import json

from odoo.tests import freeze_time, tagged

from odoo.addons.sign_oca_workflow.tests.common import SEND_AT

from .common import WEBHOOK_KEY, WhatsAppSignCommon, answer

RUNNER = """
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
async function run(steps) {
    try {
        for (const step of steps) {
            if (step.post) {
                const response = await fetch(step.post, {
                    method: "POST",
                    headers: step.headers,
                    body: step.body,
                });
                if (!response.ok) {
                    throw new Error("Notification refused: " + response.status);
                }
                continue;
            }
            if (step.absent) {
                await sleep(300);
                if (document.querySelector(step.absent)) {
                    throw new Error("Should not be shown: " + step.absent);
                }
                continue;
            }
            const el = await waitFor(
                step.selector,
                step.contains
                    ? (node) => node.textContent.includes(step.contains)
                    : (node) => !node.disabled
            );
            if (step.type !== undefined) {
                el.value = step.type;
                el.dispatchEvent(new Event("input", {bubbles: true}));
                el.dispatchEvent(new Event("change", {bubbles: true}));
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
    return RUNNER + f"run({json.dumps(steps)});"


@tagged("post_install", "-at_install")
# The clock ticks: the browser's shutdown waits on real time.
@freeze_time(SEND_AT, tick=True)
class TestWhatsAppJourneys(WhatsAppSignCommon):
    def test_tour_code_by_whatsapp_on_a_phone(self):
        """R133, R137, R140, R43 on a phone-sized screen: P1 asks for the code,
        sees that it was sent but not yet confirmed, then that WhatsApp reports
        it delivered, and verifies it."""
        self.browser_size = "390x844"
        self.touch_enabled = True
        q1 = self.make_wa_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        body, headers = self.status_webhook("wamid.OTP1", "delivered")
        steps = [
            {
                "selector": ".o_sign_workflow_identity",
                "contains": "Esta solicitud es para Cliente Ficticio SRL",
            },
            {"selector": "#o_sign_workflow_consent_check", "click": True},
            {"selector": ".o_sign_workflow_accept", "click": True},
            {
                "selector": ".o_sign_workflow_code",
                "contains": "Le enviaremos un código de 6 dígitos a +*******0101.",
            },
            {"selector": ".o_sign_workflow_send_code", "click": True},
            {
                "selector": ".o_sign_workflow_message",
                "contains": "Le enviamos un código de 6 dígitos a +*******0101.",
            },
            {
                "selector": ".o_sign_workflow_whatsapp_status",
                "contains": "WhatsApp todavía no confirma que llegó.",
            },
            {"absent": ".o_sign_workflow_email_fallback"},
            {
                "post": f"/gateway/whatsapp/{WEBHOOK_KEY}/update",
                "headers": headers,
                "body": body.decode(),
            },
            {
                "selector": ".o_sign_workflow_whatsapp_status",
                "contains": "WhatsApp informa que el mensaje llegó a su teléfono.",
            },
            {"selector": "#o_sign_workflow_code_input", "type": "482913"},
            {"selector": ".o_sign_workflow_verify", "click": True},
            {"selector": ".o_sign_workflow_message", "contains": "Código verificado."},
        ]
        self.meta.queue.append(answer("wamid.OTP1"))
        with self.patch_codes():
            self.browser_js(self.page_url(p1), journey(steps), timeout=180)
        self.assertEqual(len(self.meta.message_calls()), 1)
        otp = self.otps(p1)
        self.assertEqual((otp.state, otp.delivery_status), ("used", "delivered"))
        self.assertEqual(len(self.events(q1, "otp_verified")), 1)

    def test_tour_fallback_to_email(self):
        """R139, R141: Meta refused P1's WhatsApp code; minutes later the page
        says that WhatsApp could not deliver it and offers the e-mail; P1 gets the
        code by e-mail and verifies it."""
        self.company.sign_workflow_whatsapp_email_fallback = True
        q1 = self.make_wa_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        steps = [
            {
                "selector": ".o_sign_workflow_identity",
                "contains": "Esta solicitud es para Cliente Ficticio SRL",
            },
            {"selector": "#o_sign_workflow_consent_check", "click": True},
            {"selector": ".o_sign_workflow_accept", "click": True},
            {"selector": ".o_sign_workflow_send_code", "click": True},
            {
                "selector": ".o_sign_workflow_error",
                "contains": "No pudimos enviar el código.",
            },
            {
                "selector": ".o_sign_workflow_whatsapp_status",
                "contains": "WhatsApp no pudo entregar el mensaje.",
            },
            {
                "selector": ".o_sign_workflow_email_fallback",
                "contains": "Enviar el código por correo",
            },
        ]
        self.meta.queue_error(131026, "Message undeliverable", "Message undeliverable")
        with self.patch_codes():
            self.browser_js(self.page_url(p1), journey(steps), timeout=120)
        steps = [
            {
                "selector": ".o_sign_workflow_whatsapp_status",
                "contains": "WhatsApp no pudo entregar el mensaje.",
            },
            {"selector": ".o_sign_workflow_email_fallback", "click": True},
            {
                "selector": ".o_sign_workflow_message",
                "contains": "Le enviamos un código de 6 dígitos a c*****e@example.com.",
            },
            {
                "selector": ".o_sign_workflow_code",
                "contains": "Le enviaremos un código de 6 dígitos a "
                "c*****e@example.com.",
            },
            {"absent": ".o_sign_workflow_email_fallback"},
            {"selector": "#o_sign_workflow_code_input", "type": "105577"},
            {"selector": ".o_sign_workflow_verify", "click": True},
            {"selector": ".o_sign_workflow_message", "contains": "Código verificado."},
        ]
        with (
            # Past the wait between two codes (R45), whatever the first browser
            # run took.
            freeze_time("2027-03-01 13:05:00", tick=True),
            self.patch_codes(["105577"]),
            self.mock_mail_gateway(),
        ):
            self.browser_js(self.page_url(p1), journey(steps), timeout=120)
        p1.invalidate_recordset()
        self.assertEqual(p1.otp_channel, "email")
        changed = self.events(q1, "otp_channel_changed")
        self.assertEqual((len(changed), changed.actor), (1, "signer"))
        self.assertEqual(len(self.events(q1, "otp_verified")), 1)

    def test_tour_fallback_at_once_on_a_phone(self):
        """R45, R47, R141 (#311) on a phone-sized screen: Meta refuses P1's
        WhatsApp code; without waiting, P1 asks for the code by e-mail on the
        same page and verifies it. A code that was not delivered starts no
        wait."""
        self.browser_size = "390x844"
        self.touch_enabled = True
        self.company.sign_workflow_whatsapp_email_fallback = True
        q1 = self.make_wa_q1()
        self.send(q1)
        p1 = self.signer(q1, self.p1)
        steps = [
            {"selector": "#o_sign_workflow_consent_check", "click": True},
            {"selector": ".o_sign_workflow_accept", "click": True},
            {"selector": ".o_sign_workflow_send_code", "click": True},
            {
                "selector": ".o_sign_workflow_error",
                "contains": "No pudimos enviar el código.",
            },
            {"selector": ".o_sign_workflow_email_fallback", "click": True},
            {
                "selector": ".o_sign_workflow_message",
                "contains": "Le enviamos un código de 6 dígitos a c*****e@example.com.",
            },
            {"absent": ".o_sign_workflow_email_fallback"},
            {"selector": "#o_sign_workflow_code_input", "type": "105577"},
            {"selector": ".o_sign_workflow_verify", "click": True},
            {"selector": ".o_sign_workflow_message", "contains": "Código verificado."},
        ]
        self.meta.queue_error(131026, "Message undeliverable", "Message undeliverable")
        with self.patch_codes(), self.mock_mail_gateway():
            self.browser_js(self.page_url(p1), journey(steps), timeout=120)
        p1.invalidate_recordset()
        self.assertEqual(p1.otp_channel, "email")
        self.assertEqual(
            self.otps(p1).mapped("state"), ["failed", "used"], "WhatsApp, then e-mail"
        )
        self.assertEqual(len(self.events(q1, "otp_verified")), 1)
