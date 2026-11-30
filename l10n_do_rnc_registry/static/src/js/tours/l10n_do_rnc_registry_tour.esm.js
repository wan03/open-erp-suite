/* Spec specs/l10n_do_rnc_registry.md, acceptance test 18: typing a listed RNC
 * on a new partner fills its name and shows its DGII status. */
import {registry} from "@web/core/registry";
import {stepUtils} from "@web_tour/tour_utils";

registry.category("web_tour.tours").add("l10n_do_rnc_registry_partner_tour", {
    url: "/odoo/action-base.action_partner_form/new",
    steps: () => [
        {
            content: "Type the Tax ID",
            trigger: 'div[name="vat"] input',
            run: "edit 199000005 && press Tab",
        },
        {
            content: "The panel shows the status with a green badge",
            trigger: '.o_l10n_do_rnc_panel .badge.text-bg-success:contains("ACTIVO")',
        },
        {
            content: "The panel shows regime, start date and list date",
            trigger:
                '.o_l10n_do_rnc_panel:contains("NORMAL"):contains("15/03/2010"):contains("28/11/2026")',
        },
        {
            content: "The name is filled from the taxpayer list",
            // A textarea, or an input when partner_autocomplete is installed.
            trigger: '.o_field_widget[name="name"]',
            run() {
                const value = this.anchor.querySelector("input, textarea").value;
                if (value !== "ALFA PRUEBA SRL") {
                    throw new Error(`The name is "${value}", not ALFA PRUEBA SRL`);
                }
            },
        },
        ...stepUtils.saveForm(),
    ],
});
