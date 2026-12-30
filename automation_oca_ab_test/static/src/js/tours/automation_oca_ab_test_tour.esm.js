/* Spec specs/automation_oca_phase2.md, section C (R40, R41): an automation
 * manager opens the email step of a draft automation, turns on its A/B test,
 * gives version B its own template and saves. */
import {registry} from "@web/core/registry";

// The dialog of a version: the step's dialog has a template field too.
const VERSION_DIALOG = ".modal:has(div[name='metric_value'])";

registry.category("web_tour.tours").add("automation_oca_ab_test_tour", {
    steps: () => [
        {
            content: "Open the email step",
            trigger:
                "div[name='automation_step_ids'] .o_kanban_record:contains('Welcome') .o_automation_kanban_header_title div:contains(Mail)",
            run: "click",
        },
        {
            content: "Go to the A/B test page",
            trigger: ".modal .o_notebook a.nav-link:contains('A/B test')",
            run: "click",
        },
        {
            content: "Turn the A/B test on",
            trigger: ".modal div[name='ab_enabled'] input",
            run: "click",
        },
        {
            content: "Pick a winner is the default mode",
            trigger: ".modal div[name='ab_mode'] input[data-value='winner']:checked",
        },
        {
            content: "Open version B",
            trigger:
                ".modal div[name='ab_variant_ids'] .o_data_row:contains('B') td[name='code']",
            run: "click",
        },
        {
            content: "The form of version B is open",
            trigger: `${VERSION_DIALOG} h1:contains(B)`,
        },
        {
            content: "Choose the template of version B",
            trigger: `${VERSION_DIALOG} div[name='mail_template_id'] input`,
            run: "edit MT5",
        },
        {
            content: "Pick MT5",
            trigger: ".o-autocomplete--dropdown-item a:text(MT5)",
            run: "click",
        },
        {
            content: "Keep version B",
            trigger: `${VERSION_DIALOG} .o_form_button_save`,
            run: "click",
        },
        {
            content: "The form of version B is closed",
            trigger: "body:not(:has(.modal div[name='metric_value']))",
        },
        {
            content: "Version B uses MT5",
            trigger:
                ".modal div[name='ab_variant_ids'] .o_data_row:contains('B'):contains('MT5')",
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
            content: "The automation is saved",
            trigger: ".o_form_view .o_form_saved",
        },
    ],
});
