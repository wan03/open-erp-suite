/**
 * The day screen's controller: it keeps every input on the phone first (spec
 * R80), queues the changes (R82), sends them (R83-R88, see sync.js), downloads
 * the day (R92) and gives the screen what to show (R93, R94 and the messages
 * of R81, R89, R90, R97). The OWL components only read `state` and call the
 * actions below.
 */

import {reactive} from "@odoo/owl";
import {_t} from "@web/core/l10n/translation";
import {sprintf} from "@web/core/utils/strings";

import {
    buildDay,
    canonicalJson,
    formatDate,
    formatTime,
    linePhotos,
    plural,
    runningInterval,
    signatureSummary,
    validateAnswer,
} from "./model.esm";
import {
    DeviceStore,
    deleteDeviceStore,
    deviceStoreName,
    otherUsersPending,
} from "./store.esm";
import {Sender} from "./sync.esm";
import {Transport, TransportError} from "./transport.esm";

export const PAGE_PATH = "/mi-dia";
export const TYPING_DELAY = 300;
export const SEND_DELAY = 1000;
export const PERIODIC_SEND = 30_000;
export const SNAPSHOT_EVERY = 5 * 60_000;
export const STORE_RETRY = 5000;
export const LOW_SPACE_MB = 50;
export const MAX_PHOTO_BYTES = 3 * 1024 * 1024;
export const MAX_CORRUPT_RESENDS = 3;
export const NOTES_MAX = 5000;
const LAST_IDENTITY_KEY = "fsm_day:last_identity";
const POSITION_OPTIONS = {enableHighAccuracy: false, timeout: 10000, maximumAge: 60000};
/** Kinds that cancel a queued completion of their order (R78). */
const CANCELS_COMPLETION = new Set([
    "answer",
    "photo",
    "photo_remove",
    "material_add",
    "material_remove",
    "notes",
    "timer_start",
    "timer_stop",
    "signature",
]);

function fmt(template, values) {
    return sprintf(String(template), values);
}

function isoSeconds(ms) {
    return new Date(ms).toISOString().replace(/\.\d{3}Z$/, "Z");
}

export function isFieldFocused(doc = globalThis.document) {
    const element = doc?.activeElement;
    if (!element || element === doc.body) {
        return false;
    }
    return Boolean(
        element.matches?.(
            "input, textarea, select, [contenteditable=''], [contenteditable='true']"
        )
    );
}

/** R99: activates a waiting new version only when nothing can be lost. */
export class UpdateWatcher {
    constructor(controller) {
        this.ctl = controller;
        this.registration = null;
        this.activated = false;
    }

    tryActivate() {
        const waiting = this.registration?.waiting;
        // With no active worker this is the phone's first one: it takes over
        // by itself, and nothing is reloaded.
        if (!waiting || !this.registration.active || this.activated) {
            return false;
        }
        const ctl = this.ctl;
        if (
            ctl.data.outbox.length ||
            Object.keys(ctl.typing).length ||
            ctl.keepQueue.length
        ) {
            return false;
        }
        if (isFieldFocused()) {
            return false;
        }
        this.activated = true;
        waiting.postMessage({type: "FSM_DAY_ACTIVATE"});
        return true;
    }
}

export class DayController {
    /**
     * @param {Object} params
     * @param {Object} params.platform browser APIs (platform.js, or a test one)
     * @param {Object} params.boot what the page shell carries (app version)
     */
    constructor({platform, boot = {}}) {
        this.platform = platform;
        this.appVersion = boot.app_version || "";
        this.transport = new Transport(platform, {getCsrfToken: () => this.csrfToken});
        this.sender = new Sender(this);
        this.updates = new UpdateWatcher(this);
        this.tracked = new Set();
        this.typing = {};
        this.typingTimer = null;
        this.keepQueue = [];
        this.keepBusy = false;
        this.keepWaiting = false;
        this.timers = [];
        this.listeners = [];
        this.stopped = false;
        this.store = null;
        this.storeName = "";
        this.deviceId = "";
        this.csrfToken = "";
        this.data = {
            snapshot: null,
            products: [],
            outbox: [],
            applied: [],
            drafts: {},
            rejected: [],
            acknowledged: [],
            signatureSeqs: {},
            locationNoticeSeen: false,
        };
        this.state = reactive({
            phase: "loading",
            gateMessage: "",
            day: null,
            pendingCount: 0,
            sending: false,
            offline: false,
            storeError: false,
            sessionExpired: false,
            otherUserPending: 0,
            lowSpaceMb: null,
            rejected: [],
            saving: {},
            lineErrors: {},
            materialError: "",
            signatureError: "",
            locationNotice: false,
            confirm: null,
            tz: "UTC",
            settings: {},
            snapshotTime: null,
            revision: 0,
        });
        this._noticeWaiters = [];
        this._keepWaitSignals = [];
        this.userWaits = 0;
        this.photoUrls = new Map();
    }

    // ------------------------------------------------------------------
    // Life cycle
    // ------------------------------------------------------------------

    _track(promise) {
        const tracked = Promise.resolve(promise).catch((error) => {
            if (!this.stopped) {
                console.error(error);
            }
        });
        this.tracked.add(tracked);
        tracked.finally(() => this.tracked.delete(tracked));
        return promise;
    }

    /**
     * Resolves once the work started so far is done, or is waiting for the
     * device store to accept writes again (R81) or for the user to answer a
     * question on screen. Used by the tests.
     */
    async idle() {
        for (let i = 0; i < 500; i++) {
            for (let j = 0; j < 10; j++) {
                await new Promise((resolve) => queueMicrotask(resolve));
            }
            if (!this.tracked.size || this.keepWaiting || this.userWaits) {
                return;
            }
            await Promise.race([
                Promise.allSettled([...this.tracked]),
                new Promise((resolve) => this._keepWaitSignals.push(resolve)),
            ]);
        }
    }

