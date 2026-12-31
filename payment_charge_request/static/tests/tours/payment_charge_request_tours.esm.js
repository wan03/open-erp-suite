/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * Browser journeys of specs/payment_charge_request.md, step 1: the wizard
 * from a contact (R1, R2, R9, R10, R20; Screens), on a desktop and a phone, and
 * the public page (R42, R43, R47) on a phone. Paying in the browser needs a
 * provider with a browser form, so it is left to step 5 (section 0.5).
 */
import {registry} from "@web/core/registry";

const tours = registry.category("web_tour.tours");

function checkNoHorizontalScroll(selector) {
    const el = document.querySelector(selector) || document.body;
    const width = document.documentElement.clientWidth;
    if (el.scrollWidth > width + 1 || document.body.scrollWidth > width + 1) {
        throw new Error(
            `Horizontal scrolling: ${el.scrollWidth}px or ${document.body.scrollWidth}px for ${width}px`
        );
    }
}

tours.add("payment_charge_request_wizard_tour", {
    steps: () => [
        {
            content: "Charge from the contact",
            trigger: 'button[name="action_open_charge_wizard"]',
            run: "click",
        },
        {
            content: "The customer is the contact",
            trigger:
                '.modal .o_field_widget[name="partner_id"] input:value("Juan Pérez")',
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
            content: "Every field fits the screen",
            trigger: ".modal .o_charge_wizard_form",
            run: () => checkNoHorizontalScroll(".modal .modal-content"),
        },
        {
            content: "Preview",
            trigger: '.modal button[name="action_preview"]',
            run: "click",
        },
        {
            content: "The preview shows the amount and the methods",
            trigger: '.modal .o_charge_summary .o_charge_amount:contains("5,900.00")',
        },
        {
            content: "The methods offered are listed",
            trigger: '.modal .o_charge_methods:contains("P-Tarjeta")',
            run: () => checkNoHorizontalScroll(".modal .modal-content"),
        },
        {
            content: "Create the link",
            trigger: '.modal button[name="action_create_link"]',
            run: "click",
        },
        {
            content: "The link is shown",
            trigger: '.modal .o_charge_link_field:contains("/cobro/")',
        },
        {
            content: "The QR code is shown",
            trigger: ".modal .o_charge_qr img",
            run: () => checkNoHorizontalScroll(".modal .modal-content"),
        },
        {
            content: "Copy the link",
            trigger: ".modal .o_charge_link_field button",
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
            content: "Done",
            trigger: '.modal button[name="action_done"]',
            run: "click",
        },
        {
            content: "The charge is open, and sent",
            trigger: '.o_form_view .o_field_widget[name="name"]:contains("COB/")',
        },
        {
            content: "Shared by link",
            // On a phone the status bar shows the current state in its menu button.
            trigger:
                '.o_field_widget[name="state"] [aria-checked="true"]:contains("Enviado"), .o_field_widget[name="state"] .dropdown-toggle:contains("Enviado")',
        },
    ],
});

tours.add("payment_charge_request_page_tour", {
    steps: () => [
        {
            content: "Who charges",
            trigger: '.o_charge_company_name:contains("Muebles Coral SRL")',
        },
        {
            content: "For what and how much",
            trigger: '.o_charge_amount:contains("3,000.00")',
        },
        {
            content: "The expiry",
            trigger: '.o_charge_expiry:contains("America/Santo_Domingo")',
        },
        {
            content: "The amount to pay can be changed",
            trigger: "#o_charge_amount",
            run: "edit 1500",
        },
        {
            content: "The payment methods are offered",
            trigger: '#o_payment_form input[name="o_payment_radio"]',
        },
        {
            content: "The page fits the phone's width",
            trigger: ".o_charge_root",
            run: () => checkNoHorizontalScroll(".o_charge_root"),
        },
    ],
});
