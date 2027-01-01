/**
 * Sending the outbox (spec R82-R88): one request at a time, in sequence order;
 * batches of at most 20 changes and 256 KB; a photo or signature alone, and
 * only once every earlier change is confirmed; the same request again after a
 * failure, 2, 4, 8, 16, 32 and then every 60 seconds later.
 */

import {BATCH_TIMEOUT, BLOB_TIMEOUT} from "./transport.esm";

export const RETRY_DELAYS = [2000, 4000, 8000, 16000, 32000];
export const RETRY_MAX_DELAY = 60000;
export const MAX_BATCH_CHANGES = 20;
export const MAX_BATCH_BYTES = 256 * 1024;
export const BLOB_KINDS = new Set(["photo", "signature"]);

/** The change as the API of section R expects it. */
export function wireChange(change) {
    const wire = {
        id: change.id,
        seq: change.seq,
        order_id: change.order_id,
        kind: change.kind,
        device_time: change.device_time,
        payload: change.payload,
    };
    if (change.base_version !== undefined && change.base_version !== null) {
        wire.base_version = change.base_version;
    }
    return wire;
}

/** R95: how much is still unsent, in total and per order. */
export function pendingReport(outbox) {
    const orders = new Map();
    for (const change of outbox) {
        const entry = orders.get(change.order_id) || {
            order_id: change.order_id,
            count: 0,
            oldest: change.device_time,
        };
        entry.count++;
        if (change.device_time < entry.oldest) {
            entry.oldest = change.device_time;
        }
        orders.set(change.order_id, entry);
    }
    return {
        total: outbox.length,
        orders: [...orders.values()].sort((a, b) => a.order_id - b.order_id),
    };
}

export class Sender {
    constructor(controller) {
        this.ctl = controller;
        this.platform = controller.platform;
        this.failures = 0;
        this.nextAllowedAt = 0;
        this.retryIds = null;
        this.timer = null;
        this.timerAt = null;
        this.running = false;
        this.again = false;
        this.stopped = false;
    }

    stop() {
        this.stopped = true;
        if (this.timer) {
            this.platform.clearTimeout(this.timer);
            this.timer = null;
        }
    }

    /** Sends in `delay` ms (keeps an earlier planned sending). */
    schedule(delay, {force = false} = {}) {
        if (this.stopped) {
            return;
        }
        const at = this.platform.now() + delay;
        if (this.timer && this.timerAt <= at) {
            this.timerForce = this.timerForce || force;
            return;
        }
        if (this.timer) {
            this.platform.clearTimeout(this.timer);
        }
        this.timerAt = at;
        this.timerForce = force;
        this.timer = this.platform.setTimeout(() => {
            const forced = this.timerForce;
            this.timer = null;
            this.timerAt = null;
            this.run({force: forced});
        }, delay);
    }

    /**
     * One sending round. Without `force`, it waits for the end of the current
     * retry delay (R84); with it (retry timer, «Enviar ahora», back online), it
     * goes at once.
     */
    run({force = false} = {}) {
        return this.ctl._track(this._run({force}));
    }

    async _run({force}) {
        const ctl = this.ctl;
        if (
            this.stopped ||
            ctl.state.sessionExpired ||
            ctl.state.phase === "gate" ||
            ctl.state.storeError
        ) {
            return;
        }
        if (this.running) {
            this.again = true;
            return;
        }
        const now = this.platform.now();
        if (!force && now < this.nextAllowedAt) {
            this.schedule(this.nextAllowedAt - now, {force: true});
            return;
        }
        this.running = true;
        try {
            await this.platform.withLock(`fsm_day_send:${ctl.storeName}`, () =>
                this._sendAll()
            );
        } finally {
            this.running = false;
            ctl.state.sending = false;
        }
        await ctl.reloadQueues();
        if (this.again && !this.stopped) {
            this.again = false;
            if (ctl.data.outbox.length && this.platform.now() >= this.nextAllowedAt) {
                await this._run({force: true});
            }
        }
        ctl.afterSending();
    }

