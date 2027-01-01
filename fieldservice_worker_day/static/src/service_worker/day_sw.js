/* The service worker of the technician's day screen (specs/fieldservice_worksheet.md,
 * R93 and R99). Served by /mi-dia/sw.js with scope /mi-dia; the server writes its
 * configuration below: the version, the page and the page's asset bundle.
 *
 * - The page shell and its bundle are kept so that the page opens offline. The
 *   shell holds no session or user data.
 * - Nothing under /mi-dia/api/ (nor /mi-dia/session) is ever cached: those
 *   requests are not handled here at all.
 * - A new version waits; the page asks it to take over only when its outbox is
 *   empty and no field has focus (message FSM_DAY_ACTIVATE).
 */
/* eslint-env serviceworker */
/* eslint strict: "off" */

const CONFIG = /* FSM_DAY_SW_CONFIG */ {};
const CACHE_PREFIX = "fsm-day-";
const CACHE_NAME = `${CACHE_PREFIX}${CONFIG.version}`;
const NEVER_CACHED = ["/mi-dia/api/", "/mi-dia/session", "/mi-dia/sw.js"];

function neverCached(pathname) {
    return NEVER_CACHED.some(
        (prefix) => pathname === prefix || pathname.startsWith(prefix)
    );
}

async function fetchForCache(url) {
    const response = await fetch(url, {
        credentials: "same-origin",
        cache: "no-store",
        redirect: "manual",
    });
    if (!response.ok || response.type !== "basic") {
        throw new Error(`Cannot keep ${url} (${response.status})`);
    }
    if (
        url === CONFIG.page &&
        response.headers.get(CONFIG.shell_header) !== CONFIG.version
    ) {
        throw new Error("The page shell does not match this version.");
    }
    return response;
}

self.addEventListener("install", (event) => {
    event.waitUntil(
        (async () => {
            const cache = await caches.open(CACHE_NAME);
            for (const url of CONFIG.cache) {
                await cache.put(url, await fetchForCache(url));
            }
        })()
    );
});

self.addEventListener("activate", (event) => {
    event.waitUntil(
        (async () => {
            for (const name of await caches.keys()) {
                if (name.startsWith(CACHE_PREFIX) && name !== CACHE_NAME) {
                    await caches.delete(name);
                }
            }
            await self.clients.claim();
        })()
    );
});

self.addEventListener("message", (event) => {
    if (event.data && event.data.type === "FSM_DAY_ACTIVATE") {
        self.skipWaiting();
    }
});

self.addEventListener("fetch", (event) => {
    const request = event.request;
    const url = new URL(request.url);
    if (
        request.method !== "GET" ||
        url.origin !== self.location.origin ||
        neverCached(url.pathname)
    ) {
        return;
    }
    if (request.mode === "navigate" && url.pathname === CONFIG.page) {
        // The network first, so that a signed-out user goes to the login page;
        // the kept shell when there is no connection.
        event.respondWith(
            (async () => {
                try {
                    const response = await fetch(request);
                    if (
                        response.ok &&
                        response.type === "basic" &&
                        response.headers.get(CONFIG.shell_header) === CONFIG.version
                    ) {
                        const cache = await caches.open(CACHE_NAME);
                        await cache.put(CONFIG.page, response.clone());
                    }
                    return response;
                } catch (error) {
                    const cache = await caches.open(CACHE_NAME);
                    const kept = await cache.match(CONFIG.page);
                    if (kept) {
                        return kept;
                    }
                    throw error;
                }
            })()
        );
        return;
    }
    if (CONFIG.cache.includes(url.pathname)) {
        // Bundle URLs change with their content: the kept copy is right.
        event.respondWith(
            (async () => {
                const cache = await caches.open(CACHE_NAME);
                const kept = await cache.match(url.pathname);
                return kept || fetch(request);
            })()
        );
    }
});
