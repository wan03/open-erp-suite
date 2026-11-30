/* Spec specs/l10n_do_ecf_receiver.md, acceptance tests 13, 24 and 25 as one user
 * journey: open "Received e-CF", open the bill, see the review banner, mark it as
 * reviewed, approve commercially and see the approval states. */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("l10n_do_ecf_receiver_tour", {
    url: "/odoo/action-l10n_do_ecf_receiver.action_l10n_do_ecf_received",
    steps: () => [
        {
            content: "Open the received e-CF",
            trigger: '.o_data_row td[name="encf"]:contains("E310000000101")',
            run: "click",
        },
        {
            content: "Open its bill",
            trigger: 'button[name="action_open_bill"]',
            run: "click",
        },
        {
            content: "The bill shows why it needs review",
            trigger: '.alert-warning:contains("This bill needs review")',
        },
        {
            content: "Mark the bill as reviewed",
            trigger: 'button[name="action_l10n_do_ecf_rcv_mark_reviewed"]',
            run: "click",
        },
        {
            content: "The review banner is gone",
            trigger:
                'body:not(:has(.alert-warning:contains("This bill needs review")))',
        },
        {
            content: "Approve commercially",
            trigger: 'button[name="action_l10n_do_ecf_rcv_approve"]',
            run: "click",
        },
        {
            content: "The decision was delivered to the supplier and to DGII",
            trigger:
                '.alert-info:contains("Approved"):contains("Delivered"):contains("Registered")',
        },
    ],
});
