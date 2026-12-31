/* Spec specs/crm_lead_suggestion.md, section F.4: the page "Suggestions" on an
 * opportunity. The texts of the model are plain text: never rendered as HTML
 * (R135), and nothing reaches a customer until a person presses send (R152). */
import {registry} from "@web/core/registry";

const PAGE = ".o_notebook a[name='lead_suggestion']";
const EDITOR = ".modal .o_field_widget[name='body'] .odoo-editor-editable";
const FIELDS = [
    ".o_field_widget[name='suggestion_next_step']",
    ".o_field_widget[name='suggestion_summary']",
    ".o_field_widget[name='suggestion_reply']",
];

function fail(message) {
    throw new Error(message);
}

/* Any alert, confirm or prompt fails the tour (R135). */
function watchDialogs() {
    return {
        content: "Fail on any browser dialog",
        trigger: ".o_form_view",
        run() {
            for (const name of ["alert", "confirm", "prompt"]) {
                window[name] = () => fail(`window.${name} was called`);
            }
        },
    };
}

function openPage() {
    return [
        watchDialogs(),
        {
            content: "Open the page of suggestions",
            trigger: PAGE,
            run: "click",
        },
    ];
}

function useReply() {
    return [
        {
            content: "Use the draft in a reply",
            trigger: "button[name='action_suggestion_use_reply']",
            run: "click",
        },
        {
            content: "The composer opens with the customer as recipient",
            trigger:
                ".modal .o_field_widget[name='partner_ids'] .o_tag:contains('Carla Ficticia')",
        },
    ];
}

function composerHasText(text) {
    return {
        content: "The composer's editor shows the draft as text",
        trigger: `${EDITOR}:contains(${JSON.stringify(text)})`,
        run() {
            const editor = this.anchor;
            if (editor.querySelector("b, a, script, img")) {
                fail("The composer's editor has markup from the draft");
            }
        },
    };
}

registry.category("web_tour.tours").add("crm_lead_suggestion_safety_tour", {
    steps: () => [
        ...openPage(),
        {
            content: "The next step shows the markup as text",
            trigger: `${FIELDS[0]} textarea`,
            run() {
                const value = this.anchor.value;
                if (!value.includes("<script>alert('x')</script>")) {
                    fail(`The next step does not show the text: ${value}`);
                }
            },
        },
        {
            content: "No element was made from the suggestion's text",
            trigger: ".o_notebook .tab-pane.active",
            run() {
                const page = this.anchor;
                for (const selector of FIELDS) {
                    const field = page.querySelector(selector);
                    if (!field) {
                        fail(`Field missing: ${selector}`);
                    }
                    if (field.querySelector("script, img, b")) {
                        fail(`Markup rendered in ${selector}`);
                    }
                }
                if (document.querySelector(".o_notebook script")) {
                    fail("A script element is on the page");
                }
                for (const link of document.querySelectorAll("a[href]")) {
                    if (link.getAttribute("href").includes("pagos.ejemplo.test")) {
                        fail("A link to the address of the answer was made");
                    }
                }
            },
        },
    ],
});

registry.category("web_tour.tours").add("crm_lead_suggestion_reply_tour", {
    steps: () => [
        ...openPage(),
        ...useReply(),
        composerHasText("Pague aquí: https://pagos.ejemplo.test/pagar <b>ya</b>"),
        {
            content: "Discard the composer",
            trigger: ".modal .modal-footer button.btn-secondary[special='cancel']",
            run: "click",
        },
        {
            content: "The composer is closed and nothing was posted",
            trigger: "body:not(:has(.modal))",
            run() {
                for (const message of document.querySelectorAll(".o-mail-Message")) {
                    if (message.textContent.includes("pagos.ejemplo.test")) {
                        fail("A message was posted without pressing send");
                    }
                }
            },
        },
        ...useReply(),
        composerHasText("Pague aquí: https://pagos.ejemplo.test/pagar <b>ya</b>"),
        {
            content: "Send",
            trigger: ".modal .modal-footer button[name='action_send_mail']",
            run: "click",
        },
        {
            content: "The message is in the chatter, as text",
            trigger:
                ".o-mail-Message:contains('Pague aquí: https://pagos.ejemplo.test/pagar <b>ya</b>')",
        },
    ],
});

registry.category("web_tour.tours").add("crm_lead_suggestion_edit_tour", {
    steps: () => [
        ...openPage(),
        {
            content: "Generate suggestions",
            trigger: "button[name='action_suggestion_generate']",
            run: "click",
        },
        {
            content: "The suggestion is shown, unmasked",
            trigger: `${FIELDS[2]} textarea`,
            run() {
                const expected =
                    "Hola Carla Ficticia, gracias por su mensaje. " +
                    "¿Le parece bien una llamada el lunes?";
                if (this.anchor.value !== expected) {
                    fail(`Unexpected draft: ${this.anchor.value}`);
                }
            },
        },
        {
            content: "Edit the draft reply",
            trigger: `${FIELDS[2]} textarea`,
            run: "edit Hola Carla, la llamo el lunes.",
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
        ...useReply(),
        composerHasText("Hola Carla, la llamo el lunes."),
        {
            content: "Discard the composer",
            trigger: ".modal .modal-footer button.btn-secondary[special='cancel']",
            run: "click",
        },
        {
            content: "Closed",
            trigger: "body:not(:has(.modal))",
        },
    ],
});

registry.category("web_tour.tours").add("crm_lead_suggestion_not_useful_tour", {
    steps: () => [
        ...openPage(),
        {
            content: "Not useful",
            trigger:
                "button[name='action_suggestion_not_useful']:contains('No es útil')",
            run: "click",
        },
        {
            content: "Choose the reason",
            trigger:
                ".modal .o_field_widget[name='reason'] label:contains('Tono o estilo inadecuado')",
            run: "click",
        },
        {
            content: "Write a note",
            trigger: ".modal .o_field_widget[name='note'] textarea",
            run: "edit Muy formal",
        },
        {
            content: "Save",
            trigger: ".modal button[name='action_save']:contains('Guardar')",
            run: "click",
        },
        {
            content: "The dialog is closed",
            trigger: "body:not(:has(.modal))",
        },
    ],
});

registry.category("web_tour.tours").add("crm_lead_suggestion_useful_tour", {
    steps: () => [
        ...openPage(),
        {
            content: "Useful",
            trigger: "button[name='action_suggestion_useful']:contains('Útil')",
            run: "click",
        },
        {
            content: "The rating is saved",
            trigger: ".o_notification:contains('Valoración guardada.')",
        },
    ],
});

function labelsTour(labels) {
    return () => [
        ...openPage(),
        ...labels.map((label) => ({
            content: `"${label}" is shown`,
            trigger: `.o_notebook .tab-pane.active:contains(${JSON.stringify(label)})`,
        })),
    ];
}

registry.category("web_tour.tours").add("crm_lead_suggestion_labels_es_tour", {
    steps: labelsTour([
        "Próximo paso",
        "Resumen de la conversación",
        "Borrador de respuesta",
        "Generar sugerencias",
        "Ver qué se enviará",
        "No es útil",
        "Usar en una respuesta",
        "Crear actividad",
    ]),
});

registry.category("web_tour.tours").add("crm_lead_suggestion_labels_en_tour", {
    steps: labelsTour([
        "Next step",
        "Summary of the conversation",
        "Draft reply",
        "Generate suggestions",
        "Preview what will be sent",
        "Not useful",
        "Use in a reply",
        "Create activity",
    ]),
});
