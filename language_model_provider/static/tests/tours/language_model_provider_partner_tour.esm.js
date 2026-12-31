/* Spec specs/crm_lead_suggestion.md, R33, R34: on a contact, a user who can edit
 * contacts records the contact's consent, withdraws it and excludes the contact. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("language_model_provider_partner_tour", {
    steps: () => [
        {
            content: "Open the Sales & Purchase tab",
            trigger: ".o_notebook a[name='sales_purchases']",
            run: "click",
        },
        {
            content: "The block of language models is there, in Spanish",
            trigger:
                ".o_inner_group:contains('Excluir del procesamiento con modelos de lenguaje')",
        },
        {
            content: "Record consent",
            trigger:
                "button[name='action_language_model_consent_register']:contains('Registrar consentimiento')",
            run: "click",
        },
        {
            content: "The consent date and user are shown",
            trigger:
                ".o_field_widget[name='language_model_consent_user_id']:contains('Gerencia Prueba')",
        },
        {
            content: "The chatter has the note",
            trigger:
                ".o-mail-Message:contains('Consentimiento para modelos de lenguaje registrado por Gerencia Prueba.')",
        },
        {
            content: "Withdraw consent",
            trigger:
                "button[name='action_language_model_consent_withdraw']:contains('Retirar consentimiento')",
            run: "click",
        },
        {
            content: "The chatter has the second note",
            trigger:
                ".o-mail-Message:contains('Consentimiento para modelos de lenguaje retirado por Gerencia Prueba.')",
        },
        {
            content: "Consent can be recorded again",
            trigger: "button[name='action_language_model_consent_register']",
        },
        {
            content: "Exclude the contact",
            trigger: ".o_field_widget[name='language_model_excluded'] input",
            run: "check",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Saved",
            trigger: ".o_form_view:not(:has(.o_form_button_save:visible))",
        },
    ],
});
