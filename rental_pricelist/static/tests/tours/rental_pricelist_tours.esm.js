/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Maintainer review of issue #87, round 2, point 3: with sale_rental,
 * rental_base and rental_pricelist installed,
 * - an ordinary order whose product, which has two variants, is chosen in the
 *   order-line list through the product configurator;
 * - a rental order entered through the interface, up to its confirmation.
 * The Python side (tests/test_tours.py) creates the data and checks the
 * orders.
 */
import configuratorTourUtils from "@sale/js/tours/product_configurator_tour_utils";
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";
import tourUtils from "@sale/js/tours/tour_utils";

const SELECTED_ROW = ".o_field_widget[name=order_line] .o_data_row.o_selected_row";

registry.category("web_tour.tours").add("rental_pricelist_ordinary_order_tour", {
    steps: () => [
        ...stepUtils.goToAppSteps("sale.sale_menu_root", "Open Sales"),
        ...tourUtils.createNewSalesOrder(),
        ...tourUtils.selectCustomer("Comprador Ficticio de Tour"),
        {
            content: "Ordinary orders have no rental product column",
            trigger:
                ".o_field_widget[name=order_line] thead:not(:has(th[data-name=display_product_id]))",
        },
        ...tourUtils.addProduct("Sudadera de prueba"),
        configuratorTourUtils.selectAttribute(
            "Sudadera de prueba",
            "Color de prueba",
            "Azul de prueba"
        ),
        {
            content: "The second variant is chosen",
            trigger:
                ".o_sale_product_configurator_dialog div[name=ptal] li:has(span:contains('Azul de prueba')) input:checked",
        },
        {
            // The dialog asks the server for the variant: confirming before the
            // answer adds the first variant.
            content: "The second variant is loaded",
            trigger:
                ".o_sale_product_configurator_dialog [name=sale_product_configurator_formatted_price]:contains('35.00')",
        },
        ...configuratorTourUtils.saveConfigurator(),
        {
            content: "The chosen variant is on the line",
            trigger:
                ".o_field_widget[name=order_line] td.o_data_cell:contains('Sudadera de prueba (Azul de prueba)')",
        },
        ...stepUtils.saveForm(),
    ],
});

registry.category("web_tour.tours").add("rental_pricelist_rental_order_tour", {
    steps: () => [
        {
            content: "Create a rental quotation",
            trigger: ".o_list_view .o_list_button_add",
            run: "click",
        },
        ...tourUtils.selectCustomer("Constructora Ficticia de Tour"),
        {
            content: "Add a line",
            trigger: ".o_field_widget[name=order_line] a:contains('Add a product')",
            run: "click",
        },
        {
            content: "Type the rented product",
            trigger: `${SELECTED_ROW} .o_field_widget[name=display_product_id] input`,
            run: "edit TOUR-AND",
        },
        {
            content: "Choose the rented product, not its rental service",
            trigger:
                "ul.ui-autocomplete a:contains('Andamio de tour'):not(:contains('Rental of'))",
            run: "click",
        },
        {
            content: "The line is a rental of one item",
            trigger: `${SELECTED_ROW} .o_field_widget[name=rental_qty] input:value(1.00)`,
        },
        {
            content: "Rent two items",
            trigger: `${SELECTED_ROW} .o_field_widget[name=rental_qty] input`,
            run: "edit 2",
        },
        {
            content: "Start date",
            trigger: `${SELECTED_ROW} .o_field_widget[name=start_date] input`,
            run: "edit 06/01/2027",
        },
        {
            content: "End date",
            trigger: `${SELECTED_ROW} .o_field_widget[name=end_date] input`,
            run: "edit 06/05/2027",
        },
        {
            content: "Leave the line",
            trigger: "a[name=order_lines]",
            run: "click",
        },
        {
            content: "Two items for five days: ten days are charged",
            trigger:
                ".o_field_widget[name=order_line] .o_data_row:not(.o_selected_row) td[name=product_uom_qty]:contains('10.00')",
        },
        {
            content: "Confirm the order",
            trigger: ".o_form_view .o_statusbar_buttons button[name=action_confirm]",
            run: "click",
        },
        {
            content: "The order is confirmed",
            trigger:
                ".o_statusbar_status button.o_arrow_button_current[data-value=sale]",
        },
    ],
});
