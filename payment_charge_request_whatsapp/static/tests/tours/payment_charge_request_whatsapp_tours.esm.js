/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Browser journeys of specs/payment_charge_request.md, section K (step 4):
 * "Enviar por WhatsApp" on the charge form (R97-R99), the same from the
 * wizard's "Compartir" step on a phone (Screens), and the reminder settings
 * (R99a, R100).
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

function composerSteps() {
    return [
        {
            content: "The composer writes to the customer",
            trigger:
                '.modal .o_field_widget[name="partner_id"] input:value("Juan Pérez")',
        },
        {
            content: "The text is prefilled with the link",
            trigger:
                '.modal .o_field_widget[name="body"] textarea:value("le enviamos el enlace para pagar")',
            run(helpers) {
                const value = helpers.anchor.value;
                if (!value.includes("/cobro/") || !value.includes("5,900.00")) {
                    throw new Error(`Unexpected text: ${value}`);
                }
            },
        },
        {
            content: "Send",
            trigger: '.modal button[name="action_send_whatsapp"]',
            run: "click",
        },
        {
            content: "The composer is closed",
            trigger: "body:not(:has(.modal .o_field_widget[name='body']))",
        },
    ];
}

tours.add("payment_charge_request_whatsapp_form_tour", {
    steps: () => [
        {
            content: "The charge is open",
            trigger: '.o_form_view .o_field_widget[name="name"]:contains("COB/")',
        },
        {
            content: "Send by WhatsApp",
            trigger: '.o_form_view button[name="action_send_whatsapp"]',
            run: "click",
        },
        ...composerSteps(),
        {
            content: "The charge is sent",
            trigger:
                '.o_field_widget[name="state"] [aria-checked="true"]:contains("Enviado")',
        },
    ],
});

tours.add("payment_charge_request_whatsapp_share_tour", {
    steps: () => [
        {
            content: "Charge from the contact",
            trigger: 'button[name="action_open_charge_wizard"]',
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
            content: "Preview",
            trigger: '.modal button[name="action_preview"]',
            run: "click",
        },
        {
            content: "Create the link",
            trigger: '.modal button[name="action_create_link"]',
            run: "click",
        },
        {
            content: "The share step offers WhatsApp, within the screen's width",
            trigger:
                '.modal .o_charge_share_buttons button[name="action_send_whatsapp"]',
            run: () => checkNoHorizontalScroll(".modal .modal-content"),
        },
        {
            content: "Send by WhatsApp",
            trigger: '.modal button[name="action_send_whatsapp"]',
            run: "click",
        },
        {
            content: "The composer fits the screen",
            trigger: '.modal .o_field_widget[name="body"] textarea',
            run: () => checkNoHorizontalScroll(".modal .modal-content"),
        },
        ...composerSteps(),
    ],
});

tours.add("payment_charge_request_whatsapp_settings_tour", {
    steps: () => [
        {
            content: "The reminder channel",
            trigger:
                '#charge_reminder_channel_setting .o_field_widget[name="charge_reminder_channel"] input[data-value="whatsapp"]',
            run: "click",
        },
        {
            content: "The template",
            trigger:
                '#charge_reminder_channel_setting .o_field_widget[name="charge_reminder_whatsapp_template_id"] input',
            run: "edit Recordatorio",
        },
        {
            content: "Pick the reminder template",
            trigger: '.o-autocomplete--dropdown-item:contains("Recordatorio de cobro")',
            run: "click",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Saved",
            trigger: ".o_form_view:not(:has(.o_dirty_warning))",
        },
    ],
});
