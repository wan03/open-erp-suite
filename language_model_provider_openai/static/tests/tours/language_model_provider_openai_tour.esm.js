/* Spec specs/crm_lead_suggestion.md, R90, R96, R95, R10, R16: an administrator
 * (Spanish) adds a provider of an OpenAI-compatible service, sees the kind's
 * defaults and fields, types a key, tests the connection, and the key is never
 * shown back. */
import {registry} from "@web/core/registry";

const KEY = "sk-tour-456";

registry.category("web_tour.tours").add("language_model_provider_openai_tour", {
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
            run: "edit Servicio en la nube",
        },
        {
            content: "Open the kinds",
            trigger: ".o_field_widget[name='kind'] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Pick the OpenAI-compatible service",
            trigger:
                ".o_select_menu_menu .o_select_menu_item:contains('Servicio compatible con la API de OpenAI (con clave)')",
            run: "click",
        },
        {
            content: "The service's usual address is filled in",
            trigger:
                ".o_field_widget[name='base_url'] input:value(https://api.openai.com/v1)",
        },
        {
            content: "The location is another country",
            trigger:
                ".o_field_widget[name='location'] input.o_select_menu_toggler:value('Servicio en otro país')",
        },
        {
            content: "The waiting time is 60 seconds",
            trigger: ".o_field_widget[name='timeout'] input:value(60)",
        },
        {
            content: "The kind's own fields are shown",
            trigger:
                ".o_form_view label:contains('Formato de respuesta pedido'), .o_form_view label:contains('Campo para el máximo de tokens')",
        },
        {
            content: "Use the address of the business's service",
            trigger: ".o_field_widget[name='base_url'] input",
            run: "edit https://api.ejemplo.test/v1",
        },
        {
            content: "Name the model",
            trigger: ".o_field_widget[name='model_name'] input",
            run: "edit modelo-prueba",
        },
        {
            content: "Type the key",
            trigger: ".o_field_widget[name='api_key_input'] input",
            run: `edit ${KEY}`,
        },
        {
            content: "Open the token fields",
            trigger:
                ".o_field_widget[name='openai_token_field'] .o_select_menu_toggler",
            run: "click",
        },
        {
            content: "Pick the older max_tokens",
            trigger: ".o_select_menu_menu .o_select_menu_item:contains('max_tokens')",
            run: "click",
        },
        {
            content: "Test the connection (the form is saved first)",
            trigger: "button[name='action_test_connection']",
            run: "click",
        },
        {
            content: "The notification says the model is available",
            trigger:
                ".o_notification:contains('Conexión correcta; el modelo modelo-prueba está disponible.')",
        },
        {
            content: "The record is saved",
            trigger: ".o_form_view .o_breadcrumb:contains('Servicio en la nube')",
        },
        {
            content: "The key is not shown back anywhere on the page",
            trigger: ".o_form_view:contains('Hay una clave guardada.')",
            run() {
                const inputs = [...document.querySelectorAll("input, textarea")];
                if (
                    document.body.innerText.includes(KEY) ||
                    inputs.some((input) => input.value.includes(KEY))
                ) {
                    throw new Error("The saved key is shown back on the form.");
                }
            },
        },
    ],
});
