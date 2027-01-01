/* Copyright 2026 open-erp-suite contributors
   License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */

/* Spec specs/sign_oca_workflow.md, acceptance test 63 (R116, R122, R125, R128),
 * back-end part: the salesperson opens the quotation, presses «Enviar a firmar»,
 * finds the customer proposed as signer, sends, lands on the sent request, and
 * finds the request on the quotation's smart button. */

import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("sale_sign_oca_workflow_send", {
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
            trigger: ".modal .o_field_widget[name='expiry_date']",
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
            trigger: ".o_breadcrumb .breadcrumb-item a:contains('S0')",
            run: "click",
        },
        {
            trigger:
                ".o_form_view .oe_stat_button[name='action_sign_workflow_requests']:contains('1')",
        },
        {
            trigger: ".o_form_view .o_notebook .nav-link[name='other_information']",
            run: "click",
        },
        {
            trigger:
                ".o_form_view .o_field_widget[name='sign_workflow_status']:contains('FIRMA-')",
        },
    ],
});
