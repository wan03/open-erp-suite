/* Issue #341: on the form of an employee planned on two calendars with public
 * holidays, remove the planning line of the second calendar and save, as an HR
 * manager. Selectors use field and page names, not labels, so the tour does not
 * depend on the user's language. */
import {registry} from "@web/core/registry";

const lineOfTheSecondCalendar =
    ".o_field_widget[name='calendar_ids'] .o_data_row:has(td[name='calendar_id']:contains('Horario Ficticio de Tarde'))";

registry.category("web_tour.tours").add("hr_employee_calendar_planning_remove_tour", {
    steps: () => [
        {
            content: "Open the page that holds the calendar planning",
            trigger: ".o_form_view .o_notebook a.nav-link[name='payroll_information']",
            run: "click",
        },
        {
            content: "Remove the planning line of the second calendar",
            trigger: `${lineOfTheSecondCalendar} .o_list_record_remove`,
            run: "click",
        },
        {
            content: "The line is gone from the list",
            trigger:
                ".o_field_widget[name='calendar_ids']:not(:has(td[name='calendar_id']:contains('Horario Ficticio de Tarde')))",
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
            content: "The line of the first calendar is still there",
            trigger:
                ".o_field_widget[name='calendar_ids'] .o_data_row td[name='calendar_id']:contains('Horario Ficticio de Mañana')",
        },
        {
            content: "The saved planning has no line of the second calendar",
            trigger:
                ".o_form_view:has(.o_form_saved) .o_field_widget[name='calendar_ids']:not(:has(td[name='calendar_id']:contains('Horario Ficticio de Tarde')))",
        },
    ],
});
