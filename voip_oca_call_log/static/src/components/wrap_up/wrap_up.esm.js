/*
    Copyright 2026 open-erp-suite contributors
    License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

    R18: the wrap-up panel shown when a call ends.
*/
import {Component, useState} from "@odoo/owl";
import {refreshLinkedThread} from "../../utils/call_helpers.esm";
import {useService} from "@web/core/utils/hooks";

export class WrapUp extends Component {
    static template = "voip_oca_call_log.WrapUp";
    static props = {};

    setup() {
        this.voip = useState(useService("voip_oca"));
        this.orm = useService("orm");
        this.store = useService("mail.store");
        const call = this.voip.call;
        const wrap = call.wrapUp || {};
        this.state = useState({
            outcome: wrap.outcome || call.outcome || "",
            note: call.note || "",
            markDone: Boolean(wrap.activityActive && wrap.outcome === "answered"),
            followup: false,
            followupDate: wrap.followupDate || "",
            followupSummary: wrap.followupSummary || "",
            saving: false,
        });
    }
    get call() {
        return this.voip.call;
    }
    get wrap() {
        return this.call.wrapUp || {};
    }
    async onSave() {
        if (this.state.saving) {
            return;
        }
        this.state.saving = true;
        const followup = this.state.followup && this.wrap.followupAllowed;
        try {
            const data = await this.orm.call("voip.call", "save_wrap_up", [
                [this.call.id],
                this.state.outcome,
                this.state.note,
                Boolean(this.wrap.activityActive && this.state.markDone),
                followup ? this.state.followupDate : false,
                followup ? this.state.followupSummary : false,
            ]);
            this.call.update(data);
            this.voip.wrapUp = false;
            refreshLinkedThread(this.store, this.call);
        } finally {
            this.state.saving = false;
        }
    }
    onSkip() {
        this.voip.wrapUp = false;
    }
}
