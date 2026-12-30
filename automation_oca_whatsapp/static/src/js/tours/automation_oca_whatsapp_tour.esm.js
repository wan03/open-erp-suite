/* Spec specs/automation_oca_phase2.md, acceptance test 35 (R80, R82) as a
 * browser journey: an automation manager who is not a WhatsApp user builds an
 * automation on contacts with a root WhatsApp step (gateway and approved
 * template), then opens the step mailing of that step, which opens in the
 * reduced WhatsApp form (second tour, on the saved automation). */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("automation_oca_whatsapp_step_tour", {
    url: "/odoo/action-automation_oca.automation_configuration_act_window/new",
    steps: () => [
        {
            content: "Name the automation",
            trigger: ".o_form_view div[name='name'] input",
            run: "edit Order notice",
        },
        {
            content: "Run it on contacts",
            trigger: ".o_form_view div[name='model_id'] input",
            run: "edit Contact",
        },
        {
            content: "Pick the contact model",
            trigger: ".o-autocomplete--dropdown-item a:text(Contact)",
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
            run: "edit Order ready",
        },
        {
            content: "Open the step kinds",
            trigger: ".modal div[name='step_type'] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Make it a WhatsApp step",
            trigger: ".o_select_menu_menu .o_select_menu_item:text(WhatsApp)",
            run: "click",
        },
        {
            content: "Choose the gateway",
            trigger: ".modal div[name='whatsapp_gateway_id'] input",
            run: "edit Ventas",
        },
        {
            content: "Pick the gateway Ventas",
            trigger: ".o-autocomplete--dropdown-item a:text(Ventas)",
            run: "click",
        },
        {
            content: "Choose the template",
            trigger: ".modal div[name='whatsapp_template_id'] input",
            run: "edit Pedido",
        },
        {
            content: "Pick the approved template",
            trigger: ".o-autocomplete--dropdown-item a:text(Pedido listo)",
            run: "click",
        },
        {
            content: "Contacts are not leads: no option to create a contact",
            trigger:
                ".modal .o_form_view:not(:has(div[name='whatsapp_create_contact']))",
        },
        {
            content: "Save the step",
            trigger: ".modal .o_form_button_save",
            run: "click",
        },
        {
            content: "The step is on the automation",
            trigger:
                "div[name='automation_step_ids'] .o_kanban_record:not(.o-kanban-button-new):contains('Order ready')",
        },
        {
            content: "Closing the step dialog saved the automation",
            trigger: ".o_form_view .o_form_saved",
        },
    ],
});

registry.category("web_tour.tours").add("automation_oca_whatsapp_step_mailing_tour", {
    steps: () => [
        {
            content: "Open the WhatsApp step",
            trigger:
                "div[name='automation_step_ids'] .o_kanban_record:contains('Order ready') .o_automation_kanban_header_title div:contains(WhatsApp)",
            run: "click",
        },
        {
            content: "Open its step mailing",
            trigger: ".modal button[name='action_open_step_mailing']",
            run: "click",
        },
        {
            content: "The step mailing opens in the reduced WhatsApp form",
            trigger:
                ".o_action_manager .o_form_view:has(div[name='whatsapp_sent']) div[name='name']:contains('Order ready')",
        },
        {
            content: "It offers no way to send, test or duplicate it",
            trigger:
                ".o_action_manager .o_form_view:not(:has(button[name='action_duplicate'])):not(:has(button[name='action_test'])):not(:has(button[name='action_put_in_queue']))",
        },
    ],
});
