/* Spec specs/automation_oca_phase2.md, R60 and R64: an automation manager
 * opens an email step, chooses "within a sending window" and reads the
 * one-line summary of the window. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("automation_oca_send_time_window_tour", {
    steps: () => [
        {
            content: "Open the email step",
            trigger:
                "div[name='automation_step_ids'] .o_kanban_record:contains('Hello') .o_automation_kanban_header_title div:contains(Mail)",
            run: "click",
        },
        {
            content: "Open the timing settings",
            trigger: ".modal .nav-link:contains(Timing)",
            run: "click",
        },
        {
            content: "Choose a sending window",
            trigger: ".modal div[name='send_time_mode'] input[data-value='window']",
            run: "click",
        },
        {
            content: "The summary describes the default window",
            trigger:
                ".modal div[name='send_time_summary']:contains(\"Runs Monday to Friday, 09:00 to 17:00\")",
        },
        {
            content: "Save the step",
            trigger: ".modal .o_form_button_save",
            run: "click",
        },
        {
            content: "The step dialog is closed",
            trigger: "body:not(:has(.modal))",
        },
        {
            content: "Closing the step dialog saved the automation",
            trigger: ".o_form_view .o_form_saved",
        },
    ],
});
