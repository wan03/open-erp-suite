/* Spec specs/mail_gateway_whatsapp_document.md, acceptance test 38 (R10, R12,
 * R52, R60): an agent sends the lead template from the lead form and sees it in
 * the chatter with its WhatsApp status. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("mail_gateway_whatsapp_crm_send_from_lead", {
    steps: () => [
        {
            content: "Open the WhatsApp composer from the lead",
            trigger:
                ".o_form_view .o_form_statusbar button[name='action_whatsapp_open_composer']",
            run: "click",
        },
        {
            content: "The number of the contact is proposed",
            trigger: ".modal div[name='phone'] input:value(+18095550101)",
        },
        {
            content: "The contact has opted in",
            trigger: ".modal .o_whatsapp_consent_summary:contains('Opted in')",
        },
        {
            content: "Choose the lead template",
            trigger: ".modal div[name='template_id'] input",
            run: "edit Seguimiento",
        },
        {
            content: "Pick it",
            trigger: ".o-autocomplete--dropdown-item a:contains('Seguimiento')",
            run: "click",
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
            content: "Open the WhatsApp status of the message",
            trigger:
                ".o-mail-Message:contains('gracias por su interés') .o-mail-Message-notification",
            run: "click",
        },
        {
            content: "The message is sent",
            trigger: ".o-mail-MessageNotificationPopover i.fa-whatsapp[title='Sent']",
        },
    ],
});
