/* Spec specs/payment_crypto_treasury.md, Tour C (R52, R54, R62, R64): Ana
 * Admin creates an exchange account with the simulator, runs "Verificar
 * permisos", creates a rule and turns off dry run; a change request appears;
 * Beto Admin logs in and approves it. Spanish labels are checked. */
import {registry} from "@web/core/registry";

const tours = registry.category("web_tour.tours");

function pick(field, text) {
    return [
        {
            content: `Type in ${field}`,
            trigger: `.o_form_view div[name='${field}'] input`,
            run: `edit ${text}`,
        },
        {
            content: `Choose ${text}`,
            trigger: `.o-autocomplete--dropdown-item:contains('${text}')`,
            run: "click",
        },
    ];
}

tours.add("account_crypto_conversion_account_tour", {
    steps: () => [
        {
            content: "Name the exchange account",
            trigger: ".o_form_view div[name='name'] input",
            run: "edit Simulador Tour",
        },
        {
            content: "The connector is the simulator",
            trigger:
                ".o_form_view div[name='connector'] input:value('Simulador (sin exchange)')",
        },
        {
            content: "Open the limits",
            trigger: ".o_notebook a.nav-link:contains('Límites')",
            run: "click",
        },
        {
            content: "Maximum per conversion",
            trigger: ".o_form_view div[name='limit_max_conversion'] input",
            run: "edit 50000",
        },
        {
            content: "Maximum per day",
            trigger: ".o_form_view div[name='limit_max_day'] input",
            run: "edit 80000",
        },
        {
            content: "Minimum per conversion",
            trigger: ".o_form_view div[name='limit_min_conversion'] input",
            run: "edit 100",
        },
        {
            content: "Maximum price deviation",
            trigger: ".o_form_view div[name='max_deviation_pct'] input",
            run: "edit 1",
        },
        {
            content: "Quote validity",
            trigger: ".o_form_view div[name='quote_validity'] input",
            run: "edit 30",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "Check the key's permissions",
            trigger:
                "button[name='action_check_access']:contains('Verificar permisos')",
            run: "click",
        },
        {
            content: "Open the access check",
            trigger: ".o_notebook a.nav-link:contains('Verificación de permisos')",
            run: "click",
        },
        {
            content: "The check passed",
            trigger: ".o_form_view div[name='access_passed'] input:checked",
        },
    ],
});

tours.add("account_crypto_conversion_rule_tour", {
    steps: () => [
        ...pick("coin_id", "BTC"),
        ...pick("exchange_account_id", "Simulador Tour"),
        {
            content: "Sell into money",
            trigger: ".o_form_view div[name='target_kind']:contains('Dinero')",
        },
        ...pick("target_currency_id", "USD"),
        {
            content: "The trigger offers the spec's options",
            trigger:
                ".o_form_view div[name='trigger']:contains('Al recibir'):contains('Al superar un monto'):contains('Programada')",
        },
        {
            content: "Convert on receipt",
            trigger:
                ".o_form_view div[name='trigger'] input[data-value='on_receipt']:checked",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "The activation waits for a second person",
            trigger:
                "button[name='action_open_change_requests']:contains('Solicitudes pendientes')",
        },
    ],
});

tours.add("account_crypto_conversion_dry_run_tour", {
    steps: () => [
        {
            content: "Turn off dry run",
            trigger: ".o_form_view div[name='dry_run'] input",
            run: "click",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "A change request appears",
            trigger:
                ".o_crypto_pending_request:contains('espera la aprobación de otro administrador')",
        },
        {
            content: "The account is still in dry run",
            trigger: ".o_form_view div[name='dry_run'] input:checked",
        },
    ],
});

tours.add("account_crypto_conversion_approve_tour", {
    steps: () => [
        {
            content: "Open the request to leave dry run",
            trigger: ".o_data_row:contains('Simulación') td.o_data_cell",
            run: "click",
        },
        {
            content: "Approve",
            trigger: "button[name='action_approve']:contains('Aprobar')",
            run: "click",
        },
        {
            content: "The request is approved",
            trigger:
                ".o_form_view:not(:has(button[name='action_approve'])) div[name='approver_id']:contains('Beto Admin')",
        },
    ],
});

/* Issue #292, point 1: the exchange refused the key; the account is back in
 * dry run and says why. A passed access check lifts the stop but leaves dry
 * run on; turning it off waits for a second administrator. */
tours.add("account_crypto_conversion_key_refused_tour", {
    steps: () => [
        {
            content: "The form says the exchange refused the key, and why",
            trigger:
                ".o_crypto_key_refused:contains('El exchange rechazó la clave'):contains('Rechazo de ejemplo')",
        },
        {
            content: "The account is back in dry run",
            trigger: ".o_form_view div[name='dry_run'] input:checked",
        },
        {
            content: "Check the key's permissions",
            trigger:
                "button[name='action_check_access']:contains('Verificar permisos')",
            run: "click",
        },
        {
            content: "The check passed: the refusal is lifted",
            trigger: ".o_form_view:not(:has(.o_crypto_key_refused))",
        },
        {
            content: "The account is still in dry run",
            trigger: ".o_form_view div[name='dry_run'] input:checked",
        },
        {
            content: "A person turns off dry run",
            trigger: ".o_form_view div[name='dry_run'] input",
            run: "click",
        },
        {
            content: "Save",
            trigger: ".o_form_button_save",
            run: "click",
        },
        {
            content: "The change waits for a second administrator",
            trigger:
                ".o_crypto_pending_request:contains('espera la aprobación de otro administrador')",
        },
    ],
});

/* Issue #292, point 2: the exchange refused an order; the rule holds its
 * queue and says why; a person retries. */
tours.add("account_crypto_conversion_retry_tour", {
    steps: () => [
        {
            content: "The rule says the queue is held, and why",
            trigger:
                ".o_crypto_rule_status:contains('no se vuelve a enviar'):contains('Rechazo de ejemplo')",
        },
        {
            content: "The refused conversion is shown",
            trigger: ".o_form_view div[name='refused_conversion_id']:contains('CNV/')",
        },
        {
            content: "Only Retry is offered, not Run now",
            trigger:
                ".o_form_view:not(:has(button[name='action_run_now'])) button[name='action_retry']:contains('Reintentar')",
            run: "click",
        },
        {
            content: "The queue is no longer held; the rule ran again",
            trigger:
                ".o_form_view:not(:has(button[name='action_retry'])) .o_crypto_rule_status:contains('Nada que convertir')",
        },
    ],
});
