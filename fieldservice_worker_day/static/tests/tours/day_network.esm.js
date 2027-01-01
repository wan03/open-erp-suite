/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Test-only (web.assets_tests): lets a tour cut the day screen's network
 * (spec "Browser tours"). `block` makes every request of the screen fail as
 * without signal, `unblock` lets them through again, and `dropNextResponse`
 * lets the next request reach the server and then throws its answer away, as
 * when the signal is lost while the answer comes back. The state is kept in
 * sessionStorage so that it survives a reload of the page.
 */

import {registry} from "@web/core/registry";

const KEY = "fsm_day_tour_network";

function read() {
    try {
        return JSON.parse(sessionStorage.getItem(KEY) || "{}");
    } catch {
        return {};
    }
}

function write(state) {
    sessionStorage.setItem(KEY, JSON.stringify(state));
}

export const dayNetwork = {
    block() {
        write({...read(), blocked: true});
    },
    unblock() {
        write({...read(), blocked: false});
        // The screen tries again when the browser says it is back online.
        window.dispatchEvent(new Event("online"));
    },
    dropNextResponse() {
        write({...read(), dropNext: true});
    },
    get blocked() {
        return Boolean(read().blocked);
    },
};

function isDayScreenRequest(url) {
    const path = new URL(String(url), window.location.origin).pathname;
    return path.startsWith("/mi-dia/");
}

// Read by the day screen's platform.js; a registry, so that this file also
// loads in the back office, where the day screen is not.
registry
    .category("fieldservice_worker_day.network")
    .add("intercept", async (url, init, fetch) => {
        if (!isDayScreenRequest(url)) {
            return fetch(url, init);
        }
        const state = read();
        if (state.blocked) {
            throw new TypeError("Failed to fetch (blocked by the tour)");
        }
        if (state.dropNext) {
            write({...state, dropNext: false});
            await fetch(url, init);
            throw new TypeError("Failed to fetch (answer dropped by the tour)");
        }
        return fetch(url, init);
    });
