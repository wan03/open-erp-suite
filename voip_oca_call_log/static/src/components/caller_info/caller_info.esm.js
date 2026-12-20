/*
    Copyright 2026 open-erp-suite contributors
    License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

    R23, R36: who is calling, shown in the call page of the widget: the
    linked record, the candidates when several contacts match, or "Unknown
    caller" with a way to save the caller as a new contact.
*/
import {Component, useState} from "@odoo/owl";
import {useService} from "@web/core/utils/hooks";

export class CallerInfo extends Component {
    static template = "voip_oca_call_log.CallerInfo";
    static props = {};

    setup() {
        this.voip = useState(useService("voip_oca"));
        this.orm = useService("orm");
        this.action = useService("action");
        this.store = useService("mail.store");
    }
    get call() {
        return this.voip.call || {};
    }
    get record() {
        return this.call.linkedRecord || false;
    }
    get hasPartner() {
        return Boolean(this.call.partner && this.call.partner.id);
    }
    get candidates() {
        if (this.hasPartner) {
            return [];
        }
        if (this.call.candidates && this.call.candidates.length) {
            return this.call.candidates;
        }
        const identification = this.call.identification;
        if (
            identification &&
            !identification.best_partner_id &&
            identification.partners.length > 1
        ) {
            return identification.partners;
        }
        return [];
    }
    get isUnknown() {
        return !this.hasPartner && !this.record && !this.candidates.length;
    }
    applyCallData(data) {
        this.call.update(data);
        if (data.partner) {
            this.voip.partner = this.store["res.partner"].insert({...data.partner});
        }
    }
    async linkRecord(model, id) {
        const data = await this.orm.call("voip.call", "set_linked_record", [
            [this.call.id],
            model,
            id,
        ]);
        this.applyCallData(data);
    }
    async refreshCall() {
        const data = await this.orm.call("voip.call", "format_call", [[this.call.id]]);
        this.applyCallData(data);
    }
    onPickPartner(partner) {
        return this.linkRecord("res.partner", partner.id);
    }
    /**
     * Open a creation dialog whose record becomes the call's linked record
     * when saved (R36).
     *
     * @param {String} model
     * @param {Object} defaults default_* context keys
     */
    openCreateDialog(model, defaults) {
        return this.action.doAction(
            {
                type: "ir.actions.act_window",
                res_model: model,
                views: [[false, "form"]],
                target: "new",
                context: {...defaults, voip_link_call_id: this.call.id},
            },
            {onClose: () => this.refreshCall()}
        );
    }
    onNewContact() {
        return this.openCreateDialog("res.partner", this.call.partnerDefaults || {});
    }
}
