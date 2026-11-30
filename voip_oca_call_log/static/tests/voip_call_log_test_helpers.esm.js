/*
    Copyright 2026 open-erp-suite contributors
    License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

    Mock server models and helpers for the unit tests of voip_oca_call_log.
    The mock server answers the RPCs of specs/voip_oca_crm.md ("RPC surface
    used by the widget") the simple way; the real rules are tested in Python.
*/
import {fakeSip, installFakeSip} from "./fake_sip/fake_sip.esm";
import {fields, models, patchWithCleanup} from "@web/../tests/web_test_helpers";
import {VoipAgent} from "@voip_oca/services/voip_agent_service.esm";
import {VoipOcaCall} from "@voip_oca/../tests/mock_server/mock_models/voip_call.esm";
import {mailModels} from "@mail/../tests/mail_test_helpers";
import {session} from "@web/session";
import {voipModels} from "@voip_oca/../tests/voip_test_helpers.esm";

/** A stand-in for crm.lead: calls may be linked to any model. */
export class CrmLead extends models.Model {
    _name = "crm.lead";

    name = fields.Char();
    phone = fields.Char();
    partner_id = fields.Many2one({relation: "res.partner"});
}

/** Voip_oca's mock answers for the first partner when called by RPC. */
export class ResPartner extends voipModels.ResPartner {
    format_partner(ids) {
        const [partner] = Array.isArray(ids) ? this.browse(ids) : this;
        if (!partner) {
            // Like the server for an empty recordset.
            return {id: false, type: "partner", display_name: false, name: false};
        }
        return {
            id: partner.id,
            type: "partner",
            display_name: partner.display_name || partner.name,
            email: partner.email,
            phone: partner.phone,
            name: partner.name,
        };
    }
}

const FINAL = ["terminated", "rejected", "missed", "aborted"];

export const OUTCOMES = [
    ["answered", "Talked"],
    ["no_answer", "No answer"],
    ["busy", "Busy"],
    ["voicemail", "Left a voicemail"],
    ["wrong_number", "Wrong number"],
    ["failed", "Could not connect"],
    ["missed", "Missed"],
];

export class VoipCall extends VoipOcaCall {
    _name = "voip.call";

    res_model = fields.Char();
    res_id = fields.Integer();
    record_name = fields.Char();
    dial_string = fields.Char();
    outcome = fields.Selection({selection: OUTCOMES});
    note = fields.Text();
    activity_id = fields.Many2one({relation: "mail.activity"});
    sip_status_code = fields.Integer();
    sip_call_id = fields.Char();

