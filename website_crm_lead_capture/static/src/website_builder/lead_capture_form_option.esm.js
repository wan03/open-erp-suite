/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * specs/website_storefront.md B.4, R70 and R74: options of a form whose
 * action is "Create an Opportunity". Their values are saved in the form as
 * hidden fields, which the server signs (R70).
 */
import "@website_crm/js/website_crm_editor";
import {BuilderAction} from "@html_builder/core/builder_action";
import {Plugin} from "@html_editor/plugin";
import {_t} from "@web/core/l10n/translation";
import {generateHTMLId} from "@html_builder/utils/utils_css";
import {registry} from "@web/core/registry";

const CONSENT_LIST = "lead_capture_consent_list";
const CONSENT_BLOCK = "s_lead_capture_consent";
const CONSENT_LABEL = "s_lead_capture_consent_label";

const createLead = registry.category("website.form_editor_actions").get("create_lead");
createLead.fields = [
    ...(createLead.fields || []).filter(
        (field) =>
            !["tag_ids", "source_id", "campaign_id", CONSENT_LIST].includes(field.name)
    ),
    {
        name: "tag_ids",
        type: "lead_capture_tags",
        relation: "crm.tag",
        string: _t("Lead tags"),
    },
    {
        name: "source_id",
        type: "many2one",
        relation: "utm.source",
        string: _t("Lead source"),
    },
    {
        name: "campaign_id",
        type: "many2one",
        relation: "utm.campaign",
        string: _t("Lead campaign"),
    },
    {
        name: CONSENT_LIST,
        type: "lead_capture_consent",
        relation: "mailing.list",
        string: _t("Ask for marketing consent"),
    },
];

export class LeadCaptureTagsAction extends BuilderAction {
    static id = "leadCaptureTags";
    static dependencies = ["websiteFormOption"];
    getValue({editingElement: el}) {
        return el.dataset.leadCaptureTags || "[]";
    }
    apply({editingElement: el, value}) {
        const tags = JSON.parse(value || "[]").map((tag) => ({
            id: tag.id,
            display_name: tag.display_name,
            name: tag.name || tag.display_name,
        }));
        if (tags.length) {
            el.dataset.leadCaptureTags = JSON.stringify(tags);
        } else {
            delete el.dataset.leadCaptureTags;
        }
        this.dependencies.websiteFormOption.addHiddenField(
            el,
            tags.map((tag) => tag.id).join(","),
            "tag_ids"
        );
    }
}

export class LeadCaptureConsentAction extends BuilderAction {
    static id = "leadCaptureConsent";
    getValue({editingElement: el}) {
        const value = el.querySelector(
            `.${CONSENT_BLOCK} input[name="${CONSENT_LIST}"]`
        )?.value;
        return value ? JSON.stringify({id: parseInt(value, 10)}) : "";
    }
    isApplied({editingElement, value}) {
        const current = this.getValue({editingElement});
        if (!current || !value) {
            return current === (value || "");
        }
        return JSON.parse(current).id === JSON.parse(value).id;
    }
    apply({editingElement: el, value}) {
        const listId = value && JSON.parse(value).id;
        if (!listId) {
            this.clean({editingElement: el});
            return;
        }
        let blockEl = el.querySelector(`.${CONSENT_BLOCK}`);
        if (!blockEl) {
            blockEl = this.renderConsentBlock();
            el.querySelector(
                ".s_website_form_submit, .s_website_form_recaptcha"
            ).insertAdjacentElement("beforebegin", blockEl);
        }
        // A plain hidden input in the block, not a form builder field: the
        // editor would try to whitelist it as a field of crm.lead on save.
        let listEl = blockEl.querySelector(`input[name="${CONSENT_LIST}"]`);
        if (!listEl) {
            listEl = document.createElement("input");
            listEl.type = "hidden";
            listEl.name = CONSENT_LIST;
            blockEl.append(listEl);
        }
        listEl.value = String(listId);
    }
    clean({editingElement: el}) {
        for (const blockEl of el.querySelectorAll(`.${CONSENT_BLOCK}`)) {
            blockEl.remove();
        }
    }
    /**
     * R74: a checkbox that is not required and never pre-ticked, with an
     * editable label.
     * @returns {HTMLElement}
     */
    renderConsentBlock() {
        const inputId = generateHTMLId();
        const blockEl = document.createElement("div");
        blockEl.className = `mb-3 col-12 ${CONSENT_BLOCK}`;
        blockEl.dataset.name = "Marketing consent";
        const checkEl = document.createElement("div");
        checkEl.className = "form-check";
        const inputEl = document.createElement("input");
        inputEl.type = "checkbox";
        inputEl.className = "form-check-input";
        inputEl.id = inputId;
        inputEl.name = "lead_capture_consent";
        inputEl.value = "1";
        const labelEl = document.createElement("label");
        labelEl.className = `form-check-label ${CONSENT_LABEL}`;
        labelEl.htmlFor = inputId;
        labelEl.textContent = _t(
            "Send me news and offers by email. I can unsubscribe at any time."
        );
        checkEl.append(inputEl, labelEl);
        blockEl.append(checkEl);
        return blockEl;
    }
}

class LeadCaptureFormOptionPlugin extends Plugin {
    static id = "leadCaptureFormOption";
    resources = {
        builder_actions: {
            LeadCaptureTagsAction,
            LeadCaptureConsentAction,
        },
        // R78: the honeypot is added when a form is rendered, like
        // Community's form signature; it is not saved with the page.
        clean_for_save_handlers: ({root}) => {
            for (const honeypotEl of root.querySelectorAll(".o_lead_capture_hp")) {
                honeypotEl.remove();
            }
        },
    };
}

registry
    .category("website-plugins")
    .add(LeadCaptureFormOptionPlugin.id, LeadCaptureFormOptionPlugin);
