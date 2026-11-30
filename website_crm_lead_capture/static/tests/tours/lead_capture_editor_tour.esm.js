/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * specs/website_storefront.md R70 and R74: a website designer sets the lead
 * tags, the lead source and the marketing consent list of an opportunity form
 * in the website editor, and saves.
 */
import {clickOnSave, registerWebsitePreviewTour} from "@website/js/tours/tour_utils";

function pickOption(label, recordName) {
    return [
        {
            content: `Open the "${label}" option`,
            trigger: `.o-snippets-menu [data-container-title='Form'] [data-label='${label}'] .dropdown-toggle`,
            run: "click",
        },
        {
            content: `Search "${recordName}"`,
            trigger: ".o_popover input",
            run: `edit ${recordName}`,
        },
        {
            content: `Pick "${recordName}"`,
            trigger: `.o_popover .o-dropdown-item:contains(${recordName})`,
            run: "click",
        },
    ];
}

registerWebsitePreviewTour(
    "website_crm_lead_capture_editor_tour",
    {
        url: "/cotizacion",
        edition: true,
    },
    () => [
        {
            content: "Select the quote form",
            trigger: ":iframe #wrap.o_editable section.s_website_form",
            run: "click",
        },
        {
            trigger: ".o-snippets-menu .o-snippets-tabs [data-name='customize'].active",
        },
        ...pickOption("Lead tags", "Web: quote"),
        {
            content: "The tag is saved in the form as a hidden field",
            trigger:
                ":iframe form[data-model_name='crm.lead'] input[name=tag_ids]:not(:visible)",
        },
        {
            content: "Close the tag picker, which stays open for more tags",
            trigger: ".o-hb-selectMany2X-dropdown input",
            run: "press Escape",
        },
        {
            content: "The tag picker is closed",
            trigger: "body:not(:has(.o-hb-selectMany2X-dropdown))",
        },
        ...pickOption("Lead source", "Formulario web"),
        {
            content: "The source is saved in the form as a hidden field",
            trigger:
                ":iframe form[data-model_name='crm.lead'] input[name=source_id]:not(:visible)",
        },
        ...pickOption("Ask for marketing consent", "Clientes web"),
        {
            content: "The consent box is added to the form",
            trigger:
                ":iframe form[data-model_name='crm.lead'] .s_lead_capture_consent input[type=checkbox]",
        },
        ...clickOnSave(),
        {
            content: "The page is saved with the consent box",
            trigger: ":iframe form[data-model_name='crm.lead'] .s_lead_capture_consent",
        },
    ]
);
