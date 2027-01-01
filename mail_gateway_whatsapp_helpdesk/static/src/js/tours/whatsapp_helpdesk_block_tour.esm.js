/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
/* Spec specs/mail_gateway_whatsapp_helpdesk.md, section 6 and acceptance test
 * 37 (R56): an agent blocks the number of a ticket from its action menu; a
 * helpdesk manager unblocks it from the consent form. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("whatsapp_helpdesk_block", {
    steps: () => [
        {
            content: "Open the action menu of the ticket",
            trigger: ".o_form_view .o_cp_action_menus button",
            run: "click",
        },
        {
            content: "Block the number",
            trigger: ".o-dropdown--menu .o-dropdown-item:contains('Bloquear número')",
            run: "click",
        },
        {
            content: "Give the reason",
            trigger: ".modal div[name='reason'] textarea",
            run: "edit Mensajes ofensivos",
        },
        {
            content: "Confirm",
            trigger: ".modal button[name='action_block']",
            run: "click",
        },
        {
            content: "The dialog is closed",
            trigger: "body:not(:has(.modal))",
        },
    ],
});

registry.category("web_tour.tours").add("whatsapp_helpdesk_unblock", {
    steps: () => [
        {
            content: "The consent says the number is blocked, and why",
            trigger:
                ".o_form_view div[name='support_block_reason']:contains('Mensajes ofensivos')",
        },
        {
            content: "Unblock the number",
            trigger: ".o_form_view button[name='action_whatsapp_support_unblock']",
            run: "click",
        },
        {
            content: "Confirm",
            trigger: ".modal .modal-footer .btn-primary",
            run: "click",
        },
        {
            content: "The number is no longer blocked",
            trigger:
                ".o_form_view:not(:has(button[name='action_whatsapp_support_unblock']))",
        },
    ],
});
