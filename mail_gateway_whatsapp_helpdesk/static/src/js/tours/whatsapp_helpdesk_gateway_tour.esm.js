/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */
/* Spec specs/mail_gateway_whatsapp_helpdesk.md, section 6 (gateway form; R2,
 * R23, S1-R5): an administrator gives a number to a support team. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("whatsapp_helpdesk_gateway", {
    steps: () => [
        {
            content: "Open the WhatsApp page of the gateway",
            trigger: ".o_form_view .nav-link[name='whatsapp_document']",
            run: "click",
        },
        {
            content: "The route is shown",
            trigger:
                ".o_form_view div[name='whatsapp_route'] input:value(Solo en la conversación)",
        },
        {
            content: "The support group is not",
            trigger: ".o_form_view:not(:has(div[name='whatsapp_ticket_team_id']))",
        },
        {
            content: "Open the routes",
            trigger: ".o_form_view div[name='whatsapp_route'] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Choose tickets",
            trigger: ".o_select_menu_item:contains('Crear o continuar un ticket')",
            run: "click",
        },
        {
            content: "The support group appears, with its reopen settings",
            trigger:
                ".o_form_view .o_inner_group:contains('Soporte') div[name='whatsapp_reopen_days']",
        },
        {
            content: "Name the support team",
            trigger: ".o_form_view div[name='whatsapp_ticket_team_id'] input",
            run: "edit Soporte t",
        },
        {
            content: "Pick it",
            trigger: ".o-autocomplete--dropdown-item a:contains('Soporte técnico')",
            run: "click",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save:enabled",
            run: "click",
        },
        {
            content: "Saved",
            trigger: "body .o_form_saved",
        },
    ],
});

/* Section 6 (ticket list and kanban; R13, R15). */
registry.category("web_tour.tours").add("whatsapp_helpdesk_ticket_views", {
    steps: () => [
        {
            content: "The list has the last WhatsApp column",
            trigger:
                ".o_list_view th[data-name='whatsapp_last_message_date']:contains('Último WhatsApp')",
        },
        {
            content: "Both tickets are listed",
            trigger:
                ".o_list_view:has(.o_data_row:contains('Impresora rota')) .o_data_row:contains('Ana Pérez: Hola')",
        },
        {
            content: "Open the filters",
            trigger: ".o_searchview_dropdown_toggler",
            run: "click",
        },
        {
            content: "Keep the WhatsApp tickets",
            trigger: ".o_filter_menu .o-dropdown-item:contains('Por WhatsApp')",
            run: "click",
        },
        {
            content: "Only the WhatsApp ticket is left",
            trigger:
                ".o_list_view:not(:has(.o_data_row:contains('Impresora rota'))) .o_data_row:contains('Ana Pérez: Hola')",
        },
        {
            content: "Switch to the kanban view",
            trigger: ".o_switch_view.o_kanban",
            run: "click",
        },
        {
            content: "The WhatsApp ticket has the WhatsApp icon",
            trigger: ".o_kanban_record:contains('Ana Pérez: Hola') i.fa-whatsapp",
        },
    ],
});
