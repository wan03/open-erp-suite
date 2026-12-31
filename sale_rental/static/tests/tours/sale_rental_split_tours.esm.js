/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Issue #260, point 4: a rental of three items, two delivered and one of them
 * back. The list and the form show the quantities over every transfer of the
 * rental, not the state of one move. The Python side (tests/test_tours.py)
 * creates the rental, on a desktop and on a phone-sized screen.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const ROW =
    ".o_data_row:has(td[name=partner_id]:contains('Eventos Ficticios de Tour'))";

registry.category("web_tour.tours").add("sale_rental_split_form_tour", {
    steps: () => [
        {
            content: "The list shows how many items the customer still has",
            trigger: `${ROW} td[name=qty_with_customer]:contains('1.00')`,
        },
        {
            content: "The list no longer shows the state of one return move",
            trigger: ".o_list_view thead:not(:has(th[data-name=in_state]))",
        },
        {
            content: "Open the rental",
            trigger: `${ROW} td[name=partner_id]`,
            run: "click",
        },
        {
            content: "Two items delivered",
            trigger:
                ".o_form_view .o_field_widget[name=qty_delivered]:contains('2.00')",
        },
        {
            content: "One item still to deliver",
            trigger: ".o_field_widget[name=qty_to_deliver]:contains('1.00')",
        },
        {
            content: "One item back",
            trigger: ".o_field_widget[name=qty_returned]:contains('1.00')",
        },
        {
            content: "One item with the customer",
            trigger: ".o_field_widget[name=qty_with_customer]:contains('1.00')",
        },
        {
            content: "Both delivery orders are shown",
            trigger: ".o_field_widget[name=out_picking_ids] .o_tag + .o_tag",
        },
        {
            content: "Both returns are shown",
            trigger: ".o_field_widget[name=in_picking_ids] .o_tag + .o_tag",
        },
        {
            content: "No single move state is shown",
            trigger:
                ".o_form_view:not(:has(.o_field_widget[name=in_state])):not(:has(.o_field_widget[name=out_state]))",
        },
    ],
});

/* Issue #279, point 1: the same rental, with one item back and one still to
 * deliver. On a quotation of the rented product, choosing the rental to sell
 * proposes the two items left of it. On a desktop the line is edited in the
 * list (the column is optional); on a phone, in the line form, where the
 * rental is chosen in a search dialog.
 */
const LINES = ".o_field_widget[name=order_line]";
const RENTAL_CHOICE = "ul.ui-autocomplete a:contains('Eventos Ficticios de Tour')";

registry.category("web_tour.tours").add("sale_rental_sell_rest_tour", {
    steps: () => [
        {
            content: "Show the column of the rental to sell",
            trigger: `${LINES} .o_optional_columns_dropdown_toggle`,
            run: "click",
            isActive: ["desktop"],
        },
        {
            content: "Tick the column",
            trigger: ".o-dropdown-item input[name=sell_rental_id]",
            run: "click",
            isActive: ["desktop"],
        },
        {
            content: "Edit the line",
            trigger: `${LINES} .o_data_row td[name=sell_rental_id]`,
            run: "click",
            isActive: ["desktop"],
        },
        {
            content: "Open the rentals that can be sold",
            trigger:
                `${LINES} .o_selected_row .o_field_widget[name=sell_rental_id] input`,
            run: "click",
            isActive: ["desktop"],
        },
        {
            content: "Choose the rental",
            trigger: RENTAL_CHOICE,
            run: "click",
            isActive: ["desktop"],
        },
        {
            content: "The two items left are proposed",
            trigger:
                `${LINES} .o_selected_row .o_field_widget[name=product_uom_qty] input:value(2.00)`,
            isActive: ["desktop"],
        },
        {
            content: "Open the line",
            trigger: `${LINES} .o_kanban_record:contains('Tarima de tour')`,
            run: "click",
            isActive: ["mobile"],
        },
        {
            content: "Open the rentals that can be sold",
            trigger: ".modal .o_field_widget[name=sell_rental_id] input",
            run: "click",
            isActive: ["mobile"],
        },
        {
            // On a phone, the choices open in a search dialog: the one rental
            // that can be sold is listed.
            content: "Choose the rental",
            trigger: ".modal .o_kanban_view .o_kanban_record:not(.o_kanban_ghost)",
            run: "click",
            isActive: ["mobile"],
        },
        {
            content: "The two items left are proposed",
            trigger: ".modal .o_field_widget[name=product_uom_qty] input:value(2.00)",
            isActive: ["mobile"],
        },
        {
            content: "Keep the line",
            trigger: ".modal .o_form_button_save",
            run: "click",
            isActive: ["mobile"],
        },
        {
            content: "The line form is closed",
            trigger: "body:not(:has(.modal))",
            isActive: ["mobile"],
        },
        ...stepUtils.saveForm(),
    ],
});
