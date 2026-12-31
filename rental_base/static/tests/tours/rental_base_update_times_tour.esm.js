/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Issue #279, point 3: "Update Times" on a rental of three items, two of them
 * delivered and one of those back. The new end date is accepted. The Python
 * side (tests/test_tours.py) creates the rental and checks its moves.
 */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("rental_base_update_times_split_tour", {
    steps: () => [
        {
            content: "Open Update Times",
            trigger:
                ".o_form_view .o_statusbar_buttons button:contains('Update Times')",
            run: "click",
        },
        {
            // The order is not of the rental type: its default dates are empty.
            content: "Same start date",
            trigger: ".modal .o_field_widget[name=date_start] input",
            run: "edit 04/06/2026",
        },
        {
            content: "New end date",
            trigger: ".modal .o_field_widget[name=date_end] input",
            run: "edit 04/12/2026",
        },
        {
            content: "Update",
            trigger: ".modal .modal-footer button[name=action_confirm]",
            run: "click",
        },
        {
            content: "The wizard is closed without an error",
            trigger: "body:not(:has(.modal))",
        },
        {
            content: "The change is in the chatter",
            trigger: ".o-mail-Message:contains('2026-04-12')",
        },
    ],
});
