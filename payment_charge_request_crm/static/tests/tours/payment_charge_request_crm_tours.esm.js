/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * Browser journey of specs/payment_charge_request.md, step 3: the charge
 * wizard from an opportunity without customer (R1.4, R3, R6, R9, R10; Screens),
 * on a desktop and a phone, then the opportunity's "Cobros" smart button (R90).
 */
import {registry} from "@web/core/registry";

function checkNoHorizontalScroll(selector) {
    const el = document.querySelector(selector) || document.body;
    const width = document.documentElement.clientWidth;
    if (el.scrollWidth > width + 1 || document.body.scrollWidth > width + 1) {
        throw new Error(
            `Horizontal scrolling: ${el.scrollWidth}px or ${document.body.scrollWidth}px for ${width}px`
        );
    }
}

registry.category("web_tour.tours").add("payment_charge_request_crm_wizard_tour", {
    steps: () => [
        {
            content: "Reach the charge button",
            trigger: ".o_form_view .o_form_statusbar",
            async run() {
                const button = document.querySelector(
                    '.o_form_statusbar button[name="action_open_charge_wizard"]'
                );
                if (button && button.offsetParent) {
                    return;
                }
                const toggle = document.querySelector(
                    ".o_form_statusbar .o_statusbar_buttons .dropdown-toggle"
                );
                if (!toggle) {
                    throw new Error("No charge button and no menu");
                }
                toggle.click();
            },
        },
        {
            content: "Charge from the opportunity",
            trigger: 'button[name="action_open_charge_wizard"]:visible',
            run: "click",
        },
        {
            content: "A contact will be made from the opportunity",
            trigger:
                '.modal .o_charge_wizard_form:contains("Se creará un contacto a partir de esta oportunidad.")',
        },
        {
            content: "The concept is the opportunity's name",
            trigger:
                '.modal .o_field_widget[name="description"] input:value("Muebles para lobby")',
        },
        {
            content: "Amount",
            trigger: '.modal .o_field_widget[name="amount"] input',
            run: "edit 5900",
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
            content: "The preview shows the amount",
            trigger: '.modal .o_charge_summary .o_charge_amount:contains("5,900.00")',
        },
        {
            content: "Create the link",
            trigger: '.modal button[name="action_create_link"]',
            run: "click",
        },
        {
            content: "The link is shown",
            trigger: '.modal .o_charge_link_field:contains("/cobro/")',
            run: () => checkNoHorizontalScroll(".modal .modal-content"),
        },
        {
            content: "Done",
            trigger: '.modal button[name="action_done"]',
            run: "click",
        },
        {
            content: "The charge names its opportunity and its new customer",
            trigger:
                '.o_form_view .o_field_widget[name="lead_id"]:contains("Muebles para lobby")',
        },
        {
            content: "The customer is the new contact",
            trigger:
                '.o_form_view .o_field_widget[name="partner_id"]:contains("Pedro Ruiz")',
        },
    ],
});
