/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * Issue #239 part 2 (specs/hr-payroll-survey.md §6 H1, acceptance test 7): a
 * payroll officer enters a payslip for a month with a company-wide holiday, sees
 * the holiday line in the worked days, saves and computes it, then sends it by
 * email from the payslip list. The Python side (tests/test_tour.py) checks the
 * payslip and the email.
 */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

const WORKED_DAYS = ".o_field_widget[name=worked_days_line_ids]";

registry.category("web_tour.tours").add("payroll_worked_days_fix_tour", {
    steps: () => [
        ...stepUtils.goToAppSteps("payroll.payroll_menu_root", "Open Payroll"),
        {
            content: "Open Employee Payslips",
            trigger: ".o_menu_sections [data-menu-xmlid='payroll.hr_payslip_menu']",
            run: "click",
        },
        {
            content: "The payslip list is open",
            trigger: ".o_control_panel .o_breadcrumb:contains(Payslips)",
        },
        {
            content: "Create a payslip",
            trigger: ".o_list_view .o_list_button_add",
            run: "click",
        },
        {
            content: "Open the period start",
            trigger: ".o_field_widget[name=date_from] button[data-field=date_from]",
            run: "click",
        },
        {
            content: "Period start",
            trigger: ".o_field_widget[name=date_from] input[data-field=date_from]",
            run: "edit 06/01/2026",
        },
        {
            content: "Open the period end",
            trigger: ".o_field_widget[name=date_from] button[data-field=date_to]",
            run: "click",
        },
        {
            content: "Period end",
            trigger: ".o_field_widget[name=date_from] input[data-field=date_to]",
            run: "edit 06/30/2026",
        },
        {
            content: "Choose the employee",
            trigger: ".o_field_widget[name=employee_id] input",
            run: "edit Ana Ficticia",
        },
        {
            content: "Pick Ana",
            trigger: ".o-autocomplete--dropdown-item a:contains(Ana Ficticia Pérez)",
            run: "click",
        },
        {
            content: "The holiday is a GLOBAL line of the worked days",
            trigger: `${WORKED_DAYS} .o_data_row td[name=code]:contains(GLOBAL)`,
        },
        {
            content: "The schedule's days are a WORK100 line",
            trigger: `${WORKED_DAYS} .o_data_row td[name=code]:contains(WORK100)`,
        },
        ...stepUtils.saveForm(),
        {
            content: "Compute the payslip",
            trigger: ".o_form_view button[name=compute_sheet]",
            run: "click",
        },
        {
            content: "The payslip is computed",
            trigger: ".o_statusbar_status .o_arrow_button_current:contains(Waiting)",
        },
        {
            content: "Back to the payslip list",
            trigger: ".o_breadcrumb .o_back_button a, .o_breadcrumb a:first",
            run: "click",
        },
        {
            content: "Select the payslip",
            trigger:
                ".o_list_view .o_data_row:contains(Ana Ficticia Pérez) .o_list_record_selector input",
            run: "click",
        },
        {
            content: "Open the actions",
            trigger: ".o_control_panel .o_cp_action_menus button:contains(Actions)",
            run: "click",
        },
        {
            content: "Send it by email",
            trigger: ".o-dropdown-item:contains(Send email with payslip)",
            run: "click",
        },
        {
            content: "Send",
            trigger: ".modal button[name=action_send_mail]",
            run: "click",
        },
        {
            content: "The dialog is closed",
            trigger: "body:not(:has(.modal))",
        },
    ],
});
