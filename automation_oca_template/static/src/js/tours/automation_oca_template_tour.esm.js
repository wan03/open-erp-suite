/* Spec specs/automation_oca_phase2.md, acceptance test 34 (R73): an
 * automation manager clicks New on the automations, chooses "Start from a
 * template", picks "Bring back quiet contacts", keeps the name and confirms.
 * The new automation's form opens, in draft, and its step "We miss you" shows
 * its A/B test with two versions. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("automation_oca_template_tour", {
    steps: () => [
        {
            content: "Click New",
            trigger: ".o_control_panel .o-kanban-button-new",
            run: "click",
        },
        {
            content: "Choose to start from a template",
            trigger: ".modal button[name='action_gallery']",
            run: "click",
        },
        {
            content: "Pick the template",
            trigger: ".o_kanban_record:contains('Bring back quiet contacts')",
            run: "click",
        },
        {
            content: "The name is the template's",
            trigger: ".modal div[name='name'] input:value(Bring back quiet contacts)",
        },
        {
            content: "Confirm",
            trigger: ".modal button[name='action_create']",
            run: "click",
        },
        {
            content: "The new automation's form is open, in draft",
            trigger:
                ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='draft']",
        },
        {
            content: "Open the step",
            trigger:
                "div[name='automation_step_ids'] .o_kanban_record:contains('We miss you') .o_automation_kanban_header_title div:contains(Mail)",
            run: "click",
        },
        {
            content: "Go to the A/B test page",
            trigger: ".modal .o_notebook a.nav-link:contains('A/B test')",
            run: "click",
        },
        {
            content: "The A/B test is on",
            trigger: ".modal div[name='ab_enabled'] input:checked",
        },
        {
            content: "Version A is listed",
            trigger:
                ".modal div[name='ab_variant_ids'] .o_data_row td[name='code']:text(A)",
        },
        {
            content: "Version B is listed",
            trigger:
                ".modal div[name='ab_variant_ids'] .o_data_row td[name='code']:text(B)",
        },
    ],
});
