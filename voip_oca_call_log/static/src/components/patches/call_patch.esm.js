/*
    Copyright 2026 open-erp-suite contributors
    License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

    The call page of the widget (and incoming pop-up, R23). Its email and
    activity buttons act on the call's linked record (R8, U2).
*/
import {Call} from "@voip_oca/components/call/call.esm";
import {CallerInfo} from "../caller_info/caller_info.esm";
import {patch} from "@web/core/utils/patch";

Object.assign(Call.components, {CallerInfo});
if (!Call.props) {
    // The call page takes no props; saying so avoids Owl's dev-mode warning.
    Call.props = {};
}

patch(Call.prototype, {
    get model() {
        const record = this.voip.call && this.voip.call.linkedRecord;
        return record ? record.model : "res.partner";
    },
    get resId() {
        const record = this.voip.call && this.voip.call.linkedRecord;
        return record ? record.id : this.voip.partner && this.voip.partner.id;
    },
    onEmailClick() {
        const partnerId = this.voip.partner && this.voip.partner.id;
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "mail.compose.message",
            views: [[false, "form"]],
            target: "new",
            context: {
                default_model: this.model,
                default_res_ids: this.resId ? [this.resId] : false,
                default_partner_ids: partnerId ? [partnerId] : [],
                default_composition_mode: "comment",
            },
        });
    },
});
