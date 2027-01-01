/* Issue #339: on the form of an employee who was just duplicated, plan another
 * working time. The test then checks that the first employee's calendar is
 * unchanged. Selectors use field and page names, not labels, so the tour does not
 * depend on the user's language. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("hr_employee_calendar_planning_copy_tour", {
    steps: () => [
        {
            content: "Open the page that holds the calendar planning",
            trigger: ".o_form_view .o_notebook a.nav-link[name='payroll_information']",
            run: "click",
        },
        {
            content: "Edit the planning line that came with the copy",
            trigger:
                ".o_field_widget[name='calendar_ids'] .o_data_row td.o_data_cell[name='calendar_id']",
            run: "click",
        },
        {
            content: "Look for the other working time",
            trigger:
                ".o_field_widget[name='calendar_ids'] .o_data_row .o_field_widget[name='calendar_id'] input",
            run: "edit Horario Ficticio de Tarde",
        },
        {
            content: "Choose it",
            trigger:
                ".o-autocomplete--dropdown-item .dropdown-item:contains('Horario Ficticio de Tarde')",
            run: "click",
        },
        {
            content: "Save the employee",
            trigger: ".o_form_view .o_form_button_save",
            run: "click",
        },
        {
            content: "The employee is saved",
            trigger: ".o_form_view .o_form_saved",
        },
        {
            content: "The planning line shows the other working time",
            trigger:
                ".o_field_widget[name='calendar_ids'] .o_data_row td[name='calendar_id']:contains('Horario Ficticio de Tarde')",
        },
    ],
});
