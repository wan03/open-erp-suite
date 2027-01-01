// Copyright 2026 open-erp-suite contributors
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import {registry} from "@web/core/registry";

// A helpdesk manager chooses how the team assigns new tickets.
registry.category("web_tour.tours").add("helpdesk_mgmt_assign_method_team", {
    steps: () => [
        {
            content: "Open the method choice",
            trigger: ".o_field_widget[name='assign_method'] input",
            run: "click",
        },
        {
            content: "Choose the balanced method",
            trigger: ".o_select_menu_menu .o_select_menu_item:contains(Balanced)",
            run: "click",
        },
        {
            content: "Save the team",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "The team is saved",
            trigger: ".o_form_saved",
        },
    ],
});

// A new ticket of the team gets the least loaded member as soon as the team
// is chosen.
registry.category("web_tour.tours").add("helpdesk_mgmt_assign_method_ticket", {
    steps: () => [
        {
            content: "Title",
            trigger: ".o_field_widget[name='name'] input",
            run: "edit Ticket del recorrido",
        },
        {
            content: "Search the team",
            trigger: ".o_field_widget[name='team_id'] input",
            run: "edit Equipo Recorrido",
        },
        {
            content: "Pick the team",
            trigger:
                ".o_field_widget[name='team_id'] .o-autocomplete--dropdown-menu li:contains(Equipo Recorrido)",
            run: "click",
        },
        {
            content: "The least loaded member is assigned",
            trigger: ".o_field_widget[name='user_id'] input:value(Ana Ficticia)",
        },
        {
            content: "Description",
            trigger: ".o_field_widget[name='description'] .odoo-editor-editable",
            run: "editor La impresora no imprime.",
        },
        {
            content: "Save the ticket",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "The ticket is saved",
            trigger: ".o_form_saved",
        },
    ],
});
