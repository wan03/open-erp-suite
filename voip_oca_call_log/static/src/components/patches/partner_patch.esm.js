/*
    Copyright 2026 open-erp-suite contributors
    License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

    The widget's detail page of a contact, an activity or a recent call.
    R6, R7: calls started from it keep their record. R8 (works around U2):
    "open document", "send email" and "schedule activity" act on the
    activity's record, and the email goes to its main contact.
*/
import {Partner} from "@voip_oca/components/partner/partner.esm";
import {callFromWidget} from "../../utils/call_helpers.esm";
import {patch} from "@web/core/utils/patch";

patch(Partner.prototype, {
    get resId() {
        const activity = this.props.activity;
        if (activity && activity.id) {
            return activity.res_id;
        }
        return this.props.partner.id;
    },
    onEmailClick() {
        const partnerId = this.props.partner && this.props.partner.id;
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
    onCall() {
        return callFromWidget(this.agent, {
            partner: this.props.partner,
            activity: this.props.activity,
            call: this.props.call,
            number: this.phoneNumber,
        });
    },
});
