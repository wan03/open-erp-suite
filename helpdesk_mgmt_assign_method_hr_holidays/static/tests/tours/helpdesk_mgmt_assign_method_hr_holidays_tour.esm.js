// Copyright 2026 open-erp-suite contributors
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import {registry} from "@web/core/registry";

// The leave option shows only for a team that assigns automatically.
registry.category("web_tour.tours").add("helpdesk_mgmt_assign_method_hr_holidays", {
    steps: () => [
        {
            content: "No leave option while the team assigns by hand",
            trigger:
                ".o_form_view:has(.o_field_widget[name='assign_method']):not(:has(.o_field_widget[name='assign_tickets_to_users_on_leave']))",
        },
        {
            content: "Open the method choice",
            trigger: ".o_field_widget[name='assign_method'] input",
            run: "click",
        },
        {
            content: "Choose the sequential method",
            trigger: ".o_select_menu_menu .o_select_menu_item:contains(Sequential)",
            run: "click",
        },
        {
            content: "Allow people on leave",
            trigger: ".o_field_widget[name='assign_tickets_to_users_on_leave'] input",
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
