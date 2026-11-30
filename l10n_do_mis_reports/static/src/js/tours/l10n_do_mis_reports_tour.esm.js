/* Spec specs/l10n_do_mis_reports.md, acceptance test 21 (R40, R41): an
 * accountant opens the Dominican statement of financial position from the
 * Reporting menu and reads the totals in MIS Builder's preview. */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

registry.category("web_tour.tours").add("l10n_do_mis_reports_tour", {
    url: "/odoo",
    steps: () => [
        ...stepUtils.goToAppSteps("account.menu_finance", "Open accounting"),
        {
            content: "Open the reporting menu",
            trigger: 'button[data-menu-xmlid="account.menu_finance_reports"]',
            run: "click",
        },
        {
            content: "Open the Dominican financial statements",
            trigger:
                'a[data-menu-xmlid="l10n_do_mis_reports.l10n_do_financial_statement_menu"]',
            run: "click",
        },
        {
            content: "The statement of financial position is proposed",
            trigger:
                ".modal div[name='statement'] " +
                "input:value(DO – Statement of financial position (NIIF for SMEs))",
        },
        {
            content: "Open the end date",
            trigger: ".modal div[name='date_to'] button",
            run: "click",
        },
        {
            content: "End date 31/12/2026",
            trigger: ".modal div[name='date_to'] input",
            run: "click && edit 12/31/2026 && click .modal-title",
        },
        {
            content: "The comparative column is on",
            trigger: ".modal div[name='comparative'] input:checked",
        },
        {
            content: "Show",
            trigger: ".modal button[name='action_show']",
            run: "click",
        },
        {
            content: "Total assets, current year",
            // MIS computes the whole report in one call; slow CI runners need
            // more than the default 10 seconds.
            timeout: 60000,
            trigger:
                "table.mis_builder tr:has(td:first-child:contains('Total assets')) " +
                "td:nth-child(2):contains('1,710,600.00')",
        },
        {
            content: "Total assets, comparative year",
            trigger:
                "table.mis_builder tr:has(td:first-child:contains('Total assets')) " +
                "td:nth-child(3):contains('1,642,000.00')",
        },
    ],
});
