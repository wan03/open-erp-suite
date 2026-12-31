/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Issue #260, point 4: a rental of three items, two delivered and one of them
 * back. The list and the form show the quantities over every transfer of the
 * rental, not the state of one move. The Python side (tests/test_tours.py)
 * creates the rental, on a desktop and on a phone-sized screen.
 */
import {registry} from "@web/core/registry";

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
