/* Spec specs/contract_recurring_revenue.md, acceptance test 9 (R14, R15): an
 * account manager opens the month summary, sees April first and marked in
 * progress with the Recompute button, then opens the revenue by contract pivot
 * and reads March's expansion and reactivation. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("contract_revenue_report_tour", {
    url: "/odoo",
    steps: () => [
        {
            content: "Open the apps menu",
            trigger: ".o_navbar_apps_menu button",
            run: "click",
        },
        {
            content: "Open Invoicing",
            trigger: ".o_app[data-menu-xmlid='account.menu_finance']",
            run: "click",
        },
        {
            content: "Open Reporting",
            trigger:
                ".o_menu_sections button[data-menu-xmlid='account.menu_finance_reports']",
            run: "click",
        },
        {
            content: "Open Recurring revenue",
            trigger:
                ".o-dropdown-item[data-menu-xmlid='contract_revenue_report.menu_contract_revenue']",
            run: "click",
        },
        {
            content: "The month summary lists April 2026 first, marked in progress",
            trigger:
                ".o_list_renderer .o_data_row:first-child:contains('2026-04'):contains('In progress')",
        },
        {
            content: "March is listed after it with its closing MRR",
            trigger:
                ".o_list_renderer .o_data_row:nth-child(2):contains('2026-03'):contains('11,200.00')",
        },
        {
            content: "Managers see the Recompute button",
            trigger: ".o_control_panel button[name='action_recompute']",
        },
        {
            content: "Open Reporting again",
            trigger:
                ".o_menu_sections button[data-menu-xmlid='account.menu_finance_reports']",
            run: "click",
        },
        {
            content: "Open Recurring revenue by contract",
            trigger:
                ".o-dropdown-item[data-menu-xmlid='contract_revenue_report.menu_contract_revenue_by_contract']",
            run: "click",
        },
        {
            content: "The pivot has the movement kinds in columns",
            trigger:
                ".o_pivot thead:contains('Expansion'):contains('Reactivation'):contains('Churn')",
        },
        {
            content: "March reads expansion 1,000.00 and reactivation 1,500.00",
            trigger:
                ".o_pivot tbody tr:contains('March 2026'):contains('1,000.00'):contains('1,500.00')",
        },
    ],
});
