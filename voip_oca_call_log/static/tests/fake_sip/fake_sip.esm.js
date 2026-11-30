/*
    Copyright 2026 open-erp-suite contributors
    License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

    Fake SIP agent (specs/voip_oca_crm.md, Integrations, "Test doubles").

    A stand-in for the part of the SIP.js 0.21 API that voip_oca and
    voip_oca_call_log call: UserAgent (start, reconnect, makeURI), Registerer
    (register, stateChange), Inviter (invite, cancel, bye, refer), SessionState
    and incoming Invitations (accept, reject, remoteIdentity.uri.user). It
    never opens a socket. `fakeSip` holds the test controls: answer, reject
    with a status code, hang up from the far side, deliver an incoming INVITE,
    cancel it; and records every request URI the softphone dialled.
*/
import {assets} from "@web/core/assets";
import {patch} from "@web/core/utils/patch";

/** Test controls and what the fake recorded; see the methods below. */
export const fakeSip = {
    markBody: false,
    userAgent: null,
    dialled: [],
    outgoing: [],
    invitations: [],
    log: [],
};

export const SessionState = {
    Initial: "Initial",
    Establishing: "Establishing",
    Established: "Established",
    Terminating: "Terminating",
    Terminated: "Terminated",
};

class Emitter {
    constructor() {
        this.listeners = [];
    }
    addListener(listener) {
        this.listeners.push(listener);
    }
    removeListener(listener) {
        this.listeners = this.listeners.filter((item) => item !== listener);
    }
    emit(value) {
        for (const listener of [...this.listeners]) {
            listener(value);
        }
    }
}

class FakeURI {
    constructor(text) {
        const match = /^sips?:([^@]*)@(.*)$/.exec(text);
        this.text = text;
        this.user = match ? match[1] : text;
        this.host = match ? match[2] : "";
    }
    toString() {
        return this.text;
    }
}

let sequence = 0;

function fakeDescriptionHandler() {
    return {
        remoteMediaStream: {},
        peerConnection: {getReceivers: () => []},
        enableReceiverTracks() {
            // No media in tests.
        },
        enableSenderTracks() {
            // No media in tests.
        },
        sendDtmf(key) {
            fakeSip.log.push(["dtmf", key]);
        },
    };
}

class FakeSession {
    constructor(userAgent) {
        this.userAgent = userAgent;
        this.state = SessionState.Initial;
        this.stateChange = new Emitter();
        this.delegate = undefined;
        this.sessionDescriptionHandler = fakeDescriptionHandler();
    }
    setState(state) {
        if (this.state === state) {
            return;
        }
        this.state = state;
        this.stateChange.emit(state);
    }
    bye() {
        fakeSip.log.push(["bye"]);
        this.setState(SessionState.Terminated);
        return Promise.resolve();
    }
    refer(uri, options = {}) {
        fakeSip.log.push(["refer", String(uri)]);
        options.requestDelegate?.onAccept?.({});
        return Promise.resolve();
    }
}

class Inviter extends FakeSession {
    constructor(userAgent, uri) {
        super(userAgent);
        sequence += 1;
        this.remoteIdentity = {uri};
        this.request = {callId: `fake-out-${sequence}@pbx.example.test`};
        this.requestDelegate = {};
        fakeSip.dialled.push(String(uri));
        fakeSip.outgoing.push(this);
    }
    invite(options = {}) {
        if (this.state === SessionState.Initial) {
            this.requestDelegate = options.requestDelegate || {};
            this.setState(SessionState.Establishing);
        } else {
            fakeSip.log.push(["re-invite"]);
        }
        return Promise.resolve();
    }
    cancel() {
        fakeSip.log.push(["cancel"]);
        this.setState(SessionState.Terminated);
        return Promise.resolve();
    }
}

class Invitation extends FakeSession {
    constructor(userAgent, number, callId) {
        super(userAgent);
        this.remoteIdentity = {uri: new FakeURI(`sip:${number}@pbx.example.test`)};
        this.request = {callId};
        this.rejectedWith = null;
        this.accepted = false;
    }
    accept() {
        this.accepted = true;
        this.setState(SessionState.Establishing);
        this.setState(SessionState.Established);
        return Promise.resolve();
    }
    reject(options = {}) {
        // SIP.js answers 480 when no status code is given.
        this.rejectedWith = options.statusCode || 480;
        this.setState(SessionState.Terminated);
        return Promise.resolve();
    }
}

class UserAgent {
    constructor(configuration = {}) {
        this.configuration = configuration;
        this.delegate = configuration.delegate || {};
        fakeSip.userAgent = this;
    }
    static makeURI(text) {
        return new FakeURI(text);
    }
    start() {
        this.started = true;
        if (fakeSip.markBody) {
            // Lets tours wait until the softphone is connected.
            document.body.classList.add("o_voip_fake_sip_started");
        }
        return Promise.resolve();
    }
    reconnect() {
        return Promise.resolve();
    }
    stop() {
        this.started = false;
        return Promise.resolve();
    }
}

class Registerer {
    constructor(userAgent) {
        this.userAgent = userAgent;
        this.stateChange = new Emitter();
        this.state = "Initial";
    }
    register() {
        this.state = "Registered";
        this.stateChange.emit(this.state);
        return Promise.resolve();
    }
}

export const FakeSIP = {
    version: "0.21.2 (fake)",
    UserAgent,
    Registerer,
    Inviter,
    SessionState,
};

Object.assign(fakeSip, {
    reset() {
        this.userAgent = null;
        this.dialled = [];
        this.outgoing = [];
        this.invitations = [];
        this.log = [];
    },
    /** The far end answers the last outgoing call. */
    answer(inviter = this.outgoing.at(-1)) {
        inviter.setState(SessionState.Established);
        inviter.requestDelegate.onAccept?.({message: {statusCode: 200}});
    },
    /** The far end refuses the last outgoing call with a final response. */
    reject(statusCode, reasonPhrase = "Busy Here", inviter = this.outgoing.at(-1)) {
        inviter.requestDelegate.onReject?.({message: {statusCode, reasonPhrase}});
        inviter.setState(SessionState.Terminated);
    },
    /** The far end hangs up an established call. */
    hangUp(session = this.outgoing.at(-1)) {
        session.delegate?.onBye?.({});
        session.setState(SessionState.Terminated);
    },
    /** An incoming INVITE from `number`. */
    deliverInvite(number, callId = false) {
        sequence += 1;
        const invitation = new Invitation(
            this.userAgent,
            number,
            callId || `fake-in-${sequence}@pbx.example.test`
        );
        this.invitations.push(invitation);
        this.userAgent.delegate.onInvite(invitation);
        return invitation;
    },
    /** The caller gives up before the user answers. */
    cancelInvite(invitation = this.invitations.at(-1)) {
        invitation.delegate?.onCancel?.({});
        invitation.setState(SessionState.Terminated);
    },
});

/**
 * Serve the fake instead of voip_oca's SIP.js bundle.
 *
 * @param {Function} [patcher] how to patch (hoot's patchWithCleanup in unit
 *     tests, @web's patch in tours)
 */
export function installFakeSip(patcher = patch) {
    fakeSip.reset();
    patcher(assets, {
        loadBundle(name) {
            if (name === "voip_oca.agent_assets") {
                window.SIP = FakeSIP;
                return Promise.resolve();
            }
            return super.loadBundle(...arguments);
        },
    });
}