    async _sendAll() {
        const ctl = this.ctl;
        for (;;) {
            if (
                this.stopped ||
                ctl.state.sessionExpired ||
                ctl.state.phase === "gate"
            ) {
                return;
            }
            const pending = await ctl.readOutbox();
            if (!pending.length) {
                this.failures = 0;
                this.retryIds = null;
                this.nextAllowedAt = 0;
                return;
            }
            const batch = this._nextBatch(pending);
            if (!batch.length) {
                return;
            }
            ctl.state.sending = true;
            let outcome = null;
            try {
                await ctl.markSent(batch);
                outcome = await this._send(batch, pending);
            } catch (error) {
                if (!error || !error.kind) {
                    // The device store failed (R81): try again in a while.
                    this.schedule(5000, {force: true});
                    return;
                }
                if (error.kind === "session") {
                    ctl.onSessionExpired();
                    return;
                }
                if (error.kind === "call") {
                    ctl.onCallError(error);
                    return;
                }
                if (error.kind === "csrf") {
                    await ctl.refreshIdentity();
                }
                this._failed(batch, error);
                return;
            }
            ctl.onReachable();
            this.failures = 0;
            this.retryIds = null;
            this.nextAllowedAt = 0;
            if (outcome.resendNow === false) {
                return;
            }
        }
    }

    _failed(batch, error) {
        this.retryIds = batch.map((change) => change.id);
        const delay =
            this.failures < RETRY_DELAYS.length
                ? RETRY_DELAYS[this.failures]
                : RETRY_MAX_DELAY;
        this.failures++;
        this.nextAllowedAt = this.platform.now() + delay;
        if (error.kind === "network" || error.kind === "timeout") {
            this.ctl.onUnreachable();
        }
        this.schedule(delay, {force: true});
    }

    _nextBatch(pending) {
        if (this.retryIds) {
            const ids = new Set(this.retryIds);
            const same = pending.filter((change) => ids.has(change.id));
            if (same.length) {
                return same;
            }
            this.retryIds = null;
        }
        const first = pending[0];
        if (first.awaiting_location) {
            return [];
        }
        if (BLOB_KINDS.has(first.kind)) {
            return [first];
        }
        const batch = [];
        let bytes = 0;
        for (const change of pending) {
            if (BLOB_KINDS.has(change.kind) || change.awaiting_location) {
                break;
            }
            const size = new TextEncoder().encode(
                JSON.stringify(wireChange(change))
            ).length;
            if (
                batch.length >= MAX_BATCH_CHANGES ||
                (batch.length && bytes + size > MAX_BATCH_BYTES)
            ) {
                break;
            }
            batch.push(change);
            bytes += size;
        }
        return batch;
    }

    async _send(batch, pending) {
        const ctl = this.ctl;
        if (BLOB_KINDS.has(batch[0].kind)) {
            const change = batch[0];
            const blob = await ctl.store.get("blobs", change.id);
            if (!blob) {
                // Nothing left to send (removed on this phone): drop the change.
                await ctl.applyResults(
                    [change],
                    [{id: change.id, state: "applied", data: {}}],
                    null
                );
                return {};
            }
            const fields = {
                device_id: ctl.deviceId,
                id: change.id,
                seq: change.seq,
                order_id: change.order_id,
                kind: change.kind,
                sha256: blob.sha256,
                // R60: when it was made, and the phone's clock now.
                device_time: change.device_time,
                sent_time: ctl.nowIso(),
            };
            if (change.kind === "photo") {
                fields.line_id = change.payload.line_id;
            } else {
                Object.assign(fields, {
                    signer_name: change.payload.signer_name,
                    signer_id_number: change.payload.signer_id_number || "",
                    summary: change.payload.summary,
                    summary_sha256: change.payload.summary_sha256,
                    location: change.payload.location,
                });
            }
            if (!ctl.csrfToken) {
                // A page opened without signal has no token yet (it is
                // never kept on the phone): ask for one before the file.
                await ctl.refreshIdentity();
            }
            const result = await ctl.transport.postBlob(fields, blob.bytes, blob.type, {
                timeout: BLOB_TIMEOUT,
            });
            return ctl.applyResults(batch, [result], null);
        }
        const response = await ctl.transport.call(
            "/mi-dia/api/sync",
            {
                device_id: ctl.deviceId,
                app_version: ctl.appVersion,
                device_time: ctl.nowIso(),
                pending: pendingReport(pending),
                changes: batch.map(wireChange),
            },
            {timeout: BATCH_TIMEOUT}
        );
        return ctl.applyResults(batch, response.results || [], response.server_time);
    }
}