    /** Waits for an answer of the user (a notice or a question on screen). */
    _waitForUser(register) {
        this.userWaits++;
        for (const signal of this._keepWaitSignals.splice(0)) {
            signal();
        }
        return new Promise((resolve) => {
            let answered = false;
            register((value) => {
                if (!answered) {
                    answered = true;
                    this.userWaits--;
                    resolve(value);
                }
            });
        });
    }

    nowIso() {
        return isoSeconds(this.platform.now());
    }

    async start() {
        return this._track(this._start());
    }

    async _start() {
        let identity = null;
        let online = false;
        try {
            identity = await this.transport.call("/mi-dia/session", {});
            online = true;
            this.platform.setItem?.(
                LAST_IDENTITY_KEY,
                JSON.stringify({db: identity.db, uid: identity.uid})
            );
        } catch (error) {
            if (error instanceof TransportError && error.kind === "session") {
                this.state.sessionExpired = true;
            } else {
                this.state.offline = true;
            }
            try {
                identity = JSON.parse(
                    this.platform.getItem?.(LAST_IDENTITY_KEY) || "null"
                );
            } catch {
                identity = null;
            }
        }
        if (!identity) {
            this.state.phase = "first_offline";
            return;
        }
        this.csrfToken = identity.csrf_token || "";
        this.db = identity.db;
        this.uid = identity.uid;
        this.storeName = deviceStoreName(identity.db, identity.uid);
        await this.keep(async () => {
            this.store ||= await DeviceStore.open(this.platform, this.storeName);
        });
        await this._loadFromStore();
        if (!this.deviceId) {
            const deviceId = this.platform.randomUUID();
            await this.keep(() => this.store.put("meta", deviceId, "device_id"));
            this.deviceId = deviceId;
        }
        try {
            this.state.otherUserPending = await otherUsersPending(
                this.platform,
                identity.db,
                identity.uid
            );
        } catch {
            this.state.otherUserPending = 0;
        }
        await this._releaseStaleLocations();
        this._listen();
        await this.checkSpace();
        await this._askPersistOnce();
        if (online) {
            await this.refreshSnapshot({withProducts: true});
        }
        if (this.state.phase === "loading") {
            this.state.phase = this.data.snapshot ? "ready" : "first_offline";
        }
        this._recompute();
        this._startPeriodic();
        if (this.data.outbox.length) {
            this.sender.schedule(SEND_DELAY);
        }
    }

    async stop() {
        this.flushTyping();
        await this.idle();
        this.stopped = true;
        this.sender.stop();
        if (this.typingTimer) {
            this.platform.clearTimeout(this.typingTimer);
        }
        for (const timer of this.timers) {
            this.platform.clearTimeout(timer.id);
        }
        this.timers = [];
        for (const [target, type, handler] of this.listeners) {
            target.removeEventListener(type, handler);
        }
        this.listeners = [];
        this.store?.close();
    }

    _listen() {
        const on = (target, type, handler) => {
            if (!target?.addEventListener) {
                return;
            }
            target.addEventListener(type, handler);
            this.listeners.push([target, type, handler]);
        };
        const win = globalThis.window;
        const doc = globalThis.document;
        // R80: what is being typed is kept when the page is hidden or closed.
        on(win, "pagehide", () => this.flushTyping());
        on(doc, "visibilitychange", () => {
            if (doc.visibilityState === "hidden") {
                this.flushTyping();
            } else {
                this.sender.run({force: true});
            }
        });
        // R83: sending starts when the browser is back online and when the page is shown.
        on(win, "online", () => {
            this.state.offline = false;
            this.sender.run({force: true});
            this.refreshSnapshot();
        });
        on(win, "offline", () => {
            this.state.offline = true;
        });
        on(win, "pageshow", () => this.sender.run({force: true}));
        on(doc, "focusout", () =>
            this.platform.setTimeout(() => this.updates.tryActivate(), 0)
        );
    }

    _every(ms, fn) {
        const timer = {id: null};
        const tickFn = () => {
            if (this.stopped) {
                return;
            }
            fn();
            timer.id = this.platform.setTimeout(tickFn, ms);
        };
        timer.id = this.platform.setTimeout(tickFn, ms);
        this.timers.push(timer);
    }

    _startPeriodic() {
        // R83: every 30 seconds while the outbox is not empty.
        this._every(PERIODIC_SEND, () => {
            if (this.data.outbox.length || this.state.otherPageMayHavePending) {
                this.sender.run();
            }
        });
        // R92: the snapshot every 5 minutes while online.
        this._every(SNAPSHOT_EVERY, () => {
            if (!this.state.offline && this.platform.isOnline()) {
                this.refreshSnapshot();
            }
        });
    }

    // ------------------------------------------------------------------
    // Keeping on the phone first (R80, R81)
    // ------------------------------------------------------------------

    /**
     * Runs a write to the device store; if it fails (full storage, private
     * mode), shows the message of R81 and tries again every 5 seconds, in
     * order, until it succeeds. Nothing is sent before it is kept.
     */
    keep(operation) {
        return new Promise((resolve, reject) => {
            this.keepQueue.push({operation, resolve, reject});
            this._pumpKeep();
        });
    }

    _pumpKeep() {
        if (
            this.keepBusy ||
            this.keepWaiting ||
            !this.keepQueue.length ||
            this.stopped
        ) {
            return;
        }
        const item = this.keepQueue[0];
        this.keepBusy = true;
        this._track(
            (async () => {
                try {
                    const result = await item.operation();
                    this.keepQueue.shift();
                    if (this.state.storeError) {
                        this.state.storeError = false;
                        this.sender.schedule(SEND_DELAY);
                    }
                    item.resolve(result);
                } catch {
                    this.state.storeError = true;
                    this.keepWaiting = true;
                    for (const signal of this._keepWaitSignals.splice(0)) {
                        signal();
                    }
                    const timer = {id: null};
                    timer.id = this.platform.setTimeout(() => {
                        this.timers = this.timers.filter((t) => t !== timer);
                        this.keepWaiting = false;
                        this._pumpKeep();
                    }, STORE_RETRY);
                    this.timers.push(timer);
                } finally {
                    this.keepBusy = false;
                }
                this._pumpKeep();
            })()
        );
    }

