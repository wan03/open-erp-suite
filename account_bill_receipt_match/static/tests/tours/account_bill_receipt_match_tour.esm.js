/* Spec specs/account_bill_receipt_match.md, acceptance test 21 (R32-R36): open the
 * vendor bills, filter the held ones, open the held bill, read its Receipt check
 * tab, release the hold with a reason and see the released state. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("account_bill_receipt_match_tour", {
    url: "/odoo/action-account.action_move_in_invoice_type",
    steps: () => [
        {
            content: "Open the search options",
            trigger: ".o_searchview_dropdown_toggler",
            run: "click",
        },
        {
            content: "Filter the bills on receipt hold",
            trigger: '.o_filter_menu .o-dropdown-item:contains("On receipt hold")',
            run: "click",
        },
        {
            content: "Only the held bill is listed, with its badge",
            trigger:
                '.o_list_renderer:not(:has(.o_data_row:nth-child(2))) .o_data_row:contains("On hold")',
        },
        {
            content: "Open the held bill",
            trigger: ".o_data_row:first .o_data_cell:first",
            run: "click",
        },
        {
            content: "The red banner explains the hold",
            trigger:
                '.alert-danger:contains("Payment on hold: this bill charges more than has been received.")',
        },
        {
            content: "The badge reads On hold",
            trigger: '.o_field_widget[name="receipt_check_state"]:contains("On hold")',
        },
        {
            content: "Open the Receipt check tab",
            trigger: 'a.nav-link:contains("Receipt check")',
            run: "click",
        },
        {
            content: "The over-billed row is red and shows the excess",
            trigger:
                '.o_field_widget[name="receipt_check_line_ids"] .o_data_row.text-danger:contains("Saco de cemento 42.5 kg"):contains("10.00")',
        },
        {
            content: "Release the hold",
            trigger: 'button[name="action_receipt_release_open"]',
            run: "click",
        },
        {
            content: "Type the reason",
            trigger: '.modal .o_field_widget[name="reason"] textarea',
            run: "edit El proveedor emitirá nota de crédito por 10 sacos.",
        },
        {
            content: "Confirm",
            trigger: '.modal button[name="action_confirm"]',
            run: "click",
        },
        {
            content: "The badge reads Released",
            trigger:
                'body:not(:has(.modal)) .o_field_widget[name="receipt_check_state"]:contains("Released")',
        },
        {
            content: "The yellow banner shows the reason",
            trigger:
                '.alert-warning:contains("El proveedor emitirá nota de crédito por 10 sacos.")',
        },
        {
            content: "Hold again is offered",
            trigger: 'button[name="action_receipt_hold_again"]',
        },
    ],
});
