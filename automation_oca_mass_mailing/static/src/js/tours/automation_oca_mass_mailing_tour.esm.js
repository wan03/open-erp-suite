/* Spec specs/automation_oca_mass_mailing.md, acceptance test 24 (R12, R15, R16):
 * an automation manager creates an automation on leads with a root SMS step,
 * then opens the step mailing of that step (second tour, on the saved
 * automation). */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("automation_oca_mass_mailing_sms_step_tour", {
    url: "/odoo/action-automation_oca.automation_configuration_act_window/new",
    steps: () => [
        {
            content: "Name the automation",
            trigger: ".o_form_view div[name='name'] input",
            run: "edit Spring texts",
        },
        {
            content: "Run it on leads",
            trigger: ".o_form_view div[name='model_id'] input",
            run: "edit Lead",
        },
        {
            content: "Pick the lead model",
            trigger: ".o-autocomplete--dropdown-item a:text(Lead)",
            run: "click",
        },
        {
            content: "Add a step",
            trigger: "div[name='automation_step_ids'] .o-kanban-button-new",
            run: "click",
        },
        {
            content: "Name the step",
            trigger: ".modal div[name='name'] input",
            run: "edit Text welcome",
        },
        {
            content: "Open the step kinds",
            trigger: ".modal div[name='step_type'] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Make it an SMS step",
            trigger: ".o_select_menu_menu .o_select_menu_item:text(SMS)",
            run: "click",
        },
        {
            content: "Choose the SMS template",
            trigger: ".modal div[name='sms_template_id'] input",
            run: "edit ST1",
        },
        {
            content: "Pick ST1",
            trigger: ".o-autocomplete--dropdown-item a:text(ST1)",
            run: "click",
        },
        {
            content: "The opt-out link is on by default",
            trigger: ".modal div[name='sms_allow_unsubscribe'] input:checked",
        },
        {
            content: "Save the step",
            trigger: ".modal .o_form_button_save",
            run: "click",
        },
        {
            content: "The step is on the automation",
            trigger:
                "div[name='automation_step_ids'] .o_kanban_record:not(.o-kanban-button-new):contains('Text welcome')",
        },
        {
            content: "Closing the step dialog saved the automation",
            trigger: ".o_form_view .o_form_saved",
        },
    ],
});

registry
    .category("web_tour.tours")
    .add("automation_oca_mass_mailing_step_mailing_tour", {
        steps: () => [
            {
                content: "Open the SMS step",
                trigger:
                    "div[name='automation_step_ids'] .o_kanban_record:contains('Text welcome') .o_automation_kanban_header_title div:contains(SMS)",
                run: "click",
            },
            {
                content: "Open its step mailing",
                trigger: ".modal button[name='action_open_step_mailing']",
                run: "click",
            },
            {
                content: "The step mailing form is an SMS mailing",
                trigger:
                    ".o_action_manager .o_form_view div[name='sms_subject']:contains('Text welcome')",
            },
            {
                content: "It says it belongs to an automation step",
                trigger:
                    ".o_form_view div[name='automation_step_mailing']:contains('Spring texts')",
            },
            {
                content: "It offers no way to send, test or duplicate it",
                trigger:
                    ".o_form_view .o_form_statusbar:not(:has(button[name='action_duplicate'])):not(:has(button[name='action_test'])):not(:has(button[name='action_put_in_queue']))",
            },
        ],
    });