    async _loadFromStore() {
        await this.keep(async () => {
            await this.store.transaction(
                [
                    "meta",
                    "snapshot",
                    "products",
                    "outbox",
                    "applied",
                    "drafts",
                    "rejected",
                ],
                "readonly",
                async (tx) => {
                    this.deviceId =
                        (await tx.get("meta", "device_id")) || this.deviceId;
                    this.data.acknowledged =
                        (await tx.get("meta", "acknowledged")) || [];
                    this.data.signatureSeqs =
                        (await tx.get("meta", "signature_seqs")) || {};
                    this.data.locationNoticeSeen = Boolean(
                        await tx.get("meta", "location_notice_seen")
                    );
                    this.data.snapshot = (await tx.get("snapshot", "day")) || null;
                    this.data.products = (await tx.get("products", "list")) || [];
                    this.data.outbox = await tx.getAll("outbox");
                    this.data.applied = await tx.getAll("applied");
                    this.data.rejected = await tx.getAll("rejected");
                    const drafts = {};
                    for (const draft of await tx.getAll("drafts")) {
                        drafts[draft.key] = draft;
                    }
                    this.data.drafts = drafts;
                }
            );
        });
        this._recompute();
    }

    /** Reads the queues again: another page of the same user may have written. */
    async reloadQueues() {
        if (!this.store || this.stopped) {
            return;
        }
        try {
            await this.store.transaction(
                ["outbox", "applied", "rejected", "meta"],
                "readonly",
                async (tx) => {
                    this.data.outbox = await tx.getAll("outbox");
                    this.data.applied = await tx.getAll("applied");
                    this.data.rejected = await tx.getAll("rejected");
                    this.data.signatureSeqs =
                        (await tx.get("meta", "signature_seqs")) || {};
                }
            );
        } catch {
            // Shown by the next write; the queues in memory stay as they were.
        }
        this._recompute();
    }

    async readOutbox() {
        const outbox = await this.store.getAll("outbox");
        return outbox.sort((a, b) => a.seq - b.seq);
    }

    _recompute() {
        const data = this.data;
        const outbox = [...data.outbox].sort((a, b) => a.seq - b.seq);
        const snapshot = data.snapshot;
        this.state.tz = snapshot?.user?.tz || "UTC";
        this.state.settings = snapshot?.settings || {};
        this.state.snapshotTime = snapshot?.server_time || null;
        const acknowledged = new Set(data.acknowledged);
        const rejected = [...data.rejected];
        for (const order of snapshot?.orders || []) {
            for (const entry of order.rejected || []) {
                const id = entry.id ?? entry.client_id;
                if (!acknowledged.has(id) && !rejected.some((r) => r.id === id)) {
                    rejected.push({
                        ...entry,
                        id,
                        order_id: order.id,
                        order_name: order.name,
                    });
                }
            }
        }
        this.state.rejected = rejected.filter((entry) => !acknowledged.has(entry.id));
        this.state.day = buildDay({
            snapshot,
            applied: data.applied,
            outbox,
            rejected: this.state.rejected,
            products: data.products,
            signatureSeqs: data.signatureSeqs,
        });
        this.state.pendingCount = outbox.length;
        this.state.revision++;
    }

    // ------------------------------------------------------------------
    // Snapshot (R92, R98)
    // ------------------------------------------------------------------

    refreshSnapshot({withProducts = false} = {}) {
        return this._track(this._refreshSnapshot({withProducts}));
    }

    async _refreshSnapshot({withProducts}) {
        if (this.stopped || this.state.sessionExpired) {
            return;
        }
        let day = null;
        let products = null;
        try {
            day = await this.transport.call("/mi-dia/api/day", {
                device_id: this.deviceId,
            });
            if (withProducts || !this.data.products.length) {
                products = await this.transport.call("/mi-dia/api/products", {});
            }
        } catch (error) {
            if (!(error instanceof TransportError)) {
                throw error;
            }
            if (error.kind === "session") {
                this.onSessionExpired();
            } else if (error.kind === "call") {
                this.onCallError(error);
            } else {
                this.onUnreachable();
            }
            return;
        }
        this.onReachable();
        if (this.state.phase === "gate") {
            this.state.phase = "ready";
            this.state.gateMessage = "";
        }
        await this.keep(() =>
            this.store.transaction(
                ["snapshot", "products", "applied", "blobs"],
                "readwrite",
                async (tx) => {
                    await tx.put("snapshot", day, "day");
                    if (products) {
                        await tx.put("products", products.slice(0, 2000), "list");
                    }
                    // The confirmed changes are in this snapshot: stop replaying them.
                    for (const change of await tx.getAll("applied")) {
                        if (
                            change.confirmed_at &&
                            change.confirmed_at <= day.server_time
                        ) {
                            await tx.delete("applied", change.id);
                        }
                    }
                    // R98: a photo or signature leaves the phone once a snapshot has it.
                    const listed = new Set();
                    for (const order of day.orders || []) {
                        for (const line of order.worksheet?.lines || []) {
                            for (const photo of linePhotos(line)) {
                                listed.add(photo.id);
                            }
                        }
                    }
                    for (const blob of await tx.getAll("blobs")) {
                        if (!blob.confirmed) {
                            continue;
                        }
                        const inSnapshot = blob.attachment_id
                            ? listed.has(blob.attachment_id)
                            : blob.confirmed_at && blob.confirmed_at <= day.server_time;
                        if (inSnapshot) {
                            await tx.delete("blobs", blob.id);
                        }
                    }
                }
            )
        );
        this.data.snapshot = day;
        if (products) {
            this.data.products = products.slice(0, 2000);
        }
        await this.reloadQueues();
        if (this.state.phase !== "gate") {
            this.state.phase = "ready";
        }
    }

    // ------------------------------------------------------------------
    // Connection and server states
    // ------------------------------------------------------------------

    onUnreachable() {
        this.state.offline = true;
    }

    onReachable() {
        this.state.offline = false;
    }

