/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * specs/payment_charge_request.md, acceptance tests 70-73: a charge made in the
 * backend and paid by the customer on its public page, with Community's demo
 * provider or its wire transfer.
 */
import {registry} from "@web/core/registry";

const tours = registry.category("web_tour.tours");
const TRANSFER_TEXT = "Transfiera a Banco Coral, cuenta 000-0000000-0";

function checkNoHorizontalScroll(selector) {
    const el = document.querySelector(selector) || document.body;
    const width = document.documentElement.clientWidth;
    if (el.scrollWidth > width + 1 || document.body.scrollWidth > width + 1) {
        throw new Error(
            `Horizontal scrolling: ${el.scrollWidth}px or ${document.body.scrollWidth}px for ${width}px`
        );
    }
}

/* On a phone the form's header buttons are folded into a menu. */
function reachHeaderButton(name) {
    return {
        content: `Reach the "${name}" button`,
        trigger: ".o_form_view .o_form_statusbar",
        async run() {
            const button = document.querySelector(
                `.o_form_statusbar button[name="${name}"]`
            );
            if (button && button.offsetParent) {
                return;
            }
            const toggle = document.querySelector(
                ".o_form_statusbar .o_statusbar_buttons .dropdown-toggle"
            );
            if (!toggle) {
                throw new Error(`No "${name}" button and no menu`);
            }
            toggle.click();
        },
    };
}

function wizardSteps() {
    const steps = [
        reachHeaderButton("action_open_charge_wizard"),
        {
            content: "Cobrar",
            trigger: 'button[name="action_open_charge_wizard"]:visible',
            run: "click",
        },
        {
            content: "Amount",
            trigger: '.modal .o_field_widget[name="amount"] input',
            run: "edit 5900",
        },
        {
            content: "Concept",
            trigger: '.modal .o_field_widget[name="description"] input',
            run: (helpers) => helpers.edit("Juego de sillas (anticipo)"),
        },
        {
            content: "The fields fit the screen",
            trigger: ".modal .o_charge_wizard_form",
            run: () => checkNoHorizontalScroll(".modal .modal-content"),
        },
        {
            content: "Vista previa",
            trigger: '.modal button[name="action_preview"]',
            run: "click",
        },
        {
            content: "The preview shows the amount",
            trigger: '.modal .o_charge_summary .o_charge_amount:contains("5,900.00")',
        },
        {
            content: "Demo is among the methods offered",
            trigger: '.modal .o_charge_methods:contains("Demo")',
            run: () => checkNoHorizontalScroll(".modal .modal-content"),
        },
        {
            content: "Crear enlace",
            trigger: '.modal button[name="action_create_link"]',
            run: "click",
        },
        {
            content: "Copy the link",
            trigger: '.modal .o_charge_link_field:contains("/cobro/") button',
            async run(helpers) {
                // Headless browsers refuse clipboard writes; keep what was copied.
                const copied = [];
                navigator.clipboard.writeText = async (value) => copied.push(value);
                await helpers.click();
                if (!copied.length || !copied[0].includes("/cobro/")) {
                    throw new Error("The link was not copied");
                }
            },
        },
        {
            content: "Listo",
            trigger: '.modal button[name="action_done"]',
            run: "click",
        },
        {
            content: "The charge is open",
            trigger: '.o_form_view .o_field_widget[name="name"]:contains("COB/")',
        },
    ];
    return steps;
}

tours.add("payment_charge_request_demo_create_tour", {
    steps: () => wizardSteps(),
});

tours.add("payment_charge_request_demo_opportunity_tour", {
    steps: () => wizardSteps(),
});

tours.add("payment_charge_request_demo_opportunity_button_tour", {
    steps: () => [
        {
            content: "The opportunity's smart button: 1 charge, RD$ 5,900.00",
            trigger:
                'button[name="action_view_charge_requests"]:contains("1"):contains("5,900.00")',
        },
        {
            content: "Collected under the expected revenue",
            trigger: '.o_charge_collected:contains("5,900.00")',
        },
    ],
});

tours.add("payment_charge_request_demo_pay_tour", {
    steps: () => [
        {
            content: "Who charges",
            trigger: '.o_charge_company_name:contains("Muebles Coral SRL")',
        },
        {
            content: "How much",
            trigger: '.o_charge_amount:contains("5,900.00")',
        },
        {
            content: "Demo is a test provider: the page says so",
            trigger: '.o_charge_root:contains("Modo de prueba: este pago no es real.")',
        },
        {
            content: "Choose Demo",
            trigger: "input[name='o_payment_radio'][data-payment-method-code='demo']",
            run: "click",
        },
        {
            content: "Demo card number",
            trigger: "input[name='customer_input']",
            run: "edit 4242",
        },
        {
            content: "The page fits the screen",
            trigger: ".o_charge_root",
            run: () => checkNoHorizontalScroll(".o_charge_root"),
        },
        {
            content: "Pay",
            trigger: "button[name='o_payment_submit_button']:enabled",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Back on the charge's page, it is paid",
            trigger:
                '.o_charge_state_paid:contains("Este cobro está pagado. Gracias.")',
            timeout: 30000,
            run: () => checkNoHorizontalScroll(".o_charge_root"),
        },
    ],
});

tours.add("payment_charge_request_demo_transfer_tour", {
    steps: () => [
        {
            content: "Choose wire transfer",
            trigger:
                "input[name='o_payment_radio'][data-payment-method-code='wire_transfer']",
            run: "click",
        },
        {
            content: "Pay",
            trigger: "button[name='o_payment_submit_button']:enabled",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Back on the charge's page: the payment is being confirmed",
            trigger:
                '.o_charge_state_in_progress:contains("Recibimos su pago y se está confirmando. No hace falta pagar de nuevo.")',
            timeout: 30000,
        },
        {
            content: "Community's payment status page shows the transfer instructions",
            trigger: ".o_charge_root",
            async run() {
                const response = await fetch("/payment/status", {
                    credentials: "same-origin",
                });
                const html = await response.text();
                if (!html.includes(TRANSFER_TEXT)) {
                    throw new Error("The transfer instructions are not shown");
                }
            },
        },
        {
            content: "Reload",
            trigger: ".o_charge_root",
            run() {
                window.location.reload();
            },
            expectUnloadPage: true,
        },
        {
            content: "After reloading, still being confirmed, and no payment form",
            trigger:
                '.o_charge_state_in_progress:contains("Recibimos su pago y se está confirmando."):not(:has(#o_payment_form))',
        },
        {
            content: "No payment form",
            trigger: "body:not(:has(#o_payment_form))",
        },
    ],
});
