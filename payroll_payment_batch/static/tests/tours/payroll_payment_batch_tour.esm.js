/* Spec specs/payroll_payment_batch.md, acceptance test 41 (R11, R29, R33, R39), in
 * four sessions: the payroll manager pays the March run by bank and confirms the
 * order; Aprobadora reviews the changed accounts and approves; the manager
 * generates the file; Tesorera marks it uploaded. Then the screens of R23-R26:
 * cancelling after the file, resolving a held amount, generating again and marking
 * a payment rejected. Every label is checked in Spanish. */
import {registry} from "@web/core/registry";

const tours = registry.category("web_tour.tours");

tours.add("payroll_payment_batch_pay_tour", {
    steps: () => [
        {
            content: "The run offers Pagar por banco",
            trigger: '.o_form_view button:contains("Pagar por banco")',
            run: "click",
        },
        {
            content: "Choose the payment method",
            trigger: '.modal .o_field_widget[name="payment_method_line_id"] input',
            run: "edit Transferencia",
        },
        {
            content: "Pick Transferencia",
            trigger: '.o-autocomplete--dropdown-item:contains("Transferencia")',
            run: "click",
        },
        {
            content: "The execution date label is in Spanish",
            trigger: '.modal label:contains("Fecha de ejecución")',
        },
        {
            content: "Pay by bank",
            trigger: '.modal button[name="action_pay"]:contains("Pagar por banco")',
            run: "click",
        },
        {
            content: "Three payslips were added",
            trigger: '.modal .o_field_widget[name="result_added"]:contains("3")',
        },
        {
            content: "Open the order",
            trigger:
                '.modal button[name="action_open_order"]:contains("Abrir la orden")',
            run: "click",
        },
        {
            content: "Confirm the order",
            trigger:
                'body:not(:has(.modal)) button[name="draft2open"]:contains("Confirmar")',
            run: "click",
        },
        {
            content: "It waits for approval",
            trigger:
                '.o_field_widget[name="payroll_approval_state"]:contains("Por aprobar")',
        },
    ],
});

tours.add("payroll_payment_batch_approve_tour", {
    steps: () => [
        {
            content: "The menu lists the order",
            trigger: '.o_data_row:contains("Por aprobar") .o_data_cell:first',
            run: "click",
        },
        {
            content: "The total is hidden below five employees",
            trigger:
                '.o_field_widget[name="payroll_total_display"]:contains("Oculto (menos de 5 empleados)")',
        },
        {
            content: "Open the account changes",
            trigger: 'a.nav-link:contains("Cambios de cuenta")',
            run: "click",
        },
        {
            content: "Ana's new account is listed, masked, without amounts",
            trigger:
                '.o_field_widget[name="payroll_change_ids"] .o_data_row:contains("Ana Ficticia Pérez"):contains("Cuenta distinta"):contains("••••0099"):contains("••••0011 (Banco Uno)"):not(:contains("60,000"))',
        },
        {
            content: "Darío's accounts are first-time ones",
            trigger:
                '.o_field_widget[name="payroll_change_ids"] .o_data_row:contains("Darío Muestra Peña"):contains("Primera vez"):contains("••••3445")',
        },
        {
            content: "Approve",
            trigger: 'button[name="action_payroll_open_approval"]:contains("Aprobar")',
            run: "click",
        },
        {
            content: "Tick the review of the account changes",
            trigger:
                '.modal .o_field_widget[name="reviewed"] input, .modal div[name="reviewed"] input',
            run: "click",
        },
        {
            content: "The tick reads in Spanish",
            trigger: '.modal label:contains("Revisé los cambios de cuenta bancaria")',
        },
        {
            content: "Approve in the dialog",
            trigger: '.modal button[name="action_approve"]:contains("Aprobar")',
            run: "click",
        },
        {
            content: "The order is approved",
            trigger:
                'body:not(:has(.modal)) .o_field_widget[name="payroll_approval_state"]:contains("Aprobada")',
        },
    ],
});

tours.add("payroll_payment_batch_generate_tour", {
    steps: () => [
        {
            content: "Generate the file",
            trigger:
                'button[name="action_payroll_generate"]:contains("Generar el archivo")',
            run: "click",
        },
        {
            content: "The order can now be marked uploaded",
            trigger:
                'button[name="generated2uploaded"]:contains("Marcar como cargada")',
        },
    ],
});