    onSessionExpired() {
        this.state.sessionExpired = true;
        this.sender.stop();
    }

    onCallError(error) {
        this.state.phase = "gate";
        this.state.gateMessage = error.serverMessage || error.message;
    }

    async refreshIdentity() {
        try {
            const identity = await this.transport.call("/mi-dia/session", {});
            if (identity.uid === this.uid && identity.db === this.db) {
                this.csrfToken = identity.csrf_token;
            }
        } catch {
            // The next sending tells what is wrong.
        }
    }

    afterSending() {
        this.updates.tryActivate();
        if (
            this.data.outbox.length &&
            !this.sender.timer &&
            !this.state.sessionExpired
        ) {
            // Another page of the same user may be sending: look again later.
            this.sender.schedule(PERIODIC_SEND);
        }
    }

    // ------------------------------------------------------------------
    // Queuing changes (R82)
    // ------------------------------------------------------------------

    _mergeKey(kind, orderId, payload) {
        if (kind === "answer") {
            return `answer:${orderId}:${payload.line_id}`;
        }
        if (kind === "notes") {
            return `notes:${orderId}`;
        }
        return null;
    }

    _newChange(kind, orderId, payload, extra = {}) {
        const order = (this.data.snapshot?.orders || []).find((o) => o.id === orderId);
        return {
            id: this.platform.randomUUID(),
            seq: 0,
            kind,
            order_id: orderId,
            // Kept on the phone (not sent) so that a change not applied
            // still names its order when the order has left the day.
            order_name: order?.name || "",
            payload,
            device_time: this.nowIso(),
            merge_key: this._mergeKey(kind, orderId, payload),
            sent: false,
            ...extra,
        };
    }

    /**
     * Adds changes to the outbox in one transaction, with their sequence
     * numbers, merging an unsent change of the same answer or notes (R82)
     * and cancelling an unsent completion of the order (R78).
     */
    async _queueInTx(tx, changes) {
        const outbox = await tx.getAll("outbox");
        const applied = await tx.getAll("applied");
        let seq = Math.max(
            (await tx.get("meta", "seq")) || 0,
            ...outbox.map((c) => c.seq || 0),
            ...applied.map((c) => c.seq || 0)
        );
        const queued = [];
        for (const change of changes) {
            for (const other of outbox) {
                if (other.sent || other.order_id !== change.order_id || other.deleted) {
                    continue;
                }
                const sameAnswer =
                    change.merge_key && other.merge_key === change.merge_key;
                const cancelledCompletion =
                    other.kind === "complete" && CANCELS_COMPLETION.has(change.kind);
                if (sameAnswer || cancelledCompletion) {
                    await tx.delete("outbox", other.id);
                    other.deleted = true;
                }
            }
            change.seq = ++seq;
            await tx.put("outbox", change);
            queued.push(change);
        }
        await tx.put("meta", seq, "seq");
        return queued;
    }

    _afterQueue() {
        this._recompute();
        this.sender.schedule(SEND_DELAY);
    }

    async _queue(changes, {drafts = [], clearDrafts = []} = {}) {
        const result = await this.keep(() =>
            this.store.transaction(
                ["outbox", "applied", "meta", "drafts"],
                "readwrite",
                async (tx) => {
                    const queued = await this._queueInTx(tx, changes);
                    for (const draft of drafts) {
                        await tx.put("drafts", draft);
                    }
                    for (const key of clearDrafts) {
                        await tx.delete("drafts", key);
                    }
                    return queued;
                }
            )
        );
        for (const change of changes) {
            this.data.outbox = this.data.outbox.filter(
                (c) =>
                    !(
                        !c.sent &&
                        c.order_id === change.order_id &&
                        ((change.merge_key && c.merge_key === change.merge_key) ||
                            (c.kind === "complete" &&
                                CANCELS_COMPLETION.has(change.kind)))
                    )
            );
            this.data.outbox.push(change);
        }
        for (const draft of drafts) {
            this.data.drafts[draft.key] = draft;
        }
        for (const key of clearDrafts) {
            delete this.data.drafts[key];
        }
        this._afterQueue();
        return result;
    }

    async markSent(batch) {
        const unsent = batch.filter((change) => !change.sent);
        if (!unsent.length) {
            return;
        }
        await this.store.transaction(["outbox"], "readwrite", async (tx) => {
            for (const change of unsent) {
                const stored = await tx.get("outbox", change.id);
                if (stored) {
                    stored.sent = true;
                    await tx.put("outbox", stored);
                }
                change.sent = true;
            }
        });
    }

