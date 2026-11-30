/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * specs/website_storefront.md, acceptance test 55: a visitor on
 * /cotizacion?utm_source=Facebook fills the quote form, ticks the marketing
 * consent and sends it.
 */
import {registry} from "@web/core/registry";

registry.category("web_tour.tours").add("website_crm_lead_capture_quote_tour", {
    steps: () => [
        {
            content: "Refuse optional cookies",
            trigger: "#cookies-consent-essential",
            run: "click",
        },
        {
            content: "The honeypot is in the form, off screen",
            trigger:
                "form[data-model_name='crm.lead'] .o_lead_capture_hp[aria-hidden=true] input[name=website_url_extra][tabindex='-1']",
        },
        {
            content: "Fill in the name",
            trigger: "input[name=contact_name]",
            run: "edit Marta Prueba",
        },
        {
            content: "Fill in the email",
            trigger: "input[name=email_from]",
            run: "edit marta@cliente.test",
        },
        {
            content: "Fill in the subject",
            trigger: "input[name=name]",
            run: "edit Solicitud de cotizacion",
        },
        {
            content: "The consent box is not ticked",
            trigger: ".s_lead_capture_consent input[type=checkbox]:not(:checked)",
        },
        {
            content: "Tick the consent box",
            trigger: ".s_lead_capture_consent input[type=checkbox]",
            run: "click",
        },
        {
            content: "Send the form",
            trigger: ".s_website_form_send",
            run: "click",
        },
        {
            content: "The form was sent",
            trigger: "#s_website_form_result.text-success",
        },
        {
            content: "Nothing was left in the form by the script",
            trigger:
                "form[data-model_name='crm.lead']:not(:has(input.o_lead_capture_runtime))",
            run() {
                // R72: the URL's UTM values were not kept in the browser: no
                // UTM cookie (optional cookies were refused), no storage key.
                const keys = [
                    ...document.cookie.split(";").map((c) => c.split("=")[0]),
                    ...Object.keys(window.localStorage),
                    ...Object.keys(window.sessionStorage),
                ];
                const kept = keys.filter((key) => /utm|lead_capture/i.test(key));
                if (kept.length) {
                    throw new Error(`UTM values kept in the browser: ${kept}`);
                }
            },
        },
    ],
});
