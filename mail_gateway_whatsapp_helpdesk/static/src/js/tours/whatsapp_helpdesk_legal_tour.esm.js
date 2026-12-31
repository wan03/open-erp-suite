/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
/* Spec specs/mail_gateway_whatsapp_helpdesk.md, section 6 and acceptance test
 * 26 (R40, R70-R73, R71): an administrator chooses a customer notice and a
 * legal choice, sees who made the choice and when, and opens its history.
 * Section 6 and R50-R52: the opening hours and their out-of-hours reply. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("whatsapp_helpdesk_legal", {
    steps: () => [
        {
            content: "Open the WhatsApp page of the gateway",
            trigger: ".o_form_view .nav-link[name='whatsapp_document']",
            run: "click",
        },
        {
            content: "The customer notices are shown",
            trigger:
                ".o_form_view .o_inner_group:contains('Avisos al cliente') div[name='whatsapp_ack_text']",
        },
        {
            content: "No out-of-hours reply without opening hours",
            trigger:
                ".o_form_view .o_inner_group:contains('Horario'):not(:has(div[name='whatsapp_closed_hours_text']:visible))",
        },
        {
            content: "Choose the opening hours",
            trigger: ".o_form_view div[name='whatsapp_support_calendar_id'] input",
            run: "edit Horario de sop",
        },
        {
            content: "Pick the support calendar",
            trigger: ".o-autocomplete--dropdown-item a:contains('Horario de soporte')",
            run: "click",
        },
        {
            content: "The out-of-hours reply appears, in Spanish",
            trigger:
                ".o_form_view div[name='whatsapp_closed_hours_text'] textarea:value(/Estamos fuera de horario/)",
        },
        {
            content: "Choose the assignment notice",
            trigger:
                ".o_form_view div[name='whatsapp_update_assigned_template_id'] input",
            run: "edit Ticket asig",
        },
        {
            content: "Only ticket templates of this number are offered",
            trigger: ".o-autocomplete--dropdown-item a:contains('Ticket asignado')",
            run: "click",
        },
        {
            content: "The legal choices are shown, with the source of each option",
            trigger:
                ".o_form_view .o_inner_group:contains('Decisiones legales') div[name='whatsapp_privacy_notice_mode_sources']:contains('Ley 172-13, art. 5, numeral 3.')",
        },
        {
            content: "No warning: the three choices are made",
            trigger:
                ".o_form_view:not(:has(div[name='whatsapp_legal_missing']:visible))",
        },
        {
            content: "Each choice says who made it",
            trigger:
                ".o_form_view div[name='whatsapp_privacy_notice_mode_chosen']:contains('Elegido por')",
        },
        {
            content: "Choose to send the privacy notice",
            trigger:
                ".o_form_view div[name='whatsapp_privacy_notice_mode'] label:contains('Enviar aviso al primer mensaje')",
            run: "click",
        },
        {
            content: "Its text appears, ready to edit",
            trigger: ".o_form_view div[name='whatsapp_privacy_notice_text'] textarea",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save:enabled",
            run: "click",
        },
        {
            content: "Saved, with the administrator's name and the time",
            trigger:
                ".o_form_view div[name='whatsapp_privacy_notice_mode_chosen']:contains('Elegido por Admin Dos el 04/01/2027 10:')",
        },
        {
            content: "Open the history",
            trigger: ".o_form_view button[name='action_whatsapp_legal_history']",
            run: "click",
        },
        {
            content: "The new choice is in the history, with its source",
            trigger:
                ".o_list_view .o_data_row:contains('Enviar aviso al primer mensaje'):contains('Ley 172-13, art. 5, numeral 3.')",
        },
    ],
});
