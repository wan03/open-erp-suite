/* Copyright 2026 open-erp-suite contributors
   License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */

import {onWillUnmount} from "@odoo/owl";
import {SignOcaPdfPortal} from "@sign_oca/components/sign_oca_pdf_portal/sign_oca_pdf_portal.esm";
import {patch} from "@web/core/utils/patch";

/*
 * The WhatsApp part of the code panel (specs/sign_oca_workflow.md R140, R141):
 * the delivery status as Meta reports it, checked again every few seconds while
 * the code is pending, and the offer to get the code by e-mail when WhatsApp
 * failed. Every text comes from the server; the server checks every step again.
 */
const POLL_EVERY = 3000;
const POLL_TIMES = 200;

patch(SignOcaPdfPortal.prototype, {
    setup() {
        super.setup(...arguments);
        this._wfPolls = 0;
        this._wfTimer = null;
        onWillUnmount(() => this._workflowStopPolling());
    },
    async willStart() {
        await super.willStart(...arguments);
        this._workflowWatchWhatsapp();
    },
    get workflowWhatsapp() {
        const workflow = this.wf && this.wf.workflow;
        return (workflow && workflow.code && workflow.code.whatsapp) || null;
    },
    async _workflowCall(step, params) {
        const result = await super._workflowCall(...arguments);
        if (result && "whatsapp" in result && this.wf.workflow) {
            this.wf.workflow.code.whatsapp = result.whatsapp;
            if (result.code_intro) {
                this.wf.workflow.code.intro = result.code_intro;
            }
            this._workflowWatchWhatsapp();
        }
        return result;
    },
    _workflowStopPolling() {
        if (this._wfTimer) {
            clearTimeout(this._wfTimer);
            this._wfTimer = null;
        }
    },
    _workflowWatchWhatsapp() {
        this._workflowStopPolling();
        const whatsapp = this.workflowWhatsapp;
        if (!whatsapp || whatsapp.final || this._wfPolls >= POLL_TIMES) {
            return;
        }
        this._wfTimer = setTimeout(() => this._workflowPollWhatsapp(), POLL_EVERY);
    },
    async _workflowPollWhatsapp() {
        this._wfTimer = null;
        const workflow = this.wf.workflow;
        if (!workflow || workflow.code.verified || this.wf.done) {
            return;
        }
        this._wfPolls++;
        let result = null;
        try {
            result = await this.rpc(this._workflowUrl("code/status"), {});
        } catch {
            result = null;
        }
        if (result && result.whatsapp !== undefined) {
            const before = this.workflowWhatsapp;
            workflow.code.whatsapp = result.whatsapp;
            if (
                result.whatsapp &&
                result.whatsapp.failed &&
                !(before && before.failed)
            ) {
                // R140: Meta reported the failure after the code was sent.
                this.wf.message = "";
                this.wf.error = result.whatsapp.error;
            }
        }
        this._workflowWatchWhatsapp();
    },
    async onWorkflowEmailFallback() {
        await this._workflowCall("code/email");
    },
});
