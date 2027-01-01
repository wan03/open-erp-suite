/**
 * The browser APIs the day screen uses (spec "Integrations"): IndexedDB, Web
 * Crypto, Geolocation (only as R105 says), Storage and Web Locks. The tests
 * give the controller their own platform; the tours may intercept the
 * network through `networkHooks` (test-only asset, spec "Browser tours").
 */

import {registry} from "@web/core/registry";

/**
 * Where a test-only asset may put an `intercept(url, init, fetch)` function.
 * A registry, not an import: the tour assets are also loaded in the back
 * office, where this module is not.
 */
export const networkHooks = registry.category("fieldservice_worker_day.network");

export const MAX_PHOTO_SIDE = 1600;
export const PHOTO_QUALITY = 0.8;
const PHOTO_TYPES = ["image/jpeg", "image/png", "image/webp"];

function toHex(buffer) {
    return [...new Uint8Array(buffer)]
        .map((b) => b.toString(16).padStart(2, "0"))
        .join("");
}

/**
 * R96: the longest side at most 1600 pixels, re-encoded as JPEG at quality
 * 0.8. Drawing on a canvas drops the file's metadata (GPS position included);
 * the original file is not kept.
 */
export async function resizePhoto(file) {
    if (file.type && !PHOTO_TYPES.includes(file.type)) {
        throw new Error("not a photo");
    }
    const bitmap = await createImageBitmap(file, {imageOrientation: "from-image"});
    const scale = Math.min(1, MAX_PHOTO_SIDE / Math.max(bitmap.width, bitmap.height));
    const width = Math.max(1, Math.round(bitmap.width * scale));
    const height = Math.max(1, Math.round(bitmap.height * scale));
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext("2d");
    context.fillStyle = "#fff";
    context.fillRect(0, 0, width, height);
    context.drawImage(bitmap, 0, 0, width, height);
    bitmap.close?.();
    const blob = await new Promise((resolve, reject) =>
        canvas.toBlob(
            (result) =>
                result ? resolve(result) : reject(new Error("encoding failed")),
            "image/jpeg",
            PHOTO_QUALITY
        )
    );
    return {bytes: await blob.arrayBuffer(), type: "image/jpeg", width, height};
}

export function makeBrowserPlatform() {
    const nativeFetch = window.fetch.bind(window);
    return {
        fetch: (url, init) =>
            networkHooks.get("intercept", null)
                ? networkHooks.get("intercept")(url, init, nativeFetch)
                : nativeFetch(url, init),
        setTimeout: (fn, ms) => window.setTimeout(fn, ms),
        clearTimeout: (id) => window.clearTimeout(id),
        now: () => Date.now(),
        indexedDB: window.indexedDB,
        randomUUID: () => crypto.randomUUID(),
        digest: async (bytes) => toHex(await crypto.subtle.digest("SHA-256", bytes)),
        isOnline: () => navigator.onLine !== false,
        storageEstimate: () =>
            navigator.storage?.estimate
                ? navigator.storage.estimate()
                : Promise.resolve(null),
        persistStorage: () =>
            navigator.storage?.persist
                ? navigator.storage.persist()
                : Promise.resolve(false),
        getPosition: (options) =>
            new Promise((resolve, reject) => {
                if (!navigator.geolocation) {
                    reject(new Error("no geolocation"));
                    return;
                }
                navigator.geolocation.getCurrentPosition(
                    (position) =>
                        resolve({
                            latitude: position.coords.latitude,
                            longitude: position.coords.longitude,
                            accuracy: Math.round(position.coords.accuracy),
                        }),
                    reject,
                    options
                );
            }),
        getItem: (key) => {
            try {
                return window.localStorage.getItem(key);
            } catch {
                return null;
            }
        },
        setItem: (key, value) => {
            try {
                window.localStorage.setItem(key, value);
            } catch {
                // Private mode: the device store still holds the data.
            }
        },
        withLock: (name, fn) =>
            navigator.locks?.request
                ? navigator.locks.request(name, {ifAvailable: true}, (lock) =>
                      lock ? fn() : {skipped: true}
                  )
                : fn(),
        resizePhoto,
        navigate: (url) => window.location.assign(url),
    };
}
