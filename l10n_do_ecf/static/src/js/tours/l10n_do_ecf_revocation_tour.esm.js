/* Spec specs/l10n_do_ecf_revocation.md, TV1 and RV19 as a user journey: a system
 * administrator downloads a revocation list at once and reads its entries. */
import {registry} from "@web/core/registry";

const ISSUING_ROW = '.o_data_row:contains("Test Issuing CA")';

registry.category("web_tour.tours").add("l10n_do_ecf_revocation_tour", {
    steps: () => [
        {
            content: "The issuing CA's list has not been downloaded yet",
            trigger:
                `${ISSUING_ROW} .o_field_widget[name="state"]:contains("Not downloaded")`,
        },
        {
            content: "Download it now",
            trigger: `${ISSUING_ROW} button[name="action_download_now"]`,
            run: "click",
        },
        {
            content: "The list is current",
            trigger: `${ISSUING_ROW} .o_field_widget[name="state"]:contains("Current")`,
        },
        {
            content: "Open the list",
            trigger: `${ISSUING_ROW} .o_data_cell[name="signer_subject"]`,
            run: "click",
        },
        {
            content: "The revoked certificate is listed",
            trigger: '.o_field_widget[name="entry_ids"] .o_data_row:contains("1002")',
        },
        {
            content: "The CRL number is shown",
            trigger: '.o_field_widget[name="crl_number"]:contains("10")',
        },
    ],
});
