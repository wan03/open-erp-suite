/* Spec specs/l10n_do_dgii_formats.md, acceptance test 21: an accountant checks
 * and downloads a 606, then follows an error row to its bill. */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

registry.category("web_tour.tours").add("l10n_do_dgii_formats_606_tour", {
    url: "/odoo",
    steps: () => [
        ...stepUtils.goToAppSteps("account.menu_finance", "Open accounting"),
        {
            content: "Open the reporting menu",
            trigger: 'button[data-menu-xmlid="account.menu_finance_reports"]',
            run: "click",
        },
        {
            content: "Open DGII formats",
            trigger: 'a[data-menu-xmlid="l10n_do_dgii_formats.menu_report"]',
            run: "click",
        },
        {
            content: "Create a period report",
            trigger: ".o_list_button_add",
            run: "click",
        },
        {
            content: "The format field is there (606 by default)",
            trigger: 'div[name="format"]',
        },
        {
            content: "Period 202603",
            trigger: 'div[name="period"] input',
            run: "edit 202603",
        },
        ...stepUtils.saveForm(),
        {
            content: "Generate",
            trigger: 'button[name="action_generate"]',
            run: "click",
        },
        {
            content: "The file is attached",
            trigger:
                'div[name="file_data"]:contains("DGII_F_606_131000001_202603.TXT")',
        },
        {
            content: "The download button is there",
            trigger: 'button[name="action_download"]',
        },
        {
            content: "Open the rows",
            trigger: 'button[name="action_open_rows"]',
            run: "click",
        },
        {
            content: "DGII's field names are the columns",
            trigger: 'th[data-name="f606_23"]:contains("Forma de Pago")',
        },
        {
            content: "The row of the bill is listed with its columns",
            trigger:
                '.o_data_row:has(td[name="f606_04"]:contains("B0100000123")) td[name="f606_10"]:contains("15000.00")',
        },
        {
            content: "Open the search options",
            trigger: ".o_searchview_dropdown_toggler",
            run: "click",
        },
        {
            content: "Filter the errors",
            trigger: '.o_filter_menu .o_menu_item:contains("Errors")',
            run: "click",
        },
        {
            content: "There are no errors",
            trigger: ".o_list_renderer:not(:has(.o_data_row))",
        },
    ],
});

registry.category("web_tour.tours").add("l10n_do_dgii_formats_606_errors_tour", {
    url: "/odoo/action-l10n_do_dgii_formats.action_report",
    steps: () => [
        {
            content: "Open the 606 of 202603",
            trigger: '.o_data_row td[name="period"]:contains("202603")',
            run: "click",
        },
        {
            content: "Generate again",
            trigger: 'button[name="action_generate"]',
            run: "click",
        },
        {
            content: "The report has errors and no file",
            trigger: '.alert-danger:contains("The report has errors")',
        },
        {
            content: "Open the rows tab",
            trigger: 'a.nav-link:contains("Rows")',
            run: "click",
        },
        {
            content: "Follow the error row to its bill",
            trigger:
                'div[name="line_ids"] .o_data_row:contains("B0100000999") button[name="action_open_move"]',
            run: "click",
        },
        {
            content: "The bill is open",
            trigger:
                'div[name="l10n_do_dgii_fiscal_number"] input:value("B0100000999")',
        },
    ],
});
