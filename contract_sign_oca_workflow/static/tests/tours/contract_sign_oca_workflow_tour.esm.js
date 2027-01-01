/* Copyright 2026 open-erp-suite contributors
   License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */

/* Spec specs/sign_oca_workflow.md, acceptance test 69 (R116, R129, R132), back-end
 * part: the responsible opens the contract, presses «Enviar a firmar», finds the
 * customer at step 1 and the company at step 2, sends, lands on the sent request,
 * and finds it on the contract's smart button. */

import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("contract_sign_oca_workflow_send", {
    steps: () => [
        {
            trigger:
                ".o_form_view .o_statusbar_buttons button:contains('Enviar a firmar')",
            run: "click",
        },
        {
            trigger:
                ".modal .o_field_x2many_list .o_data_row:contains('Cliente'):contains('Cliente Ficticio SRL')",
        },
        {
            trigger:
                ".modal .o_field_x2many_list .o_data_row:contains('Empresa'):contains('Ana Prueba')",
        },
        {
            trigger: ".modal-footer button[name='action_send']",
            run: "click",
        },
        {
            trigger:
                ".o_form_view .o_field_widget[name='workflow_ref']:contains('FIRMA-')",
        },
        {
            trigger: ".o_breadcrumb .breadcrumb-item a:contains('Mantenimiento anual')",
            run: "click",
        },
        {
            trigger:
                ".o_form_view .oe_stat_button[name='action_sign_workflow_requests']:contains('1')",
        },
    ],
});