tours.add("payroll_payment_batch_upload_tour", {
    steps: () => [
        {
            content: "Tesorera sees the summary without the total",
            trigger:
                '.o_field_widget[name="payroll_total_display"]:contains("Oculto (menos de 5 empleados)")',
        },
        {
            content: "and no lines",
            trigger: '.o_form_view:not(:has(a.nav-link:contains("Líneas")))',
        },
        {
            content: "Mark it uploaded",
            trigger:
                'button[name="generated2uploaded"]:contains("Marcar como cargada")',
            run: "click",
        },
        {
            content: "The button is gone: the order is uploaded",
            trigger: '.o_form_view:not(:has(button[name="generated2uploaded"]))',
        },
    ],
});

tours.add("payroll_payment_batch_cancel_tour", {
    steps: () => [
        {
            content: "Cancel the generated order",
            trigger: 'button[name="action_payroll_cancel"]:contains("Cancelar")',
            run: "click",
        },
        {
            content: "The question is asked in Spanish",
            trigger:
                '.modal label:contains("¿Se envió el archivo o la orden al banco?")',
        },
        {
            content: "Answer No lo sé",
            trigger: '.modal .o_field_widget[name="answer"] label:contains("No lo sé")',
            run: "click",
        },
        {
            content: "Write a note",
            trigger: '.modal .o_field_widget[name="note"] textarea',
            run: "edit Sin confirmación del banco",
        },
        {
            content: "Cancel the order",
            trigger:
                '.modal button[name="action_confirm"]:contains("Cancelar la orden")',
            run: "click",
        },
        {
            content: "Open the held amounts",
            trigger: 'body:not(:has(.modal)) a.nav-link:contains("Montos retenidos")',
            run: "click",
        },
        {
            content: "Release Ana's held amount",
            trigger:
                '.o_field_widget[name="payroll_hold_ids"] .o_data_row:contains("Ana Ficticia Pérez") button[name="action_open_release"]:contains("Liberar")',
            run: "click",
        },
        {
            content: "Give the reason",
            trigger: '.modal .o_field_widget[name="reason"] textarea',
            run: "edit El banco confirma que el lote no se ejecutó, ref. 7781",
        },
        {
            content: "Confirm",
            trigger: '.modal button[name="action_confirm"]',
            run: "click",
        },
        {
            content: "Ana's held amount is released",
            trigger:
                'body:not(:has(.modal)) .o_field_widget[name="payroll_hold_ids"] .o_data_row:contains("Ana Ficticia Pérez"):contains("Liberado")',
        },
    ],
});

tours.add("payroll_payment_batch_regenerate_tour", {
    steps: () => [
        {
            content: "Generate the file again",
            trigger:
                'button[name="action_payroll_generate"]:contains("Generar el archivo")',
            run: "click",
        },
        {
            content: "The earlier file is listed with its answer",
            trigger:
                '.modal .o_field_widget[name="file_ids"] .o_data_row:contains("No se envió")',
        },
        {
            content: "Generate",
            trigger:
                '.modal button[name="action_confirm"]:contains("Generar el archivo")',
            run: "click",
        },
        {
            content: "The order can now be marked uploaded",
            trigger:
                'body:not(:has(.modal)) button[name="generated2uploaded"]:contains("Marcar como cargada")',
        },
    ],
});

tours.add("payroll_payment_batch_reject_tour", {
    steps: () => [
        {
            content: "Open the payments",
            trigger: 'a.nav-link:contains("Pagos")',
            run: "click",
        },
        {
            content: "Mark Ana's payment rejected by the bank",
            trigger:
                '.o_field_widget[name="payment_ids"] .o_data_row:contains("Ana Ficticia Pérez") button[name="action_payroll_open_reject"]',
            run: "click",
        },
        {
            content: "The dialog reads in Spanish",
            trigger: '.modal-title:contains("Pago rechazado por el banco")',
        },
        {
            content: "Give the reason",
            trigger: '.modal .o_field_widget[name="reason"] textarea',
            run: "edit Cuenta cerrada",
        },
        {
            content: "Mark it rejected",
            trigger:
                '.modal button[name="action_confirm"]:contains("Marcar como rechazado")',
            run: "click",
        },
        {
            content: "The payment can no longer be rejected",
            trigger:
                'body:not(:has(.modal)) .o_field_widget[name="payment_ids"] .o_data_row:contains("Ana Ficticia Pérez"):not(:has(button[name="action_payroll_open_reject"]))',
        },
    ],
});
