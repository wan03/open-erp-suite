/* Spec specs/l10n_do_bank_payment_file.md, acceptance test 18: an accountant sets
 * a supplier account's type, pays two vendor bills with a Banesco payment order
 * and generates the file. */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const {DateTime} = luxon;

registry.category("web_tour.tours").add("l10n_do_bank_payment_file_tour", {
    steps: () => [
        {
            content: "Open the Dominican account types",
            trigger: "div[name='l10n_do_account_type'] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Choose savings",
            trigger: ".o_select_menu_menu .o_select_menu_item:text(Savings)",
            run: "click",
        },
        ...stepUtils.saveForm(),
        stepUtils.goToUrl("/odoo/action-account.action_move_in_invoice_type"),
        {
            content: "Select the bill of José Pérez Núñez",
            trigger:
                ".o_data_row:contains('José Pérez Núñez') .o_list_record_selector input",
            run: "click",
        },
        {
            content: "Select the bill of Ferretería La Tuerca",
            trigger:
                ".o_data_row:contains('Ferretería La Tuerca') .o_list_record_selector input",
            run: "click",
        },
        {
            content: "Add them to a payment order",
            trigger: "button[name='create_account_payment_line']",
            run: "click",
        },
        {
            content: "The order uses the Banesco file, by ACH",
            trigger: ".o_form_view div[name='l10n_do_channel'] input:value('ACH')",
        },
        {
            content: "Fixed execution date by default",
            trigger: "div[name='date_prefered'] input:value('Fixed Date')",
        },
        {
            // The spec's date is 2026-12-15 with the clock frozen at 2026-12-10;
            // the browser runs on the real clock, so the tour uses a date in the
            // future (an execution date in the past is refused).
            content: "Set the execution date",
            trigger: "div[name='date_scheduled'] input",
            run: `edit ${DateTime.now().plus({days: 5}).toFormat("MM/dd/yyyy")} && press Enter`,
        },
        ...stepUtils.saveForm(),
        {
            content: "Confirm",
            trigger: "button[name='draft2open']",
            run: "click",
        },
        {
            content: "Generate the file",
            trigger: "button[name='open2generated']",
            run: "click",
        },
        {
            content: "The order is in state file generated",
            trigger:
                ".o_statusbar_status button.o_arrow_button_current:contains('File Generated')",
        },
        {
            content: "The file is attached",
            trigger: "div[name='payment_file_datas']:contains('.txt')",
        },
        {
            content: "The reminder to upload the file at the bank is shown",
            trigger: "div[name='l10n_do_banesco_reminder']:contains('Banesco')",
        },
    ],
});