    /**
     * Records the server's results (R85-R88): confirmed changes leave the
     * outbox (and are replayed until a newer snapshot has them), rejected ones
     * are listed under «No aplicados», a damaged file is sent again up to 3
     * times.
     */
    async applyResults(batch, results, serverTime) {
        const byId = new Map(results.map((result) => [result.id, result]));
        const confirmedAt = serverTime || this.nowIso();
        let progress = false;
        let refresh = false;
        const orderNames = new Map(
            (this.data.snapshot?.orders || []).map((o) => [o.id, o.name])
        );
        const orderName = (stored) =>
            stored.order_name || orderNames.get(stored.order_id) || "";
        await this.keep(() =>
            this.store.transaction(
                ["outbox", "applied", "blobs", "rejected", "drafts"],
                "readwrite",
                async (tx) => {
                    for (const change of batch) {
                        const result = byId.get(change.id);
                        if (!result) {
                            continue;
                        }
                        const stored = (await tx.get("outbox", change.id)) || change;
                        if (
                            result.state === "applied" ||
                            result.state === "duplicate"
                        ) {
                            await tx.delete("outbox", change.id);
                            await tx.put("applied", {
                                ...stored,
                                confirmed_at: confirmedAt,
                                result_data: result.data || {},
                            });
                            const blob = await tx.get("blobs", change.id);
                            if (blob) {
                                blob.confirmed = true;
                                blob.confirmed_at = confirmedAt;
                                blob.attachment_id = result.data?.attachment_id || null;
                                await tx.put("blobs", blob);
                            }
                            await this._clearDraftOf(tx, stored);
                            refresh ||= change.kind === "complete";
                            progress = true;
                        } else if (result.code === "corrupt") {
                            const blob = await tx.get("blobs", change.id);
                            stored.corrupt_count = (stored.corrupt_count || 0) + 1;
                            if (stored.corrupt_count > MAX_CORRUPT_RESENDS || !blob) {
                                await tx.delete("outbox", change.id);
                                if (blob) {
                                    blob.damaged = true;
                                    await tx.put("blobs", blob);
                                }
                                await tx.put("rejected", {
                                    id: change.id,
                                    order_id: change.order_id,
                                    order_name: orderName(stored),
                                    kind: change.kind,
                                    code: "damaged",
                                    message: this.damagedText({kind: change.kind}),
                                    payload: stored.payload,
                                    at: confirmedAt,
                                });
                            } else {
                                await tx.put("outbox", stored);
                            }
                            progress = true;
                        } else {
                            await tx.delete("outbox", change.id);
                            await tx.put("rejected", {
                                id: change.id,
                                order_id: change.order_id,
                                order_name: orderName(stored),
                                kind: change.kind,
                                code: result.code,
                                message: result.message,
                                payload: stored.payload,
                                at: confirmedAt,
                            });
                            await this._clearDraftOf(tx, stored);
                            refresh = true;
                            progress = true;
                        }
                    }
                }
            )
        );
        await this.reloadQueues();
        for (const key of Object.keys(this.data.drafts)) {
            const draft = this.data.drafts[key];
            if (
                draft.change_id &&
                !this.data.outbox.some((c) => c.id === draft.change_id)
            ) {
                delete this.data.drafts[key];
            }
        }
        this._recompute();
        if (refresh) {
            this.refreshSnapshot();
        }
        return {resendNow: progress};
    }

    async _clearDraftOf(tx, change) {
        const key =
            change.kind === "answer"
                ? `${change.order_id}:${change.payload.line_id}`
                : change.kind === "notes"
                  ? `${change.order_id}:notes`
                  : null;
        if (!key) {
            return;
        }
        const draft = await tx.get("drafts", key);
        if (draft && draft.change_id === change.id) {
            await tx.delete("drafts", key);
        }
    }

    // ------------------------------------------------------------------
    // Reading the day
    // ------------------------------------------------------------------

    order(orderId) {
        return (
            this.state.day?.orders.find((order) => order.id === Number(orderId)) || null
        );
    }

    line(orderId, lineId) {
        return (
            this.order(orderId)?.worksheet?.lines.find(
                (line) => line.id === Number(lineId)
            ) || null
        );
    }

    draft(orderId, key) {
        const draft = this.data.drafts[`${orderId}:${key}`];
        return draft ? {raw: draft.raw, error: draft.error || null} : null;
    }

    /** A thumbnail for a photo still kept on the phone, once it is read. */
    localPhotoUrl(id) {
        if (this.photoUrls.has(id)) {
            return this.photoUrls.get(id);
        }
        this.photoUrls.set(id, null);
        this._track(
            this.store
                .get("blobs", id)
                .then((blob) => {
                    if (blob && globalThis.URL?.createObjectURL) {
                        this.photoUrls.set(
                            id,
                            URL.createObjectURL(
                                new Blob([blob.bytes], {type: blob.type})
                            )
                        );
                        this._recompute();
                    }
                })
                .catch(() => null)
        );
        return null;
    }

    runningOrder() {
        return this.state.day?.orders.find((order) => runningInterval(order)) || null;
    }

    // ------------------------------------------------------------------
    // Actions
    // ------------------------------------------------------------------

    /** A tapped answer (Sí/No, an option, «Borrar respuesta»): kept at once. */
    answer(orderId, lineId, raw) {
        return this._track(this._answer(orderId, lineId, raw));
    }

    async _answer(orderId, lineId, raw) {
        const line = this.line(orderId, lineId);
        if (!line) {
            return;
        }
        const key = `${orderId}:${lineId}`;
        const {value, error} = validateAnswer(line, raw);
        if (error) {
            this.state.lineErrors[key] = error;
            return;
        }
        delete this.state.lineErrors[key];
        this.state.saving[key] = true;
        delete this.typing[key];
        const change = this._newChange(
            "answer",
            Number(orderId),
            {line_id: Number(lineId), value},
            {base_version: line.version ?? 0}
        );
        const clear = this.data.drafts[key] ? [key] : [];
        try {
            await this._queue([change], {clearDrafts: clear});
        } finally {
            delete this.state.saving[key];
        }
        return change;
    }

    /** Typed text or number: kept 300 ms after the last key (R80). */
    typeAnswer(orderId, lineId, raw) {
        this._type(`${orderId}:${lineId}`, {
            orderId: Number(orderId),
            lineId: Number(lineId),
            raw,
        });
    }

    typeNotes(orderId, text) {
        this._type(`${orderId}:notes`, {
            orderId: Number(orderId),
            notes: true,
            raw: text,
        });
    }

    _type(key, entry) {
        this.typing[key] = entry;
        this.state.saving[key] = true;
        if (this.typingTimer) {
            this.platform.clearTimeout(this.typingTimer);
        }
        this.typingTimer = this.platform.setTimeout(() => {
            this.typingTimer = null;
            this.flushTyping();
        }, TYPING_DELAY);
    }

    /** Keeps what is being typed at once (leaving the field, page hidden or closed). */
    flushTyping() {
        if (this.typingTimer) {
            this.platform.clearTimeout(this.typingTimer);
            this.typingTimer = null;
        }
        const entries = Object.entries(this.typing);
        this.typing = {};
        return Promise.all(
            entries.map(([key, entry]) => this._track(this._commitTyped(key, entry)))
        );
    }

