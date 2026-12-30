/* Spec specs/automation_oca_phase2.md, section A (R10, R16, R33): an
 * automation manager gives a started automation a goal on its own records,
 * with a 14-day window counted from clicks, saves it, checks goals at once
 * and sees the participant who reached it. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("automation_oca_goal_tour", {
    steps: () => [
        {
            content: "Choose a goal on the automation's own records",
            trigger: ".o_form_view div[name='goal_kind'] input[data-value='document']",
            run: "click",
        },
        {
            content: "Count conversions for 14 days",
            trigger: ".o_form_view div[name='attribution_days'] input",
            run: "edit 14",
        },
        {
            content: "Count only messages that were clicked",
            trigger:
                ".o_form_view div[name='attribution_basis'] input[data-value='click']",
            run: "click",
        },
        {
            content: "Stop when reached is on by default",
            trigger: ".o_form_view div[name='goal_stop'] input:checked",
        },
        {
            content: "Save the automation",
            trigger: ".o_form_view .o_form_button_save",
            run: "click",
        },
        {
            content: "The automation is saved",
            trigger: ".o_form_view .o_form_saved",
        },
        {
            content: "Check goals now",
            trigger: ".o_form_view button[name='action_check_goals']",
            run: "click",
        },
        {
            content: "One participant reached the goal",
            trigger:
                ".o_form_view div[name='goal_reached'] .o_field_widget[name='goal_reached_count']:contains(1)",
        },
    ],
});
