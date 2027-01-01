/* Copyright 2026 open-erp-suite contributors
   License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */

import {markup, useState} from "@odoo/owl";
import {SignOcaPdfPortal} from "@sign_oca/components/sign_oca_pdf_portal/sign_oca_pdf_portal.esm";
import {patch} from "@web/core/utils/patch";

/*
 * The workflow panels of the signer page (specs/sign_oca_workflow.md R33, R39,
 * R43, R61, R101): identity line, consent, one-time code and refusing. Every text
 * comes from the server, in the signers' language; the server checks each step
 * again (R35, R44, R51), this side only guides the signer.
 */
patch(SignOcaPdfPortal.prototype, {
    setup() {
        super.setup(...arguments);
        this.wf = useState({
            workflow: null,
            ticked: false,
            code: "",
            reason: "",
            refusing: false,
            busy: false,
            error: "",
            message: "",
            done: false,
        });
    },
    async willStart() {
        await super.willStart(...arguments);
        const workflow = this.info && this.info.workflow;
        this.wf.workflow = workflow && typeof workflow === "object" ? workflow : null;
    },
    get workflowConsentHtml() {
        const workflow = this.wf.workflow;
        return markup((workflow && workflow.consent.html) || "");
    },
    get workflowReady() {
        const workflow = this.wf.workflow;
        if (!workflow) {
            return true;
        }
        if (!workflow.can_act || this.wf.done || !workflow.consent.accepted) {
            return false;
        }
        return !workflow.code.required || workflow.code.verified;
    },
    get workflowLocked() {
        return Boolean(this.wf.workflow) && !this.workflowReady;
    },
    checkToSign() {
        super.checkToSign(...arguments);
        if (this.wf && this.wf.workflow && !this.workflowReady) {
            $(this.signOcaFooter.el).hide();
            $("#sign_oca_button").prop("disabled", true);
        }
    },
    _workflowUrl(step) {
        return `/sign_oca_workflow/${step}/${this.signer_id}/${this.access_token}`;
    },
    async _workflowCall(step, params) {
        this.wf.busy = true;
        this.wf.error = "";
        this.wf.message = "";
        try {
            const result =
                (await this.rpc(this._workflowUrl(step), params || {})) || {};
            if (result.error) {
                this.wf.error = result.error;
            } else if (result.message) {
                this.wf.message = result.message;
            }
            return result;
        } finally {
            this.wf.busy = false;
        }
    },
    async onWorkflowAccept() {
        const result = await this._workflowCall("consent");
        if (result.ok) {
            this.wf.workflow.consent.accepted = true;
            this.checkToSign();
        }
    },
    async onWorkflowSendCode() {
        await this._workflowCall("code/send");
    },
    async onWorkflowVerify() {
        const result = await this._workflowCall("code/verify", {code: this.wf.code});
        this.wf.code = "";
        if (result.ok) {
            this.wf.workflow.code.verified = true;
            this.checkToSign();
        }
    },
    async onWorkflowRefuse() {
        const result = await this._workflowCall("refuse", {reason: this.wf.reason});
        if (result.ok) {
            this.wf.done = true;
            this.wf.refusing = false;
            this.checkToSign();
        }
    },
    async _onClickSign(ev) {
        if (!this.wf.workflow) {
            return super._onClickSign(...arguments);
        }
        ev.target.disabled = true;
        this.wf.error = "";
        const position = await this.getLocation();
        const result = await this.rpc(
            "/sign_oca/sign/" + this.signer_id + "/" + this.access_token,
            {
                items: this.info.items,
                latitude: position && position.coords && position.coords.latitude,
                longitude: position && position.coords && position.coords.longitude,
            }
        );
        if (result && result.error) {
            // R51: the reason the signature was refused, instead of a reload.
            this.wf.error = result.error;
            ev.target.disabled = false;
            return;
        }
        if (result && result.type === "ir.actions.act_url") {
            window.location = result.url;
        } else {
            window.location.reload();
        }
    },
});
