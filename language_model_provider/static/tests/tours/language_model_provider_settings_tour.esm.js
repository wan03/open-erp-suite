/* Spec specs/crm_lead_suggestion.md, R10, R16, R30, R31, R32: an administrator
 * (Spanish) chooses the basis for personal data, turns language models on, sees who
 * chose it, opens the providers from the settings, adds a test provider and tests its
 * connection. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("language_model_provider_settings_tour", {
    url: "/odoo/action-base_setup.action_general_configuration",
    steps: () => [
        {
            content: "The block of language models is in the general settings",
            trigger:
                "#language_model_enabled_setting:contains('Permitir el uso de modelos de lenguaje')",
        },
        {
            content: "The choice shows its help text",
            trigger:
                "#language_model_personal_data_basis_setting:contains('Elija según el criterio de su asesor legal')",
        },
        {
            content: "Choose the basis for personal data",
            trigger:
                "#language_model_personal_data_basis_setting .o_field_widget[name='language_model_personal_data_basis'] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Pick the commercial relationship",
            trigger:
                ".o_select_menu_menu .o_select_menu_item:contains('Relación comercial o contractual con el contacto')",
            run: "click",
        },
        {
            content: "Turn language models on",
            trigger:
                "#language_model_enabled_setting .o_field_widget[name='language_model_enabled'] input",
            run: "check",
        },
        {
            content: "Save the settings (the page reloads)",
            trigger: ".o_form_button_save",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The settings show who chose and when",
            trigger:
                "body:not(:has(.o_dirty_warning)) #language_model_personal_data_basis_setting .o_field_widget[name='language_model_personal_data_basis_chosen']:contains('Elegido por')",
        },
        {
            content: "Open the providers",
            trigger: "#language_model_enabled_setting button:contains('Proveedores')",
            run: "click",
        },
        {
            content: "Add a provider",
            trigger: ".o_list_button_add",
            run: "click",
        },
        {
            content: "Name it",
            trigger: ".o_field_widget[name='name'] input",
            run: "edit Servidor de prueba",
        },
        {
            content: "Choose the test kind",
            trigger: ".o_field_widget[name='kind'] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Pick the test kind",
            trigger:
                ".o_select_menu_menu .o_select_menu_item:contains('Prueba (sin conexión)')",
            run: "click",
        },
        {
            content: "The kind's defaults are filled in",
            trigger: ".o_field_widget[name='base_url'] input:value(http://localhost)",
        },
        {
            content: "The location is on our own servers",
            trigger:
                ".o_field_widget[name='location'] input.o_select_menu_toggler:value('En nuestros servidores')",
        },
        {
            content: "Name the model",
            trigger: ".o_field_widget[name='model_name'] input",
            run: "edit modelo-prueba",
        },
        {
            content: "Test the connection (the form is saved first)",
            trigger: "button[name='action_test_connection']",
            run: "click",
        },
        {
            content: "The notification says the connection works",
            trigger: ".o_notification:contains('La conexión funciona')",
        },
        {
            content: "The record is saved",
            trigger: ".o_form_view .o_breadcrumb:contains('Servidor de prueba')",
        },
    ],
});
