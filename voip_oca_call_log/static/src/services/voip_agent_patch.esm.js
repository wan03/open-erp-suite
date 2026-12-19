/* global SIP */
/*
    Copyright 2026 open-erp-suite contributors
    License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

    Softphone agent of voip_oca, completed for the call log
    (specs/voip_oca_crm.md R3, R5-R7, R13, R18, R24, R26).
*/
import {VoipAgent} from "@voip_oca/services/voip_agent_service.esm";
import {_t} from "@web/core/l10n/translation";
import {patch} from "@web/core/utils/patch";
import {refreshLinkedThread} from "../utils/call_helpers.esm";

/**
 * Values of create_call for an outgoing call.
 *
 * @param {Object} params
 * @returns {Object}
 */
function outgoingCallValues({phoneNumber, partner, record, activityId}) {
    const values = {
        phone_number: phoneNumber,
        type_call: "outgoing",
        state: "calling",
    };
    if (partner && partner.id) {
        values.partner_id = partner.id;
    }
    if (record && record.model && record.id) {
        values.res_model = record.model;
        values.res_id = record.id;
    }
    if (activityId) {
        values.activity_id = activityId;
    }
    return values;
}

patch(VoipAgent.prototype, {
    /**
     * Place a call. The server creates it (with its linked record) and
     * computes the dial string sent in the request URI (R3, R5).
     *
     * @param {Object} params
     * @param {String} [params.number]
     * @param {Object} [params.partner]
     * @param {{model: String, id: Number}} [params.record] linked record
     * @param {Number} [params.activityId]
     */
    async call({number, partner, record, activityId} = {}) {
        const phoneNumber = number || (partner && partner.phone);
        if (!phoneNumber || this.session || this._incomingPending) {
            return;
        }
        this.voip.isOpened = true;
        this.voip.isFolded = false;
        this.voip.wrapUp = false;
        const values = outgoingCallValues({phoneNumber, partner, record, activityId});
        this.playTone("dialtone");
        await this.createCall(values);
        this.voip.inCall = true;
        if (this.voip.mode !== "prod" || !this.agent) {
            return;
        }
        const target =
            this.voip.call.dialString || phoneNumber.replace(/[\s\-.()]/g, "");
        const session = new SIP.Inviter(
            this.agent,
            SIP.UserAgent.makeURI(`sip:${target}@${this.voip.pbx_domain}`)
        );
        this.session = session;
        this.isMuted = false;
        this.isHolded = false;
        session.delegate = {onBye: this._onHanghup.bind(this)};
        session.stateChange.addListener(this._onSessionStateChange.bind(this));
        session
            .invite({
                requestDelegate: {
                    onAccept: this._onInviteAccepted.bind(this),
                    onReject: this._onInviteRejected.bind(this),
                },
            })
            .catch((error) => {
                this.notification.add(
                    _t("The call could not be placed: %(error)s", {
                        error: error.message,
                    }),
                    {type: "danger"}
                );
            });
    },
    /**
     * R24 (works around U1): while a call is in progress, a new INVITE is
     * answered busy and logged as missed; nothing else changes. R26: the SIP
     * Call-ID goes with the call so that other tabs get the same call.
     *
     * @param {Object} invitation
     */
    async onInvite(invitation) {
        if (this.session || this._incomingPending) {
            invitation.reject({statusCode: 486});
            await this.orm.call("voip.call", "create_call", [
                {
                    pbx_id: this.voip.pbx_id,
                    phone_number: invitation.remoteIdentity.uri.user,
                    type_call: "incoming",
                    state: "missed",
                    sip_call_id:
                        (invitation.request && invitation.request.callId) || false,
                },
            ]);
            return;
        }
        // R18: a new incoming call closes an open wrap-up panel.
        this.voip.wrapUp = false;
        this._incomingPending = invitation;
        try {
            await super.onInvite(invitation);
        } finally {
            this._incomingPending = false;
        }
    },
    async createCall(values) {
        const pending = this._incomingPending;
        const options =
            values.type_call === "incoming" && pending && pending.request
                ? {...values, sip_call_id: pending.request.callId}
                : values;
        await super.createCall(options);
        if (!this.voip.call.partner) {
            // Do not show the contact of a previous call.
            this.voip.partner = false;
        }
    },
    /**
     * R13: the far end refused the call; its status code is stored.
     *
     * @param {Object} response
     */
    async _onInviteRejected(response) {
        if (!this.session) {
            return;
        }
        this.stopTone();
        this.session = null;
        const message = (response && response.message) || {};
        this.notification.add(
            _t("The call did not go through: %(code)s %(reason)s", {
                code: message.statusCode || "",
                reason: message.reasonPhrase || "",
            }),
            {type: "warning"}
        );
        await this._finishCall("fail_call", [message.statusCode || 0]);
    },
    /** R13: the caller hung up before the user answered. */
    async _onCancelInvitation() {
        this.stopTone();
        this.session = null;
        await this._finishCall("miss_call");
    },
    async _onHanghup() {
        await super._onHanghup(...arguments);
        this._afterCallEnded();
    },
    async _finishCall(method, args = []) {
        if (!this.voip.call || !this.voip.call.id) {
            this.voip.inCall = false;
            return;
        }
        const data = await this.orm.call("voip.call", method, [
            [this.voip.call.id],
            ...args,
        ]);
        this.voip.call.update(data);
        this.voip.inCall = false;
        this._afterCallEnded();
    },
    /** R18: show the wrap-up panel of the call that just ended. */
    _afterCallEnded() {
        const call = this.voip.call;
        if (!call || !call.wrapUp) {
            return;
        }
        this.voip.wrapUp = {callId: call.id};
        this.voip.isOpened = true;
        this.voip.isFolded = false;
        refreshLinkedThread(this.store, call);
    },
    playTone(tone) {
        this._guardAudio(this.toneAudio);
        return super.playTone(tone);
    },
    setCallAudio() {
        this._guardAudio(this.callAudio);
        return super.setCallAudio(...arguments);
    },
    /**
     * A browser may refuse to play a sound before the user interacted with
     * the page; that must not break the call.
     *
     * @param {HTMLAudioElement} audio
     */
    _guardAudio(audio) {
        if (!audio || !audio.play || audio.voipCallLogGuard) {
            return;
        }
        const play = audio.play.bind(audio);
        audio.play = () => {
            const promise = play();
            if (promise && promise.catch) {
                promise.catch(() => undefined);
            }
            return promise;
        };
        audio.voipCallLogGuard = true;
    },
});
