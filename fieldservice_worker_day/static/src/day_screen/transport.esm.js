/**
 * Calls to the server of the day screen (spec section R), with a timeout, and
 * the kind of each failure: what is retried (R84), what stops sending until the
 * user signs in again (R89), and what concerns the whole call (R43, R40).
 */

import {_t} from "@web/core/l10n/translation";

export const BATCH_TIMEOUT = 30_000;
export const BLOB_TIMEOUT = 120_000;

export class TransportError extends Error {
    /**
     * @param {"network"|"timeout"|"server"|"session"|"call"|"csrf"} kind
     */
    constructor(kind, message, extra = {}) {
        super(message || kind);
        this.kind = kind;
        Object.assign(this, extra);
    }

    get retryable() {
        return ["network", "timeout", "server"].includes(this.kind);
    }
}

function isSessionError(error) {
    return (
        error &&
        (error.code === 100 ||
            String(error.data?.name || "").endsWith("SessionExpiredException"))
    );
}

function isHtml(response) {
    const type = response.headers?.get?.("Content-Type") || "";
    return type.toLowerCase().startsWith("text/html");
}

export class Transport {
    constructor(platform, {getCsrfToken = () => ""} = {}) {
        this.platform = platform;
        this.getCsrfToken = getCsrfToken;
        this.requestId = 0;
    }

    async _fetch(url, init, timeout) {
        const controller = new AbortController();
        let timedOut = false;
        const timer = this.platform.setTimeout(() => {
            timedOut = true;
            controller.abort();
        }, timeout);
        try {
            return await this.platform.fetch(url, {...init, signal: controller.signal});
        } catch (error) {
            if (timedOut) {
                throw new TransportError("timeout", "timeout");
            }
            throw new TransportError("network", error?.message || "network");
        } finally {
            this.platform.clearTimeout(timer);
        }
    }

    /** A JSON-RPC call; returns its result or throws a TransportError. */
    async call(route, params = {}, {timeout = BATCH_TIMEOUT} = {}) {
        const response = await this._fetch(
            route,
            {
                method: "POST",
                credentials: "same-origin",
                cache: "no-store",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({
                    jsonrpc: "2.0",
                    method: "call",
                    id: ++this.requestId,
                    params,
                }),
            },
            timeout
        );
        if (response.type === "opaqueredirect" || response.status === 401) {
            throw new TransportError("session", "session");
        }
        if (!response.ok) {
            throw new TransportError("server", `HTTP ${response.status}`, {
                status: response.status,
            });
        }
        let body = null;
        try {
            body = await response.json();
        } catch {
            throw new TransportError("server", "invalid response");
        }
        if (body.error) {
            if (isSessionError(body.error)) {
                throw new TransportError("session", body.error.message);
            }
            throw new TransportError(
                "server",
                body.error.data?.message || body.error.message
            );
        }
        const result = body.result;
        if (result && result.error && result.error.code) {
            throw new TransportError("call", result.error.message, {
                code: result.error.code,
                serverMessage: result.error.message,
            });
        }
        return result;
    }

    /** The multipart upload of one photo or signature (/mi-dia/api/blob). */
    async postBlob(fields, bytes, type, {timeout = BLOB_TIMEOUT} = {}) {
        const form = new FormData();
        for (const [key, value] of Object.entries(fields)) {
            if (value !== undefined && value !== null) {
                form.append(
                    key,
                    typeof value === "object" ? JSON.stringify(value) : String(value)
                );
            }
        }
        form.append("csrf_token", this.getCsrfToken());
        form.append(
            "file",
            new Blob([bytes], {type}),
            fields.kind === "photo" ? "foto.jpg" : "firma.png"
        );
        const response = await this._fetch(
            "/mi-dia/api/blob",
            {
                method: "POST",
                credentials: "same-origin",
                cache: "no-store",
                redirect: "manual",
                body: form,
            },
            timeout
        );
        if (
            response.type === "opaqueredirect" ||
            response.status === 0 ||
            response.redirected ||
            [301, 302, 303, 307, 308, 401].includes(response.status)
        ) {
            throw new TransportError("session", "session");
        }
        if (response.status === 400) {
            // Community answers 400 when the CSRF token no longer matches the session.
            throw new TransportError("csrf", "csrf");
        }
        if (response.status === 413) {
            // A plain 413 (a proxy refusing the size): the same as the
            // server's «too_large»; the file stays on the phone.
            return {
                id: fields.id,
                state: "rejected",
                code: "too_large",
                message: String(_t("The file is too large.")),
                data: null,
            };
        }
        if (response.ok && isHtml(response)) {
            // A page instead of an answer: the login page, the session ended.
            throw new TransportError("session", "session");
        }
        if (!response.ok) {
            throw new TransportError("server", `HTTP ${response.status}`, {
                status: response.status,
            });
        }
        let body = null;
        try {
            body = await response.json();
        } catch {
            throw new TransportError("server", "invalid response");
        }
        if (body && body.error && body.error.code) {
            throw new TransportError("call", body.error.message, {
                code: body.error.code,
                serverMessage: body.error.message,
            });
        }
        return body;
    }
}
