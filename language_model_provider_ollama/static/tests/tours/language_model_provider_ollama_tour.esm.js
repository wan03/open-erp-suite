/* Spec specs/crm_lead_suggestion.md, R70, R74, R16: an administrator (Spanish) adds a
 * provider of kind Ollama, sees the kind's defaults, no key field and the Ollama
 * fields, and tests the connection. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("language_model_provider_ollama_tour", {
    url: "/odoo/action-language_model_provider.language_model_provider_action",
    steps: () => [
        {
            content: "Add a provider",
            trigger: ".o_list_button_add",
            run: "click",
        },
        {
            content: "Name it",
            trigger: ".o_field_widget[name='name'] input",
            run: "edit Servidor de la oficina",
        },
        {
            content: "Open the kinds",
            trigger: ".o_field_widget[name='kind'] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Pick Ollama",
            trigger:
                ".o_select_menu_menu .o_select_menu_item:contains('Ollama (servidor propio)')",
            run: "click",
        },
        {
            content: "The address of a local Ollama server is filled in",
            trigger:
                ".o_field_widget[name='base_url'] input:value(http://localhost:11434)",
        },
        {
            content: "The location is on our own servers",
            trigger:
                ".o_field_widget[name='location'] input.o_select_menu_toggler:value('En nuestros servidores')",
        },
        {
            content: "The waiting time is 120 seconds",
            trigger: ".o_field_widget[name='timeout'] input:value(120)",
        },
        {
            content: "There is no key field for this kind",
            trigger:
                ".o_form_view:not(:has(.o_field_widget[name='api_key_input'])) label:contains('Tamaño de contexto (tokens)')",
        },
        {
            content: "The context size is 8192 (Spanish digit grouping)",
            trigger: ".o_field_widget[name='ollama_num_ctx'] input:value(8.192)",
        },
        {
            content: "Keep the model loaded five minutes",
            trigger: ".o_field_widget[name='ollama_keep_alive'] input",
            run: "edit 5m",
        },
        {
            content: "Name the model",
            trigger: ".o_field_widget[name='model_name'] input",
            run: "edit llama3.2",
        },
        {
            content: "Test the connection (the form is saved first)",
            trigger: "button[name='action_test_connection']",
            run: "click",
        },
        {
            content: "The notification says the model is available",
            trigger:
                ".o_notification:contains('Conexión correcta. Ollama 0.5.1; el modelo llama3.2 está disponible.')",
        },
        {
            content: "The record is saved",
            trigger: ".o_form_view .o_breadcrumb:contains('Servidor de la oficina')",
        },
    ],
});
