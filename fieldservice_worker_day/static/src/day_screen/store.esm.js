/**
 * The device store (spec R79): one IndexedDB database per server database
 * and user, `fsm_day:<database name>:<user id>`.
 *
 * A new version of the app only ever ADDS the object stores it is missing:
 * nothing kept by an older version (above all its unsent changes) is dropped
 * when the app is updated (R99).
 */

export const STORE_PREFIX = "fsm_day:";

/** Object stores, with their key path (null: keys given on write). */
export const STORES = {
    meta: null,
    snapshot: null,
    products: null,
    outbox: "id",
    applied: "id",
    blobs: "id",
    drafts: "key",
    rejected: "id",
};

export function deviceStoreName(db, uid) {
    return `${STORE_PREFIX}${db}:${uid}`;
}

function requestPromise(request) {
    return new Promise((resolve, reject) => {
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
    });
}

function openDatabase(factory, name, version, onUpgrade) {
    return new Promise((resolve, reject) => {
        const request = version ? factory.open(name, version) : factory.open(name);
        request.onupgradeneeded = () => onUpgrade?.(request.result);
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
        request.onblocked = () => {
            // Another page of the same user still has the old version open; it
            // closes its connection on "versionchange" and the upgrade goes on.
        };
    });
}

function createMissingStores(db) {
    for (const [storeName, keyPath] of Object.entries(STORES)) {
        if (!db.objectStoreNames.contains(storeName)) {
            db.createObjectStore(storeName, keyPath ? {keyPath} : undefined);
        }
    }
}

export class DeviceStore {
    /**
     * @param {Object} platform the browser APIs (indexedDB)
     * @param {String} name database name
     */
    static async open(platform, name) {
        const store = new DeviceStore(platform, name);
        await store._connect();
        return store;
    }

    constructor(platform, name) {
        this.platform = platform;
        this.name = name;
        this.db = null;
        this.closed = false;
    }

    async _connect() {
        const factory = this.platform.indexedDB;
        let db = await openDatabase(factory, this.name);
        const missing = Object.keys(STORES).filter(
            (s) => !db.objectStoreNames.contains(s)
        );
        if (missing.length) {
            const version = db.version + 1;
            db.close();
            db = await openDatabase(factory, this.name, version, createMissingStores);
        }
        db.onversionchange = () => {
            // Let another page upgrade or delete the database; reconnect later.
            db.close();
            if (this.db === db) {
                this.db = null;
            }
        };
        this.db = db;
        return db;
    }

    /**
     * Runs `fn(tx)` in one transaction; resolves with its result once the
     * transaction is committed (so a value is "kept" only then, R80).
     */
    async transaction(storeNames, mode, fn) {
        if (this.closed) {
            throw new Error("The device store is closed.");
        }
        const db = this.db || (await this._connect());
        return new Promise((resolve, reject) => {
            let tx = null;
            try {
                tx = db.transaction(storeNames, mode);
            } catch (error) {
                this.db = null;
                reject(error);
                return;
            }
            const api = {
                get: (store, key) => requestPromise(tx.objectStore(store).get(key)),
                getAll: (store) => requestPromise(tx.objectStore(store).getAll()),
                put: (store, value, key) =>
                    requestPromise(
                        key === undefined
                            ? tx.objectStore(store).put(value)
                            : tx.objectStore(store).put(value, key)
                    ),
                delete: (store, key) =>
                    requestPromise(tx.objectStore(store).delete(key)),
                count: (store) => requestPromise(tx.objectStore(store).count()),
            };
            let result = null;
            let failed = false;
            Promise.resolve()
                .then(() => fn(api))
                .then(
                    (value) => {
                        result = value;
                    },
                    (error) => {
                        failed = true;
                        try {
                            tx.abort();
                        } catch {
                            // Already finished
                        }
                        reject(error);
                    }
                );
            tx.oncomplete = () => {
                if (!failed) {
                    resolve(result);
                }
            };
            tx.onerror = () => {
                if (!failed) {
                    failed = true;
                    reject(tx.error);
                }
            };
            tx.onabort = () => {
                if (!failed) {
                    failed = true;
                    reject(
                        tx.error ||
                            new DOMException("Transaction aborted", "AbortError")
                    );
                }
            };
        });
    }

    get(store, key) {
        return this.transaction([store], "readonly", (tx) => tx.get(store, key));
    }

    getAll(store) {
        return this.transaction([store], "readonly", (tx) => tx.getAll(store));
    }

    put(store, value, key) {
        return this.transaction([store], "readwrite", (tx) =>
            tx.put(store, value, key)
        );
    }

    delete(store, key) {
        return this.transaction([store], "readwrite", (tx) => tx.delete(store, key));
    }

    close() {
        this.closed = true;
        this.db?.close();
        this.db = null;
    }
}

/** Deletes a user's device store (R91). */
export function deleteDeviceStore(platform, name) {
    return new Promise((resolve, reject) => {
        const request = platform.indexedDB.deleteDatabase(name);
        request.onsuccess = () => resolve(true);
        request.onerror = () => reject(request.error);
        request.onblocked = () => {
            // Other pages close their connection on "versionchange".
        };
    });
}

/**
 * R90: the number of unsent changes kept on this phone for other users of
 * the same server database. Their content is not read.
 */
export async function otherUsersPending(platform, db, uid) {
    if (!platform.indexedDB.databases) {
        return 0;
    }
    const prefix = `${STORE_PREFIX}${db}:`;
    const own = deviceStoreName(db, uid);
    let total = 0;
    for (const info of await platform.indexedDB.databases()) {
        if (!info.name || !info.name.startsWith(prefix) || info.name === own) {
            continue;
        }
        const other = await openDatabase(platform.indexedDB, info.name);
        try {
            if (other.objectStoreNames.contains("outbox")) {
                const tx = other.transaction(["outbox"], "readonly");
                total += await requestPromise(tx.objectStore("outbox").count());
            }
        } finally {
            other.close();
        }
    }
    return total;
}
