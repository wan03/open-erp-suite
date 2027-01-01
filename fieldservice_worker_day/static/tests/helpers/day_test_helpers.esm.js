/**
 * Test helpers for the day screen: a manual clock, a test "platform" (the
 * browser APIs the day screen uses, spec "Integrations"), a pure SHA-256 used
 * as the oracle for the hashes the phone sends (FIPS 180-4) and a waiting
 * helper. No network: fetch goes to the fake server of fake_day_server.esm.js.
 */

import {tick} from "@odoo/hoot-mock";

const K = [
    0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1, 0x923f82a4,
    0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3, 0x72be5d74, 0x80deb1fe,
    0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786, 0x0fc19dc6, 0x240ca1cc, 0x2de92c6f,
    0x4a7484aa, 0x5cb0a9dc, 0x76f988da, 0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7,
    0xc6e00bf3, 0xd5a79147, 0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc,
    0x53380d13, 0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
    0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070, 0x19a4c116,
    0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a, 0x5b9cca4f, 0x682e6ff3,
    0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208, 0x90befffa, 0xa4506ceb, 0xbef9a3f7,
    0xc67178f2,
];

/** Lets real asynchronous work (IndexedDB) progress. */
export async function settle(rounds = 5) {
    for (let i = 0; i < rounds; i++) {
        await tick();
    }
}

export function sha256Hex(input) {
    let bytes = null;
    if (typeof input === "string") {
        bytes = new TextEncoder().encode(input);
    } else if (input instanceof ArrayBuffer) {
        bytes = new Uint8Array(input);
    } else {
        bytes = new Uint8Array(input.buffer, input.byteOffset, input.byteLength);
    }
    const bitLength = bytes.length * 8;
    const padded = new Uint8Array(((bytes.length + 9 + 63) >> 6) << 6);
    padded.set(bytes);
    padded[bytes.length] = 0x80;
    const view = new DataView(padded.buffer);
    view.setUint32(padded.length - 8, Math.floor(bitLength / 2 ** 32));
    view.setUint32(padded.length - 4, bitLength >>> 0);
    const h = [
        0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a, 0x510e527f, 0x9b05688c,
        0x1f83d9ab, 0x5be0cd19,
    ];
    const w = new Uint32Array(64);
    const rotr = (x, n) => (x >>> n) | (x << (32 - n));
    for (let offset = 0; offset < padded.length; offset += 64) {
        for (let i = 0; i < 16; i++) {
            w[i] = view.getUint32(offset + i * 4);
        }
        for (let i = 16; i < 64; i++) {
            const s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >>> 3);
            const s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >>> 10);
            w[i] = (w[i - 16] + s0 + w[i - 7] + s1) >>> 0;
        }
        let [a, b, c, d, e, f, g, hh] = h;
        for (let i = 0; i < 64; i++) {
            const s1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
            const ch = (e & f) ^ (~e & g);
            const t1 = (hh + s1 + ch + K[i] + w[i]) >>> 0;
            const s0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
            const maj = (a & b) ^ (a & c) ^ (b & c);
            const t2 = (s0 + maj) >>> 0;
            hh = g;
            g = f;
            f = e;
            e = (d + t1) >>> 0;
            d = c;
            c = b;
            b = a;
            a = (t1 + t2) >>> 0;
        }
        h[0] = (h[0] + a) >>> 0;
        h[1] = (h[1] + b) >>> 0;
        h[2] = (h[2] + c) >>> 0;
        h[3] = (h[3] + d) >>> 0;
        h[4] = (h[4] + e) >>> 0;
        h[5] = (h[5] + f) >>> 0;
        h[6] = (h[6] + g) >>> 0;
        h[7] = (h[7] + hh) >>> 0;
    }
    return h.map((x) => x.toString(16).padStart(8, "0")).join("");
}

export const FROZEN_TIME = Date.parse("2027-03-15T12:00:00Z");

/**
 * A clock driven by the test. Timers run only when the test advances it.
 */
export class ManualClock {
    constructor(start = FROZEN_TIME) {
        this.time = start;
        this.timers = new Map();
        this.nextId = 1;
    }

