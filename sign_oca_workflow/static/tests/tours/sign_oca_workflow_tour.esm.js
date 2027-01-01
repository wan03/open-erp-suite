/* Copyright 2026 open-erp-suite contributors
   License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */

/* Spec specs/sign_oca_workflow.md, acceptance test 60 (R15-R17), back-end part:
 * the responsible opens the templates, sends "Contrato de servicios" with the
 * client and the company as signers, and lands on the sent request with its
 * reference. The signers' part of the journey runs on their pages. */

import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("sign_oca_workflow_send", {
    steps: () => [
        {
            trigger:
                ".o_kanban_record:contains('Contrato de servicios') button:contains('Enviar')",
            run: "click",
        },
        {
            trigger:
                ".modal .o_field_x2many_list .o_data_row:contains('Cliente') .o_data_cell[name='partner_id']",
            run: "click",
        },
        {
            trigger: ".modal .o_data_row .o_field_widget[name='partner_id'] input",
            run: "edit Cliente Ficticio",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('Cliente Ficticio SRL')",
            run: "click",
        },
        {
            trigger:
                ".modal .o_field_x2many_list .o_data_row:contains('Empresa') .o_data_cell[name='partner_id']",
            run: "click",
        },
        {
            trigger: ".modal .o_data_row .o_field_widget[name='partner_id'] input",
            run: "edit Gerente Ficticio",
        },
        {
            trigger: ".o-autocomplete--dropdown-item:contains('Gerente Ficticio')",
            run: "click",
        },
        {
            trigger: ".modal-footer button[name='generate']",
            run: "click",
        },
        {
            trigger:
                ".o_form_view .o_field_widget[name='workflow_ref']:contains('FIRMA-')",
        },
    ],
});
