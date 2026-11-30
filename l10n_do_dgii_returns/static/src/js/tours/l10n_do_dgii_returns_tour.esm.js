/* Spec specs/l10n_do_dgii_returns.md, acceptance test 24: an accountant checks an
 * IT-1. */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

registry.category("web_tour.tours").add("l10n_do_dgii_returns_it1_tour", {
    url: "/odoo",
    steps: () => [
        ...stepUtils.goToAppSteps("account.menu_finance", "Open accounting"),
        {
            content: "Open the Reporting menu",
            trigger: "button[data-menu-xmlid='account.menu_finance_reports']",
            run: "click",
        },
        {
            content: "Open DGII returns",
            trigger: "a[data-menu-xmlid='l10n_do_dgii_returns.menu_return']",
            run: "click",
        },
        {
            content: "Create a return",
            trigger: ".o_list_button_add",
            run: "click",
        },
        {
            content: "The kind is IT-1 by default",
            trigger: "div[name='kind']",
        },
        {
            content: "Period 202608",
            trigger: ".o_field_widget[name='period'] input",
            run: "edit 202608",
        },
        {
            content: "Compute",
            trigger: "button[name='action_compute']",
            run: "click",
        },
        {
            content: "The return is computed",
            trigger:
                ".o_statusbar_status button.o_arrow_button_current[data-value='computed']",
        },
        {
            content: "Open the IT-1 page",
            trigger: "a.nav-link:contains('IT-1')",
            run: "click",
        },
        {
            content: "IT-1 34 shows the new credit",
            trigger:
                ".o_field_widget[name='it1_box_ids'] tr.o_data_row:has(td[name='number']:contains('34')) td[name='amount']:contains('2,828.57')",
        },
        {
            content: "Open the sources of IT-1 11",
            trigger:
                ".o_field_widget[name='it1_box_ids'] tr.o_data_row:has(td[name='number']:contains('11')):has(td[name='amount']:contains('100,000.00')) button[name='action_open_sources']",
            run: "click",
        },
        {
            content: "Three documents make up box 11",
            trigger: ".o_list_view:has(th[data-name='move_date'])",
            run() {
                const rows = document.querySelectorAll(
                    ".o_list_view:has(th[data-name='move_date']) tbody tr.o_data_row"
                );
                if (rows.length !== 3) {
                    throw new Error(`expected 3 sources, found ${rows.length}`);
                }
            },
        },
        {
            content: "Back to the return",
            trigger: ".breadcrumb-item a:contains('IT-1 202608'), .modal .btn-close",
            run: "click",
        },
        {
            content: "Open the warnings",
            trigger: "button[name='action_open_findings']",
            run: "click",
        },
        {
            content: "The warnings are listed",
            trigger: ".o_list_view tbody tr.o_data_row:contains('Warning')",
        },
        {
            content: "Back to the return",
            trigger: ".breadcrumb-item a:contains('IT-1 202608')",
            run: "click",
        },
        {
            content: "Print",
            trigger: "button[name='action_print']",
            run: "click",
        },
        {
            content: "Still on the return",
            trigger:
                ".o_form_view .o_field_widget[name='name']:contains('IT-1 202608')",
        },
    ],
});
