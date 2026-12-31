/* Services survey V10 (T4): three technicians submitted their sheets of one week.
 * The reviewer sees one reminder, not three. The reminder is on the first sheet;
 * after approving it, the reminder is on the next sheet still waiting. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("hr_timesheet_sheet_activity_review_tour", {
    url: "/odoo",
    steps: () => [
        {
            content: "One reminder for the three submitted sheets",
            trigger: ".o_menu_systray .o-mail-ActivityMenu-counter:text('1')",
        },
        {
            content: "Open the reminders",
            trigger: ".o_menu_systray .o-mail-ActivityMenu-counter",
            run: "click",
        },
        {
            content: "Open the timesheet sheets that have a reminder",
            trigger: ".o-mail-ActivityGroup[data-model_name='hr_timesheet.sheet']",
            run: "click",
        },
        {
            content: "Show the sheets as a list",
            trigger: ".o_control_panel .o_switch_view.o_list",
            run: "click",
        },
        {
            content: "Open the first technician's sheet",
            trigger:
                ".o_list_renderer .o_data_row:contains('Técnico Ficticio 1') td.o_data_cell",
            run: "click",
        },
        {
            content: "The review reminder is on this sheet, in Spanish",
            trigger: ".o-mail-Activity:contains('Revisar hoja de horas')",
        },
        {
            content: "Approve the sheet",
            trigger: ".o_form_view button[name='action_timesheet_done']",
            run: "click",
        },
        {
            content: "The sheet is approved and no longer carries the reminder",
            trigger:
                ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='done']",
        },
        {
            trigger: ".o-mail-Chatter:not(:has(.o-mail-Activity))",
        },
        {
            content: "Go back to the list",
            trigger: ".o_breadcrumb .o_back_button, .o_breadcrumb li.breadcrumb-item a",
            run: "click",
        },
        {
            content: "Open the second technician's sheet",
            trigger:
                ".o_list_renderer .o_data_row:contains('Técnico Ficticio 2') td.o_data_cell",
            run: "click",
        },
        {
            content: "The same reminder now waits on this sheet",
            trigger: ".o-mail-Activity:contains('Revisar hoja de horas')",
        },
        {
            content: "Still one reminder in all",
            trigger: ".o_menu_systray .o-mail-ActivityMenu-counter:text('1')",
        },
    ],
});