    async _commitTyped(key, entry) {
        let value = null;
        let error = null;
        let change = null;
        if (entry.notes) {
            const text = String(entry.raw || "");
            const length = Array.from(text).length;
            error =
                length > NOTES_MAX
                    ? fmt(
                          _t(
                              "The closing notes have %(count)s characters; the maximum is %(max)s."
                          ),
                          {
                              count: length,
                              max: NOTES_MAX,
                          }
                      )
                    : null;
            value = text;
            if (!error) {
                change = this._newChange("notes", entry.orderId, {text});
            }
        } else {
            const line = this.line(entry.orderId, entry.lineId);
            if (!line) {
                return;
            }
            ({value, error} = validateAnswer(line, entry.raw));
            if (!error) {
                change = this._newChange(
                    "answer",
                    entry.orderId,
                    {line_id: entry.lineId, value},
                    {base_version: line.version ?? 0}
                );
            }
        }
        const draft = {
            key,
            order_id: entry.orderId,
            line_id: entry.lineId || null,
            raw: entry.raw,
            error,
            change_id: change ? change.id : null,
        };
        try {
            if (change) {
                await this._queue([change], {drafts: [draft]});
            } else {
                // R54: an invalid value is kept as a draft and not sent.
                await this.keep(() => this.store.put("drafts", draft));
                this.data.drafts[key] = draft;
                this._recompute();
            }
        } finally {
            if (!this.typing[key]) {
                delete this.state.saving[key];
            }
        }
    }

    /** R96, R97: a photo, resized and re-encoded, then kept. */
    addPhoto(orderId, lineId, file) {
        return this._track(this._addPhoto(Number(orderId), Number(lineId), file));
    }

    async _addPhoto(orderId, lineId, file) {
        const key = `${orderId}:${lineId}`;
        const line = this.line(orderId, lineId);
        if (!line) {
            return null;
        }
        await this.checkSpace();
        if (linePhotos(line).length >= (line.photo_max || 3)) {
            this.state.lineErrors[key] = fmt(
                _t("This question accepts at most %(max)s photos."),
                {
                    max: line.photo_max || 3,
                }
            );
            return null;
        }
        let image = null;
        try {
            image = await this.platform.resizePhoto(file);
        } catch {
            this.state.lineErrors[key] = String(
                _t("Only JPEG, PNG or WebP photos are accepted.")
            );
            return null;
        }
        if (image.bytes.byteLength > MAX_PHOTO_BYTES) {
            this.state.lineErrors[key] = String(_t("The photo is too large."));
            return null;
        }
        delete this.state.lineErrors[key];
        const sha256 = await this.platform.digest(image.bytes);
        const change = this._newChange("photo", orderId, {line_id: lineId});
        this.state.saving[key] = true;
        try {
            await this.keep(() =>
                this.store.transaction(
                    ["outbox", "applied", "meta", "blobs"],
                    "readwrite",
                    async (tx) => {
                        await tx.put("blobs", {
                            id: change.id,
                            kind: "photo",
                            order_id: orderId,
                            line_id: lineId,
                            bytes: image.bytes,
                            type: image.type,
                            sha256,
                            confirmed: false,
                        });
                        await this._queueInTx(tx, [change]);
                    }
                )
            );
        } finally {
            delete this.state.saving[key];
        }
        this.data.outbox.push(change);
        this._afterQueue();
        return change;
    }

    /** «Quitar»: a photo not yet sent is simply dropped from the phone. */
    removePhoto(orderId, lineId, photoId) {
        return this._track(this._removePhoto(Number(orderId), Number(lineId), photoId));
    }

    async _removePhoto(orderId, lineId, photoId) {
        const unsentPhoto = this.data.outbox.find(
            (c) => c.id === photoId && c.kind === "photo" && !c.sent
        );
        if (unsentPhoto) {
            await this.keep(() =>
                this.store.transaction(["outbox", "blobs"], "readwrite", async (tx) => {
                    await tx.delete("outbox", photoId);
                    await tx.delete("blobs", photoId);
                })
            );
            this.data.outbox = this.data.outbox.filter((c) => c.id !== photoId);
            this._recompute();
            return;
        }
        await this._queue([
            this._newChange("photo_remove", orderId, {line_id: lineId, photo: photoId}),
        ]);
    }

    /** R66: a product or «Otro material», with a quantity above zero. */
    addMaterial(orderId, {product_id = null, description = "", quantity}) {
        return this._track(
            this._addMaterial(Number(orderId), {product_id, description, quantity})
        );
    }

    async _addMaterial(orderId, {product_id, description, quantity}) {
        const qty = Number(String(quantity).trim());
        if (!Number.isFinite(qty) || qty <= 0) {
            this.state.materialError = String(
                _t("The quantity must be greater than zero.")
            );
            return null;
        }
        const text = String(description || "").trim();
        if (!product_id && (!text || Array.from(text).length > 200)) {
            this.state.materialError = fmt(
                _t("Describe the material in at most %(max)s characters."),
                {max: 200}
            );
            return null;
        }
        this.state.materialError = "";
        const payload = {material: this.platform.randomUUID(), quantity: qty};
        if (product_id) {
            payload.product_id = Number(product_id);
        } else {
            payload.description = text;
        }
        const change = this._newChange("material_add", orderId, payload);
        await this._queue([change]);
        return change;
    }

    removeMaterial(orderId, materialId) {
        return this._track(this._removeMaterial(Number(orderId), materialId));
    }

    async _removeMaterial(orderId, materialId) {
        const unsentAdd = this.data.outbox.find(
            (c) =>
                c.kind === "material_add" &&
                c.payload.material === materialId &&
                !c.sent
        );
        if (unsentAdd) {
            await this.keep(() => this.store.delete("outbox", unsentAdd.id));
            this.data.outbox = this.data.outbox.filter((c) => c.id !== unsentAdd.id);
            this._recompute();
            return;
        }
        await this._queue([
            this._newChange("material_remove", orderId, {material: materialId}),
        ]);
    }

    // --- Time (R57-R59) and location (R105) -------------------------------

    startTimer(orderId) {
        return this._track(this._startTimer(Number(orderId), {withLocation: true}));
    }

    resumeTimer(orderId) {
        return this._track(this._startTimer(Number(orderId), {withLocation: false}));
    }

