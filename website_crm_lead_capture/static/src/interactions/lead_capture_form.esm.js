/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * specs/website_storefront.md B.4. At submit time, a lead form also sends:
 * - the path of the page, without its query string (R73);
 * - utm_source, utm_medium and utm_campaign from the page URL (R72). They are
 *   read from the address bar when the form is sent and stored nowhere in the
 *   browser: no cookie, no local storage;
 * - the consent label as the visitor sees it, in their language (R75).
 * The values travel in hidden inputs that exist only while the form is sent.
 */
import {Form} from "@website/snippets/s_website_form/form";
import {patch} from "@web/core/utils/patch";

const RUNTIME_CLASS = "o_lead_capture_runtime";
const URL_UTM = {
    utm_source: "lead_capture_utm_source",
    utm_medium: "lead_capture_utm_medium",
    utm_campaign: "lead_capture_utm_campaign",
};

function normalizeSpace(text) {
    return (text || "").replace(/\s+/g, " ").trim();
}

patch(Form.prototype, {
    async send() {
        if (this.el.dataset.model_name !== "crm.lead") {
            return super.send(...arguments);
        }
        this.leadCaptureAddInputs();
        try {
            return await super.send(...arguments);
        } finally {
            this.leadCaptureRemoveInputs();
        }
    },

    leadCaptureAddInputs() {
        this.leadCaptureRemoveInputs();
        const values = {lead_capture_form_page: window.location.pathname};
        const urlParams = new URLSearchParams(window.location.search);
        for (const [urlName, inputName] of Object.entries(URL_UTM)) {
            const value = urlParams.get(urlName);
            if (value) {
                values[inputName] = value;
            }
        }
        const labelEl = this.el.querySelector(
            ".s_lead_capture_consent .s_lead_capture_consent_label"
        );
        if (labelEl) {
            values.lead_capture_consent_text = normalizeSpace(labelEl.textContent);
        }
        for (const [name, value] of Object.entries(values)) {
            const inputEl = document.createElement("input");
            inputEl.type = "hidden";
            inputEl.name = name;
            inputEl.value = value;
            inputEl.classList.add(RUNTIME_CLASS);
            this.el.appendChild(inputEl);
        }
    },

    leadCaptureRemoveInputs() {
        for (const inputEl of this.el.querySelectorAll(`input.${RUNTIME_CLASS}`)) {
            inputEl.remove();
        }
    },
});
