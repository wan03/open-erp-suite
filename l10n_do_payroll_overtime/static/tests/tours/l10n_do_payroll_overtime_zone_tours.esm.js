/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Browser journey F4 of specs/l10n_do_payroll_statutory_pay.md (issue #347), in
 * Spanish: a paid hours sheet read from a browser in another time zone than the
 * company's, with an attendance changed after payment. The Python side
 * (tests/test_tours.py) prepares the data; the browser runs in UTC.
 */
import {registry} from "@web/core/registry";

const OPEN_SHEET = [
    {
        content: "Abrir la hoja pagada de Eva",
        trigger: ".o_list_view .o_data_row td:contains(Eva Turnos Rosario)",
        run: "click",
    },
    {
        /* The Python side checks that the sheet is paid: on a phone the status
         * bar is not shown the same way. */
        content: "La hoja de Eva",
        trigger:
            ".o_form_view .o_field_widget[name=employee_id]:contains(Eva Turnos Rosario)",
    },
];

/* R40, R49: the notice of the time zone, the text times and the change. */
registry.category("web_tour.tours").add("l10n_do_payroll_overtime_zone_tour", {
    steps: () => [
        ...OPEN_SHEET,
        {
            content: "La hoja nombra la zona horaria de la empresa",
            trigger: ".o_field_widget[name=tz_name]:contains(America/Santo_Domingo)",
        },
        {
            content: "El navegador está en otra zona horaria: la hoja lo dice",
            trigger:
                ".o_l10n_do_tz_mismatch:contains(Su navegador está en otra zona horaria)",
        },
        {
            content: "Las horas en texto son las de la empresa",
            trigger:
                ".o_field_widget[name=line_ids] .o_data_row:first [name=start_local]:contains(02/03/2026 08:00)",
        },
        {
            content: "El cambio de la asistencia del miércoles",
            trigger:
                ".o_field_widget[name=correction_warning]:contains(antes 6 horas):contains(ahora 7 horas)",
        },
        {
            content: "Abrir los cambios después del pago",
            trigger:
                ".o_notebook .nav-link[name=corrections]:contains(Cambios después del pago)",
            run: "click",
        },
        {
            content: "El intervalo de antes y el de después",
            trigger:
                ".o_notebook .tab-pane.active .o_data_row:contains(13:00–19:00):contains(13:00–20:00)",
        },
    ],
});

/* R40: with the company on UTC, like the browser, the sheet says nothing of
 * the time zone. */
registry.category("web_tour.tours").add("l10n_do_payroll_overtime_same_zone_tour", {
    steps: () => [
        ...OPEN_SHEET,
        {
            content: "La hoja nombra la zona horaria de la empresa",
            trigger: ".o_field_widget[name=tz_name]:contains(UTC)",
        },
        {
            content: "Las horas en texto, en UTC",
            trigger:
                ".o_field_widget[name=line_ids] .o_data_row:first [name=start_local]:contains(02/03/2026 12:00)",
        },
        {
            content: "Sin aviso de zona horaria",
            trigger: ".o_form_view:not(:has(.o_l10n_do_tz_mismatch))",
        },
    ],
});