    _callData(id) {
        const [call] = this.browse(id);
        const data = this.browse(id).format_call();
        Object.assign(data, {
            phoneDisplay: call.phone_number,
            dialString: call.dial_string || false,
            outcome: call.outcome || false,
            note: call.note || "",
            durationDisplay: "0:00",
            linkedRecord: call.res_model
                ? {model: call.res_model, id: call.res_id, name: call.record_name}
                : false,
            activityId: call.activity_id || false,
            candidates: [],
            partnerDefaults: {default_phone: call.phone_number},
        });
        if (FINAL.includes(call.state)) {
            data.wrapUp = {
                outcome: call.outcome,
                outcomes: OUTCOMES,
                activityActive: Boolean(call.activity_id),
                followupAllowed: Boolean(call.res_model),
                followupDate: "2026-12-03",
                followupSummary: "Follow-up call",
            };
        }
        return data;
    }
    _recordName(model, id) {
        try {
            const [record] = this.env[model].browse(id);
            return record ? record.display_name || record.name : "";
        } catch {
            return "";
        }
    }
    _identify(number) {
        const digits = (number || "").replace(/\D/g, "").slice(-10);
        const partners = this.env["res.partner"]
            .search_read([["phone", "!=", false]], ["id", "name", "phone"])
            .filter((p) => p.phone.replace(/\D/g, "").slice(-10) === digits);
        return {
            partners: partners.map((p) => ({...p, display_name: p.name, company: ""})),
            leads: [],
            best_partner_id: partners.length === 1 ? partners[0].id : false,
        };
    }
    get_recent_calls() {
        // The server's format_call (voip_oca_call_log) carries the linked record.
        return this.search([["user_id", "=", this.env.user.id]]).map((id) =>
            this._callData(id)
        );
    }
    create_call(values) {
        const vals = {...values};
        vals.user_id = this.env.user.id;
        const identification = this._identify(vals.phone_number);
        if (vals.activity_id) {
            const [activity] = this.env["mail.activity"].browse(vals.activity_id);
            vals.res_model = activity.res_model;
            vals.res_id = activity.res_id;
            vals.activity_name = activity.summary;
        }
        if (!vals.res_model && identification.best_partner_id) {
            vals.partner_id = identification.best_partner_id;
            vals.res_model = "res.partner";
            vals.res_id = identification.best_partner_id;
        }
        if (vals.res_model && !vals.record_name) {
            vals.record_name = this._recordName(vals.res_model, vals.res_id);
        }
        if (vals.type_call !== "incoming") {
            // A dial string the client could not guess, as the server's is.
            const digits = (vals.phone_number || "").replace(/\D/g, "");
            vals.dial_string = digits.length === 10 ? `1${digits}` : digits;
        }
        if (FINAL.includes(vals.state)) {
            vals.outcome = "missed";
        }
        const id = this.create(vals);
        return {...this._callData(id), identification};
    }
    _finish(ids, state, outcome, extra = {}) {
        this.write(ids, {state, outcome, ...extra});
        return this._callData(ids[0]);
    }
    accept_call(ids) {
        this.write(ids, {state: "ongoing", start_date: "2026-12-01 10:00:00"});
        return this._callData(ids[0]);
    }
    terminate_call(ids) {
        const [call] = this.browse(ids[0]);
        if (call.state === "ongoing") {
            return this._finish(ids, "terminated", "answered");
        }
        if (call.type_call === "incoming") {
            return this._finish(ids, "rejected", "missed");
        }
        return this._finish(ids, "aborted", "no_answer");
    }
    reject_call(ids) {
        return this._finish(ids, "rejected", "missed");
    }
    miss_call(ids) {
        return this._finish(ids, "missed", "missed");
    }
    fail_call(ids, code) {
        return this._finish(ids, "rejected", code === 486 ? "busy" : "failed", {
            sip_status_code: code,
        });
    }
    save_wrap_up(ids, outcome, note) {
        this.write(ids, {outcome, note});
        return this._callData(ids[0]);
    }
    set_linked_record(ids, resModel, resId) {
        const values = {
            res_model: resModel,
            res_id: resId,
            record_name: this._recordName(resModel, resId),
        };
        if (resModel === "res.partner") {
            values.partner_id = resId;
        }
        this.write(ids, values);
        return this._callData(ids[0]);
    }
}

export const voipCallLogModels = {
    ...mailModels,
    ...voipModels,
    ResPartner,
    VoipOcaCall: VoipCall,
    CrmLead,
};

/**
 * Session of a user whose softphone is configured and connects to the fake
 * SIP agent; tones and call audio are recorded instead of played.
 *
 * @returns {{tones: string[]}}
 */
export function setupConnectedSoftphone() {
    patchWithCleanup(session, {
        ...session,
        voip: {
            pbx_id: 1,
            pbx: "Test PBX",
            pbx_domain: "pbx.example.test",
            pbx_ws: "wss://pbx.example.test:8089/ws",
            mode: "prod",
            pbx_username: "201",
            pbx_password: "test-only",
            tones: {dialtone: "dialtone", calltone: "calltone", ringbacktone: "ring"},
        },
    });
    installFakeSip(patchWithCleanup);
    const tones = [];
    patchWithCleanup(VoipAgent.prototype, {
        get hasRtcSupport() {
            return true;
        },
        playTone(tone) {
            tones.push(tone);
        },
        stopTone() {
            tones.push("stop");
        },
        setCallAudio() {
            // No media in tests.
        },
    });
    return {tones};
}

export {fakeSip};
