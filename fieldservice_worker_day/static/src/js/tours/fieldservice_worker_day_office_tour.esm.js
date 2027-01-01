/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Spec specs/fieldservice_worksheet.md, tour 59 (R25, R95; journey "why is it
 * not complete"): the dispatcher opens OS-0101, with Q1 answered only and the
 * technician's phone having reported two unsent changes. The box «Pendiente
 * para completar» lists the two missing answers, the missing signature and the
 * line about the phone; «Completar» shows an error with the three blockers. */
import {registry} from "@web/core/registry";

const BOX = ".o_fsm_pending_box";

registry.category("web_tour.tours").add("fieldservice_worker_day_office_tour", {
    steps: () => [
        {
            content: "The box lists the missing pressure",
            trigger: `${BOX}:contains('Falta responder: Presión de refrigerante')`,
        },
        {
            content: "The box lists the missing filter state",
            trigger: `${BOX}:contains('Falta responder: Estado del filtro')`,
        },
        {
            content: "The box lists the missing signature",
            trigger: `${BOX}:contains('Falta la firma del cliente.')`,
        },
        {
            content: "The box says what the phone has not sent",
            trigger: `${BOX}:contains('Teléfono de Ana Rosario: 2 cambios sin enviar desde las 07:42 (última conexión 08:00).')`,
        },
        {
            content: "The answered question is not listed",
            trigger: `${BOX}:not(:contains('¿El equipo enciende?'))`,
        },
        {
            content: "Complete the order",
            trigger: ".o_form_view button[name='action_complete']",
            run: "click",
        },
        {
            content: "The error lists the three blockers",
            trigger:
                ".modal:contains('No se puede completar OS-0101:'):contains('- Falta responder: Presión de refrigerante'):contains('- Falta responder: Estado del filtro'):contains('- Falta la firma del cliente.')",
        },
        {
            content: "The phone line is not a blocker",
            trigger: ".modal:not(:contains('Teléfono de Ana Rosario'))",
        },
        {
            content: "Close the error",
            trigger: ".modal .modal-footer .btn-primary",
            run: "click",
        },
        {
            content: "The order is still open",
            trigger: ".o_form_view button[name='action_complete']",
        },
    ],
});

/* The end of the journey through both halves (issue #335; R63, R67, R72,
 * R102): after the technician's day on the phone, the dispatcher opens
 * OS-0101 and sees the answers, the time, the materials and the signature. */
function openTab(label) {
    return {
        content: `Tab «${label}»`,
        trigger: `.o_notebook a.nav-link:contains('${label}')`,
        run: "click",
    };
}

function row(text) {
    return `.o_notebook .tab-pane.active .o_data_row:contains('${text}')`;
}

registry.category("web_tour.tours").add("fieldservice_worker_day_office_sees_the_day", {
    steps: () => [
        openTab("Hoja de trabajo"),
        {
            content: "Q1 answered «Sí»",
            trigger: `${row("¿El equipo enciende?")}:contains('Sí')`,
        },
        {
            content: "Q2 answered 245.5",
            trigger: `${row("Presión de refrigerante")}:contains('245.5')`,
        },
        {
            content: "Q3 answered «Dañado»",
            trigger: `${row("Estado del filtro")}:contains('Dañado')`,
        },
        {
            content: "Q4 holds the photo from the phone",
            trigger: `${row("Foto del filtro dañado")}:contains('foto.jpg')`,
        },
        openTab("Tiempo del técnico"),
        {
            content: "The technician's time, logged",
            trigger: `${row("Ana Rosario")}:contains('Registrado')`,
        },
        openTab("Materiales usados"),
        {
            content: "The material used",
            trigger: `${row("Filtro de aire 20x25")}:contains('Ana Rosario')`,
        },
        openTab("Firmas en sitio"),
        {
            content: "The customer's signature, valid",
            trigger: `${row("Pedro Almonte")}:contains('Válida')`,
        },
    ],
});
