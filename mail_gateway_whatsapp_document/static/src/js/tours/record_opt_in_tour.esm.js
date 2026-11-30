/* Spec specs/mail_gateway_whatsapp_document.md, acceptance test 39 (R33, R35):
 * an agent opens a contact without consent, picks a template, sees why it
 * cannot be sent, records an opt-in and can then send. */
import {registry} from "@web/core/registry";

registry
    .category("web_tour.tours")
    .add("mail_gateway_whatsapp_document_record_opt_in", {
        steps: () => [
            {
                content: "Open the WhatsApp composer from the contact",
                trigger:
                    ".o_form_view .o_form_statusbar button[name='action_whatsapp_open_composer']",
                run: "click",
            },
            {
                content: "No consent is shown",
                trigger:
                    ".modal .o_whatsapp_consent_summary:contains('No consent recorded')",
            },
            {
                content: "Choose the template",
                trigger: ".modal div[name='template_id'] input",
                run: "edit Pedido",
            },
            {
                content: "Pick T1",
                trigger: ".o-autocomplete--dropdown-item a:contains('Pedido listo')",
                run: "click",
            },
            {
                content: "Send is disabled and the reason is shown",
                trigger: ".modal .o_whatsapp_block_reason:contains('has not opted in')",
            },
            {
                trigger: ".modal footer button.o_whatsapp_send_disabled:disabled",
            },
            {
                content: "Record the opt-in",
                trigger: ".modal footer button[name='action_record_opt_in']",
                run: "click",
            },
            {
                content: "Choose the source",
                trigger: ".modal div[name='source'] input[data-value='in_person']",
                run: "click",
            },
            {
                content: "Save the consent",
                trigger: ".modal footer button[name='action_confirm']",
                run: "click",
            },
            {
                content: "The composer shows the opt-in",
                trigger: ".modal .o_whatsapp_consent_summary:contains('Opted in')",
            },
            {
                content: "Send is enabled",
                trigger: ".modal footer button[name='action_send_whatsapp']:enabled",
            },
        ],
    });