    async _startTimer(orderId, {withLocation}) {
        const running = this.runningOrder();
        const changes = [];
        if (running && running.id !== orderId) {
            const ok = await this.confirm(
                fmt(_t("The time of %(order)s will stop. Continue?"), {
                    order: running.name,
                })
            );
            if (!ok) {
                return;
            }
            changes.push(this._newChange("timer_stop", running.id, {}));
        } else if (running) {
            return;
        }
        const start = this._newChange("timer_start", orderId, {});
        if (changes.length) {
            start.device_time = changes[0].device_time;
        }
        changes.push(start);
        if (withLocation && this.state.settings.location_mode === "events") {
            start.awaiting_location = true;
        }
        await this._queue(changes);
        if (start.awaiting_location) {
            await this._addLocation(start);
        }
    }

    pauseTimer(orderId) {
        return this._track(
            this._queue([this._newChange("timer_stop", Number(orderId), {})])
        );
    }

    async _addLocation(change) {
        if (!this.data.locationNoticeSeen) {
            this.state.locationNotice = true;
            await this._waitForUser((resolve) => this._noticeWaiters.push(resolve));
        }
        let location = null;
        let timer = null;
        try {
            // The browser's timeout starts only once its permission prompt is
            // answered; a prompt nobody answers must not hold the work (R105).
            const tooLate = new Promise((resolve, reject) => {
                timer = this.platform.setTimeout(
                    () => reject(new Error("no position in time")),
                    POSITION_OPTIONS.timeout
                );
            });
            const position = await Promise.race([
                this.platform.getPosition(POSITION_OPTIONS),
                tooLate,
            ]);
            location = {
                latitude: position.latitude,
                longitude: position.longitude,
                accuracy: position.accuracy,
            };
        } catch {
            location = {available: false};
        } finally {
            this.platform.clearTimeout(timer);
        }
        await this._setLocation(change.id, location);
    }

    async _setLocation(changeId, location) {
        await this.keep(() =>
            this.store.transaction(["outbox"], "readwrite", async (tx) => {
                const stored = await tx.get("outbox", changeId);
                if (stored && !stored.sent) {
                    stored.payload = {...stored.payload, location};
                    stored.awaiting_location = false;
                    await tx.put("outbox", stored);
                }
            })
        );
        const inMemory = this.data.outbox.find((c) => c.id === changeId);
        if (inMemory) {
            inMemory.payload = {...inMemory.payload, location};
            inMemory.awaiting_location = false;
        }
        this._afterQueue();
    }

    /** «Entendido» on the location notice (shown once per phone and user). */
    acknowledgeLocationNotice() {
        this.state.locationNotice = false;
        this.data.locationNoticeSeen = true;
        for (const resolve of this._noticeWaiters.splice(0)) {
            resolve();
        }
        return this._track(
            this.keep(() => this.store.put("meta", true, "location_notice_seen"))
        );
    }

    async _releaseStaleLocations() {
        // The moment of the position passed while the page was closed.
        for (const change of this.data.outbox.filter((c) => c.awaiting_location)) {
            await this._setLocation(change.id, {available: false});
        }
    }

    // --- Signature (R69-R73) and completion (R76-R78) -------------------

    validateSigner({signerName, signerIdNumber}) {
        const name = String(signerName || "").trim();
        const length = Array.from(name).length;
        if (length < 2 || length > 100) {
            return fmt(
                _t(
                    "Write the name of the person who signs (%(min)s to %(max)s characters)."
                ),
                {min: 2, max: 100}
            );
        }
        if (this.state.settings.signer_id_mode === "name_id") {
            const number = String(signerIdNumber || "").trim();
            if (!number) {
                return String(
                    _t("The identity card or passport number of the signer is missing.")
                );
            }
            if (!/^[A-Za-z0-9-]{5,20}$/.test(number)) {
                return fmt(
                    _t(
                        "Write the identity card or passport number (%(min)s to %(max)s letters, digits or dashes)."
                    ),
                    {min: 5, max: 20}
                );
            }
        }
        return null;
    }

    signatureSummaryFor(orderId, {signerName, signerIdNumber}) {
        const order = this.order(orderId);
        return signatureSummary(order, {
            tz: this.state.tz,
            nowIso: this.nowIso(),
            statement:
                this.state.settings.signature_statement ||
                String(
                    _t(
                        "With my signature I confirm that the service described above was done."
                    )
                ),
            signerName: String(signerName || "").trim(),
            signerIdNumber:
                this.state.settings.signer_id_mode === "name_id"
                    ? String(signerIdNumber || "").trim()
                    : undefined,
        });
    }

    /** «Aceptar firma»: everything is kept on the phone before it is sent (R71). */
    acceptSignature(orderId, params) {
        return this._track(this._acceptSignature(Number(orderId), params));
    }

    async _acceptSignature(orderId, {signerName, signerIdNumber, png}) {
        const error = this.validateSigner({signerName, signerIdNumber});
        if (error) {
            this.state.signatureError = error;
            return null;
        }
        this.state.signatureError = "";
        const summaryText = canonicalJson(
            this.signatureSummaryFor(orderId, {signerName, signerIdNumber})
        );
        const summarySha = await this.platform.digest(
            new TextEncoder().encode(summaryText)
        );
        const imageSha = await this.platform.digest(png);
        const payload = {
            signer_name: String(signerName).trim(),
            summary: summaryText,
            summary_sha256: summarySha,
        };
        if (this.state.settings.signer_id_mode === "name_id") {
            payload.signer_id_number = String(signerIdNumber).trim();
        }
        const change = this._newChange("signature", orderId, payload);
        await this.keep(() =>
            this.store.transaction(
                ["outbox", "applied", "meta", "blobs"],
                "readwrite",
                async (tx) => {
                    await tx.put("blobs", {
                        id: change.id,
                        kind: "signature",
                        order_id: orderId,
                        bytes: png,
                        type: "image/png",
                        sha256: imageSha,
                        confirmed: false,
                    });
                    const [queued] = await this._queueInTx(tx, [change]);
                    const seqs = (await tx.get("meta", "signature_seqs")) || {};
                    seqs[orderId] = queued.seq;
                    await tx.put("meta", seqs, "signature_seqs");
                    this.data.signatureSeqs = seqs;
                }
            )
        );
        this.data.outbox.push(change);
        this._afterQueue();
        return change;
    }

