/* Browser journeys of specs/rental_deposit_late_fee.md section F for
 * l10n_do_ecf_rental: the settlement of a deposit invoice older than 30 days
 * (R124, T28 e) and the Dominican sources of the legal settings (R125). */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("l10n_do_ecf_rental_settle_tour", {
    steps: () => [
        {
            content: "The deposit is collected",
            trigger:
                ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='paid']",
        },
        {
            content: "Settle it",
            trigger: ".o_form_view button[name='action_settle']",
            run: "click",
        },
        {
            content: "The wizard warns that the ITBIS is not returned",
            trigger:
                ".modal div[name='l10n_do_ecf_late_message']:contains('more than 30 days'):contains('1,525.42')",
        },
        {
            content: "The difference borne by the company is shown",
            trigger: ".modal div[name='difference_message']:contains('1,525.42')",
        },
        {
            content: "The whole deposit is returned",
            trigger: ".modal div[name='amount_refund']:contains('10,000.00')",
        },
        {
            content: "Settle",
            trigger: ".modal button[name='action_confirm']",
            run: "click",
        },
        {
            content: "The deposit is settled",
            trigger:
                ".o_form_view .o_statusbar_status button.o_arrow_button_current[data-value='settled']",
            // Settling posts, signs and sends the e-CF 34: with every addon
            // installed the call alone took about nine seconds.
            timeout: 30000,
        },
    ],
});

registry.category("web_tour.tours").add("l10n_do_ecf_rental_legal_tour", {
    steps: () => [
        {
            content: "The general sources are shown",
            trigger: ".modal div[name='deposit_help']:contains('IAS 32')",
        },
        {
            content: "The Dominican sources follow them",
            trigger:
                ".modal div[name='deposit_help']:contains('Dominican Republic'):contains('e-CF 34')",
        },
        {
            content: "Late-return charges too",
            trigger:
                ".modal div[name='late_help']:contains('Dominican Republic'):contains('written as exempt')",
        },
        {
            content: "Nothing is chosen by default",
            trigger: ".modal div[name='late']:not(:has(input:checked))",
        },
        {
            content: "Close",
            trigger: ".modal button.btn-secondary:contains('Cancel')",
            run: "click",
        },
        {
            content: "The dialog is closed",
            trigger: "body:not(:has(.modal))",
        },
    ],
});
