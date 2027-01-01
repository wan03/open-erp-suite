/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
/* Spec specs/mail_gateway_whatsapp_helpdesk.md, acceptance test 41 (R10, R12,
 * R14): an agent answers the customer from the ticket. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("whatsapp_helpdesk_reply", {
    steps: () => [
        {
            content: "The ticket shows until when free messages may be sent",
            trigger:
                ".o_form_view div[name='whatsapp_window']:contains('Mensajes libres hasta 05/01/2027 09:55')",
        },
        {
            content: "The ticket has its conversation",
            trigger: ".o_form_view button[name='action_whatsapp_open_conversation']",
        },
        {
            content: "Open the WhatsApp composer from the ticket",
            trigger:
                ".o_form_view .o_form_statusbar button[name='action_whatsapp_open_composer']",
            run: "click",
        },
        {
            content: "The customer's number is proposed",
            trigger: ".modal div[name='phone']:contains('+18095550101')",
        },
        {
            content: "Write the answer",
            trigger: ".modal div[name='body'] textarea",
            run: "edit Ya lo revisamos",
        },
        {
            content: "Send",
            trigger: ".modal footer button[name='action_send_whatsapp']:enabled",
            run: "click",
        },
        {
            content: "The dialog is closed",
            trigger: "body:not(:has(.modal))",
        },
        {
            content: "The chatter shows the answer, marked as WhatsApp",
            trigger:
                ".o-mail-Message:contains('Ya lo revisamos') .o-mail-Message-notification i.fa-whatsapp",
        },
    ],
});