    complete(orderId) {
        return this._track(this._complete(Number(orderId)));
    }

    async _complete(orderId) {
        await this.flushTyping();
        const order = this.order(orderId);
        const ok = await this.confirm(
            fmt(_t("Complete %(order)s? Afterwards you cannot change the answers."), {
                order: order.name,
            })
        );
        if (!ok) {
            return null;
        }
        const change = this._newChange("complete", orderId, {});
        if (this.state.settings.location_mode === "events") {
            change.awaiting_location = true;
        }
        await this._queue([change]);
        if (change.awaiting_location) {
            await this._addLocation(change);
        }
        return change;
    }

    /** «Entendido» on a change the server did not apply (R88). */
    acknowledge(rejectedId) {
        return this._track(this._acknowledge(rejectedId));
    }

    async _acknowledge(rejectedId) {
        const acknowledged = [...new Set([...this.data.acknowledged, rejectedId])];
        await this.keep(() =>
            this.store.transaction(["rejected", "meta"], "readwrite", async (tx) => {
                await tx.delete("rejected", rejectedId);
                await tx.put("meta", acknowledged, "acknowledged");
            })
        );
        this.data.acknowledged = acknowledged;
        this.data.rejected = this.data.rejected.filter(
            (entry) => entry.id !== rejectedId
        );
        this._recompute();
    }

    /** «Enviar ahora». */
    sendNow() {
        return this.sender.run({force: true});
    }

    // --- Confirmation dialog -----------------------------------------------

    confirm(message) {
        if (this.platform.confirm) {
            return this.platform.confirm(message);
        }
        return this._waitForUser((resolve) => {
            this.state.confirm = {
                message,
                resolve: (value) => {
                    this.state.confirm = null;
                    resolve(value);
                },
            };
        });
    }

    // --- Signing out (R91) and space (R97) -------------------------------

    logout() {
        return this._track(this._logout());
    }

    async _logout() {
        await this.flushTyping();
        let pending = this.data.outbox.length;
        try {
            pending = (await this.store.getAll("outbox")).length;
        } catch {
            // Keep the count in memory.
        }
        const url = `/web/session/logout?redirect=${PAGE_PATH}`;
        if (!pending) {
            this.sender.stop();
            this.store.close();
            await deleteDeviceStore(this.platform, this.storeName);
            this.platform.navigate(url);
            return;
        }
        const ok = await this.confirm(
            plural(
                pending,
                _t(
                    "You have 1 unsent change. It will stay on this phone until you sign in again. Sign out?"
                ),
                _t(
                    "You have %(n)s unsent changes. They will stay on this phone until you sign in again. Sign out?"
                )
            )
        );
        if (ok) {
            this.platform.navigate(url);
        }
    }

    async checkSpace() {
        try {
            const estimate = await this.platform.storageEstimate();
            if (!estimate || !estimate.quota) {
                this.state.lowSpaceMb = null;
                return;
            }
            const freeMb = Math.max(
                0,
                Math.floor((estimate.quota - (estimate.usage || 0)) / 2 ** 20)
            );
            this.state.lowSpaceMb = freeMb < LOW_SPACE_MB ? freeMb : null;
        } catch {
            this.state.lowSpaceMb = null;
        }
    }

    async _askPersistOnce() {
        try {
            if (await this.store.get("meta", "persist_asked")) {
                return;
            }
            await this.store.put("meta", true, "persist_asked");
            await this.platform.persistStorage();
        } catch {
            // Not available in this browser.
        }
    }

    // --- Texts shown by the screen (R81, R89, R90, R93, R94, R97, R85) ----

    statusText(state = this.state) {
        if (state.phase === "loading") {
            // What the phone holds is not read yet: «Todo enviado» could be
            // false.
            return "";
        }
        const n = state.pendingCount;
        let text = "";
        if (state.sending) {
            text = String(_t("Sending…"));
        } else if (!n) {
            text = String(_t("All sent"));
        } else if (state.offline) {
            text = fmt(_t("No connection — %(n)s to send"), {n});
        } else {
            text = fmt(_t("%(n)s to send"), {n});
        }
        const rejected = state.rejected.length;
        if (rejected) {
            text += ` · ${plural(rejected, _t("1 not applied"), _t("%(n)s not applied"))}`;
        }
        return text;
    }

    storeErrorText() {
        return String(
            _t(
                "Could not save on the phone. Do not close this screen and free up space."
            )
        );
    }

    sessionText(state = this.state) {
        return plural(
            state.pendingCount,
            _t("Your session ended. Sign in again to send 1 change."),
            _t("Your session ended. Sign in again to send %(n)s changes.")
        );
    }

    loginUrl() {
        return `/web/login?redirect=${encodeURIComponent(PAGE_PATH)}`;
    }

    otherUserText(state = this.state) {
        return plural(
            state.otherUserPending,
            _t("On this phone there is 1 unsent change of another user."),
            _t("On this phone there are %(n)s unsent changes of another user.")
        );
    }

    lowSpaceText(state = this.state) {
        return fmt(_t("Little space left on the phone for photos (%(mb)s MB)."), {
            mb: state.lowSpaceMb,
        });
    }

    firstOfflineText() {
        return String(
            _t("You need a connection the first time you open your day on this phone.")
        );
    }

    offlineText(state = this.state) {
        const time = state.snapshotTime;
        return fmt(_t("No connection. Data of %(date)s at %(time)s."), {
            date: formatDate(time, state.tz),
            time: formatTime(time, state.tz),
        });
    }

    damagedText(blob) {
        return blob.kind === "signature"
            ? String(
                  _t("Signature damaged on the phone; ask the customer to sign again.")
              )
            : String(_t("Photo damaged on the phone; take it again."));
    }
}
