/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
/* Spec specs/mail_gateway_whatsapp_helpdesk.md, acceptance test 42 (R26): an
 * agent links a WhatsApp conversation to a ticket with /soporte. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("whatsapp_helpdesk_command", {
    steps: () => [
        {
            content: "The conversation is open",
            trigger: ".o-mail-Thread .o-mail-Message:contains('Mi pedido no llegó')",
        },
        {
            content: "Type the command",
            trigger: ".o-mail-Composer-input",
            run: "edit /soporte",
        },
        {
            content: "The command is offered, with its help",
            trigger:
                ".o-mail-NavigableList-active:contains('soporte'):contains('Enlazar esta conversación a un ticket')",
        },
        {
            content: "Pick it",
            trigger: ".o-mail-Composer-input",
            run: "press Enter",
        },
        {
            content: "Send it",
            trigger: ".o-mail-Composer-input:value(/soporte )",
            run: "press Enter",
        },
        {
            content: "The note says which ticket the conversation is linked to",
            trigger:
                ".o-mail-NotificationMessage:contains('Conversación enlazada al ticket') a[data-oe-model='helpdesk.ticket']",
            run: "click",
        },
        {
            content: "The ticket opens",
            trigger:
                ".o_last_breadcrumb_item:contains('Luis Gómez: Mi pedido no llegó')",
        },
    ],
});
