/*
    Copyright 2026 open-erp-suite contributors
    License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
*/
import {VoipOCASoftphone} from "@voip_oca/components/softphone/softphone.esm";
import {WrapUp} from "../wrap_up/wrap_up.esm";
import {callFromWidget} from "../../utils/call_helpers.esm";
import {patch} from "@web/core/utils/patch";

Object.assign(VoipOCASoftphone.components, {WrapUp});

patch(VoipOCASoftphone.prototype, {
    /** R6: the footer's call button keeps what the widget shows. */
    onCall() {
        if (this.voip.numpadTab && this.voip.numpad.value) {
            return this.agent.call({number: this.voip.numpad.value});
        }
        if (this.voip.partner) {
            const {partner, activity, call} = this.voip.partnerProps;
            return callFromWidget(this.agent, {
                partner,
                activity,
                call,
                number: (call && call.phoneNumber) || (partner && partner.phone),
            });
        }
        return super.onCall();
    },
});
