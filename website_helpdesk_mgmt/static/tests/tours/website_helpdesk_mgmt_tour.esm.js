// Copyright 2026 open-erp-suite contributors
// License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

import {clickOnSave, registerWebsitePreviewTour} from "@website/js/tours/tour_utils";
import {registry} from "@web/core/registry";

const PUBLIC_TEAM = "Soporte Público";
const INTERNAL_TEAM = "Equipo Interno Ficticio";

// The editor turns the contact form into a ticket form: only the teams open
// to the public form are offered, in the panel and in the page.
registerWebsitePreviewTour(
    "website_helpdesk_mgmt_editor",
    {url: "/contactus", edition: true},
    () => [
        {
            content: "Select the contact form",
            trigger: ":iframe #wrap.o_editable section.s_website_form",
            run: "click",
        },
        {
            trigger: ".o-snippets-menu .o-snippets-tabs [data-name='customize'].active",
        },
        {
            content: "Open the action select",
            trigger:
                ".o-snippets-menu [data-container-title='Form'] [data-label='Action'] .dropdown-toggle",
            run: "click",
        },
        {
            content: "Choose the ticket action",
            trigger:
                ".o_popover [data-action-id='selectAction']:contains('Create a Ticket')",
            run: "click",
        },
        {
            content: "The page form now creates tickets",
            trigger:
                ":iframe section.s_website_form form[data-model_name='helpdesk.ticket']",
        },
        {
            content: "The team select of the page lists the public team only",
            trigger: `:iframe form[data-model_name='helpdesk.ticket'] select[name='team_id']:has(option:contains('${PUBLIC_TEAM}')):not(:has(option:contains('${INTERNAL_TEAM}')))`,
        },
        {
            content: "Open the support team choice of the panel",
            trigger:
                ".o-snippets-menu [data-container-title='Form'] [data-label='Support Team'] .dropdown-toggle",
            run: "click",
        },
        {
            content: "The panel offers the public team and not the internal one",
            trigger: `.o_popover:has(.o-dropdown-item:contains('${PUBLIC_TEAM}')):not(:has(.o-dropdown-item:contains('${INTERNAL_TEAM}')))`,
        },
        {
            content: "Close the choice without picking a team",
            trigger:
                ".o-snippets-menu [data-container-title='Form'] [data-label='Support Team'] .dropdown-toggle",
            run: "click",
        },
        ...clickOnSave(),
        {
            content: "The saved page has the ticket form",
            trigger:
                ":iframe section.s_website_form form[data-model_name='helpdesk.ticket']",
        },
    ]
);

// A visitor who is not signed in sends the ticket form.
registry.category("web_tour.tours").add("website_helpdesk_mgmt_visitor", {
    url: "/contactus",
    steps: () => [
        {
            content: "The page has no internal team",
            trigger: `form[data-model_name='helpdesk.ticket']:not(:has(option:contains('${INTERNAL_TEAM}')))`,
        },
        {
            content: "Name",
            trigger: "input[name='partner_name']",
            run: "edit Ana Ficticia",
        },
        {
            content: "Email",
            trigger: "input[name='partner_email']",
            run: "edit ana.ficticia@example.com",
        },
        {
            content: "Team",
            trigger: "select[name='team_id']",
            run: `selectByLabel ${PUBLIC_TEAM}`,
        },
        {
            content: "Subject",
            trigger: "input[name='name']",
            run: "edit Impresora no imprime",
        },
        {
            content: "Description",
            trigger: "textarea[name='description']",
            run: "edit La impresora de la oficina no imprime.",
        },
        {
            content: "Send",
            trigger: ".s_website_form_send",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The thank-you page is shown",
            trigger: "body:not(:has(.s_website_form_send))",
        },
    ],
});
