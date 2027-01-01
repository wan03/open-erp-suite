/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * Browser journeys of specs/payment_charge_request.md, step 2: the charge
 * wizard from a quotation (R1.3, R3, R5.2, R8, R9, R10; Screens), on a desktop
 * and a phone, and "Asignar a un pedido" on a charge without order (R64).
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

/* On a phone the form's header buttons are folded into a menu. */
function openHeaderButton(name) {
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

tours.add("payment_charge_request_sale_wizard_tour", {
    steps: () => [
        openHeaderButton("action_open_charge_wizard"),
        {
            content: "Charge from the quotation",
            trigger: 'button[name="action_open_charge_wizard"]:visible',
            run: "click",
        },
        {
            content: "The customer is the invoice address, read-only",
            trigger:
                '.modal .o_field_widget[name="partner_id"].o_readonly_modifier:contains("Hotel Brisa SRL")',
        },
        {
            content: "The amount is the prepayment",
            trigger: '.modal .o_field_widget[name="amount"] input:value("11,800.00")',
        },
        {
            content: "The concept names the quotation",
            trigger:
                '.modal .o_field_widget[name="description"] input:value("Cotización S")',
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
            content: "The quotation will be confirmed",
            trigger:
                '.modal .o_charge_wizard_preview:contains("Este pago confirmará la cotización.")',
        },
        {
            content: "The preview names the quotation and the amount",
            trigger:
                '.modal .o_charge_summary:contains("Cotización S"):contains("11,800.00")',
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
            run: () => checkNoHorizontalScroll(".modal .modal-content"),
        },
        {
            content: "Done",
            trigger: '.modal button[name="action_done"]',
            run: "click",
        },
        {
            content: "The charge names its order",
            trigger: '.o_form_view .o_field_widget[name="sale_order_id"]:contains("S")',
        },
    ],
});

tours.add("payment_charge_request_sale_assign_tour", {
    steps: () => [
        openHeaderButton("action_open_assign_order"),
        {
            content: "Assign to an order",
            trigger: 'button[name="action_open_assign_order"]:visible',
            run: "click",
        },
        {
            content: "Choose the quotation",
            trigger: '.modal .o_field_widget[name="sale_order_id"] input',
            run: "edit S",
        },
        {
            content: "Hotel Brisa's quotation is offered",
            trigger: ".modal .o-autocomplete--dropdown-item a:contains('S')",
            run: "click",
        },
        {
            content: "Assign",
            trigger: '.modal button[name="action_assign"]',
            run: "click",
        },
        {
            content: "The charge names its order",
            trigger:
                '.o_form_view:not(:has(.modal)) .o_field_widget[name="sale_order_id"]:contains("S")',
        },
    ],
});