    now() {
        return this.time;
    }

    setTimeout(fn, ms = 0) {
        const id = this.nextId++;
        this.timers.set(id, {at: this.time + Math.max(0, ms), fn, id});
        return id;
    }

    clearTimeout(id) {
        this.timers.delete(id);
    }

    /** Milliseconds until each pending timer, sorted. */
    pendingDelays() {
        return [...this.timers.values()]
            .map((t) => t.at - this.time)
            .sort((a, b) => a - b);
    }

    async advance(ms) {
        const target = this.time + ms;
        for (;;) {
            let next = null;
            for (const timer of this.timers.values()) {
                if (
                    timer.at <= target &&
                    (!next ||
                        timer.at < next.at ||
                        (timer.at === next.at && timer.id < next.id))
                ) {
                    next = timer;
                }
            }
            if (!next) {
                break;
            }
            this.time = next.at;
            this.timers.delete(next.id);
            next.fn();
            await settle();
        }
        this.time = target;
        await settle();
    }
}

/** Waits (in real time) until `predicate()` is true. */
export async function waitUntilTrue(
    predicate,
    {timeout = 3000, message = "condition"} = {}
) {
    const start = performance.now();
    for (;;) {
        if (await predicate()) {
            return;
        }
        if (performance.now() - start > timeout) {
            throw new Error(`Timed out waiting for ${message}`);
        }
        await tick();
    }
}

let dbCounter = 0;

/**
 * The browser APIs of the day screen, with the fake server's fetch, a manual
 * clock, the real IndexedDB of the test browser (Hoot deletes the databases a
 * test opened) and deterministic ids.
 */
export function makeTestPlatform({server, clock = new ManualClock(), dbName} = {}) {
    let uuid = 0;
    const platform = {
        clock,
        server,
        dbName: dbName || `hoot_${Date.now()}_${++dbCounter}`,
        online: true,
        storage: {quota: 10_000 * 2 ** 20, usage: 0},
        persistCalls: 0,
        positions: [],
        positionCalls: 0,
        localStorage: new Map(),
        locks: new Map(),
        fetch: (url, init) => server.fetch(url, init),
        setTimeout: (fn, ms) => clock.setTimeout(fn, ms),
        clearTimeout: (id) => clock.clearTimeout(id),
        now: () => clock.now(),
        indexedDB: globalThis.indexedDB,
        randomUUID: () => {
            uuid++;
            return `00000000-0000-4000-8000-${String(uuid).padStart(12, "0")}`;
        },
        digest: async (bytes) => sha256Hex(bytes),
        isOnline: () => platform.online,
        storageEstimate: async () => ({...platform.storage}),
        persistStorage: async () => {
            platform.persistCalls++;
            return true;
        },
        getPosition: async (options) => {
            platform.positionCalls++;
            platform.lastPositionOptions = options;
            const next = platform.positions.shift();
            if (next === "never") {
                // The browser's permission prompt nobody answers: the
                // browser's own timeout has not even started.
                return new Promise(() => null);
            }
            if (!next) {
                throw new Error("no position");
            }
            return next;
        },
        getItem: (key) => platform.localStorage.get(key) ?? null,
        setItem: (key, value) => platform.localStorage.set(key, String(value)),
        /** Web Locks: run `fn` only if nobody holds `name` (ifAvailable). */
        withLock: async (name, fn) => {
            if (platform.locks.get(name)) {
                return {skipped: true};
            }
            platform.locks.set(name, true);
            try {
                return await fn();
            } finally {
                platform.locks.delete(name);
            }
        },
        resizePhoto: async (file) => {
            // The real resize draws on a canvas (R96); the test image is already small.
            const bytes = new Uint8Array(await file.arrayBuffer());
            return {bytes: bytes.buffer, type: "image/jpeg", width: 800, height: 600};
        },
        confirm: async () => true,
        navigate: (url) => {
            platform.navigatedTo = url;
        },
    };
    return platform;
}

// --- SHA-256 (FIPS 180-4), the oracle for the hashes of the phone -----------
