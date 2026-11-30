/*
    Copyright 2026 open-erp-suite contributors
    License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

    R34: the caller's open leads in the pop-up; clicking one opens it and
    links the call to it. R36: "Create a lead" for an unknown caller.
*/
import {CallerInfo} from "@voip_oca_call_log/components/caller_info/caller_info.esm";
import {patch} from "@web/core/utils/patch";

patch(CallerInfo.prototype, {
    get leads() {
        const identification = this.call.identification;
        return (identification && identification.leads) || [];
    },
    get isUnknown() {
        return super.isUnknown && !this.leads.length;
    },
    async onOpenLead(lead) {
        await this.linkRecord("crm.lead", lead.id);
        await this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "crm.lead",
            res_id: lead.id,
            views: [[false, "form"]],
            target: "current",
        });
    },
    onNewLead() {
        return this.openCreateDialog("crm.lead", this.call.leadDefaults || {});
    },
});
