/**
 * A fake server that follows the day screen API of spec section R
 * (/mi-dia/session, /mi-dia/api/day, /products, /sync, /blob), with the
 * spec's common test data for ANA (acceptance tests, "Common data"). Its
 * answers have the shapes the real server sends (section R as settled in
 * issue #335): materials by the phone's reference, the user's own intervals,
 * results with null code and message when applied. It keeps every change it
 * receives by (user, change id) and answers a change received again with
 * `duplicate` (R85). It never opens a network connection.
 */

import {sha256Hex} from "./day_test_helpers.esm";

export const ANA = {id: 7, name: "Ana Rosario", tz: "America/Santo_Domingo"};
export const LUIS = {id: 8, name: "Luis Batista", tz: "America/Santo_Domingo"};
export const DB = "hoot_db";

// Line ids of the worksheet WT copied on O1 (101), O2 (102) and O5 (105).
export function wtLines(orderId) {
    const base = orderId * 10;
    const opt = (n) => orderId * 100 + 40 + n; // LINE.LIMPIO, SUCIO, DANADO
    const line = (n, kind, label, extra = {}) => ({
        id: base + n,
        sequence: n * 10,
        kind,
        label,
        help: "",
        required: false,
        min: null,
        max: null,
        digits: 0,
        unit: "",
        max_length: 500,
        options: [],
        photo_min: 1,
        photo_max: 3,
        condition: null,
        answer: null,
        version: 0,
        ...extra,
    });
    return [
        line(1, "section", "Inspección"),
        line(2, "yes_no", "¿El equipo enciende?", {required: true}),
        line(3, "number", "Presión de refrigerante", {
            required: true,
            min: 0,
            max: 600,
            digits: 1,
            unit: "psi",
        }),
        line(4, "choice", "Estado del filtro", {
            required: true,
            options: [
                {id: opt(1), label: "Limpio"},
                {id: opt(2), label: "Sucio"},
                {id: opt(3), label: "Dañado"},
            ],
        }),
        line(5, "photo", "Foto del filtro dañado", {
            required: true,
            photo_min: 1,
            photo_max: 3,
            condition: {line_id: base + 4, option_id: opt(3)},
        }),
        line(6, "text", "Observaciones", {max_length: 500}),
    ];
}

export const LINE = {
    Q1: (o) => o * 10 + 2,
    Q2: (o) => o * 10 + 3,
    Q3: (o) => o * 10 + 4,
    Q4: (o) => o * 10 + 5,
    Q5: (o) => o * 10 + 6,
    LIMPIO: (o) => o * 100 + 41,
    SUCIO: (o) => o * 100 + 42,
    DANADO: (o) => o * 100 + 43,
};

function order(id, name, extra = {}) {
    return {
        id,
        name,
        company: "Climatización Ejemplo SRL",
        section: "today",
        role: "assigned",
        scheduled_start: "2027-03-15T13:00:00Z",
        type: "Mantenimiento A/C",
        location: {
            name: "Farmacia Los Pinos",
            street: "Calle Duarte 25",
            city: "Santiago de los Caballeros",
            directions_url:
                "https://www.google.com/maps/dir/?api=1&destination=19.4517,-70.697",
            call_url: "tel:8095550101",
        },
        instructions: "Llevar escalera\nLlamar antes",
        notes: "",
        worksheet: {
            template: "Mantenimiento de aire acondicionado",
            lines: wtLines(id),
        },
        materials: [],
        intervals: [],
        signature_capture: true,
        signature_required: true,
        signature: null,
        blockers: [],
        rejected: [],
        ...extra,
    };
}

export function anaOrders() {
    return [
        order(101, "OS-0101"),
        order(102, "OS-0102", {
            scheduled_start: "2027-03-15T15:00:00Z",
            location: {
                name: "Colmado Doña Rosa",
                street: "Av. Estrella Sadhalá 300",
                city: "Santiago de los Caballeros",
                directions_url:
                    "https://www.google.com/maps/dir/?api=1&destination=Av.+Estrella+Sadhal%C3%A1+300%2C+Santiago+de+los+Caballeros",
                call_url: null,
            },
        }),
        order(105, "OS-0105", {
            scheduled_start: "2027-03-15T17:00:00Z",
            role: "support",
        }),
        order(104, "OS-0104", {
            section: "late",
            scheduled_start: "2027-03-14T14:00:00Z",
            type: "Instalación",
            worksheet: {
                template: "Revisión eléctrica",
                lines: [
                    {
                        ...wtLines(104)[1],
                        id: 1041,
                        label: "¿Tiene conexión a tierra?",
                    },
                ],
            },
        }),
    ];
}

function jsonResponse(body, status = 200) {
    return {
        ok: status >= 200 && status < 300,
        status,
        type: "basic",
        redirected: false,
        headers: new Headers({"Content-Type": "application/json"}),
        json: async () => JSON.parse(JSON.stringify(body)),
    };
}

export class FakeDayServer {
    constructor({user = ANA, db = DB, orders = anaOrders(), clock} = {}) {
        this.user = user;
        this.db = db;
        this.orders = orders;
        this.clock = clock;
        this.settings = {
            location_mode: "events",
            signer_id_mode: "name",
            photo_notice:
                "Fotografíe solo el equipo y el trabajo realizado. Evite que aparezcan personas o documentos personales.",
            signature_statement:
                "Con mi firma confirmo que se realizó el servicio descrito arriba.",
        };
        this.products = [
            {id: 1, name: "Filtro de aire 20x25", code: "FIL-2025", uom: "Unidades"},
            {id: 2, name: "Gas refrigerante R-410A", code: "GAS-410", uom: "kg"},
        ];
        /** Every request, in order: {route, params|fields, at}. */
        this.requests = [];
        /** Changes received, by "uid:id": {change, result}. */
        this.received = new Map();
        this.applied = [];
        this.failures = [];
        this.sessionExpired = false;
        this.callError = null;
        this.corruptBlobs = 0;
        this.attachmentSeq = 9000;
        this.recordSeq = 500;
        /** Attachment id of each photo received, by change id. */
        this.photoAttachments = new Map();
        this.hang = false;
    }

    /**
     * The next `count` requests fail with `mode`: "network", "500", "timeout",
     * "413" (a plain answer of a proxy that refuses the size), "html" (a page
     * instead of JSON, as a login page) or "redirect" (to the login page).
     */
    failNext(count, mode = "network") {
        for (let i = 0; i < count; i++) {
            this.failures.push(mode);
        }
    }

    now() {
        return this.clock ? this.clock.now() : Date.parse("2027-03-15T12:00:00Z");
    }

    serverTime() {
        return new Date(this.now()).toISOString().replace(/\.\d{3}Z$/, "Z");
    }

    routeRequests(route) {
        return this.requests.filter((r) => r.route === route);
    }

    async fetch(url, init = {}) {
        const route = String(url)
            .replace(/^https?:\/\/[^/]+/, "")
            .split("?")[0];
        let params = null;
        let fields = null;
        if (init.body instanceof FormData) {
            fields = {};
            for (const [key, value] of init.body.entries()) {
                fields[key] = value;
            }
        } else if (init.body) {
            params = JSON.parse(init.body).params;
        }
        const request = {route, params, fields, at: this.now()};
        this.requests.push(request);
        const failure = this.failures.shift();
        if (failure === "network") {
            throw new TypeError("Failed to fetch");
        }
        if (failure === "500") {
            return jsonResponse({message: "Internal Server Error"}, 500);
        }
        if (failure === "413" || failure === "html") {
            const status = failure === "413" ? 413 : 200;
            return {
                ok: status === 200,
                status,
                type: "basic",
                redirected: false,
                headers: new Headers({"Content-Type": "text/html; charset=utf-8"}),
                json: async () => {
                    throw new SyntaxError("Unexpected token '<'");
                },
                text: async () => "<html><body>…</body></html>",
            };
        }
        if (failure === "redirect") {
            return {ok: false, status: 0, type: "opaqueredirect", redirected: false};
        }
        if (failure === "timeout" || this.hang) {
            return new Promise((resolve, reject) => {
                init.signal?.addEventListener("abort", () =>
                    reject(new DOMException("aborted", "AbortError"))
                );
            });
        }
        if (this.sessionExpired) {
            if (fields) {
                return {
                    ok: false,
                    status: 0,
                    type: "opaqueredirect",
                    redirected: false,
                };
            }
            return jsonResponse({
                jsonrpc: "2.0",
                id: null,
                error: {
                    code: 100,
                    message: "Odoo Session Expired",
                    data: {
                        name: "odoo.http.SessionExpiredException",
                        message: "Session expired",
                    },
                },
            });
        }
        if (fields) {
            return jsonResponse(await this.blob(fields));
        }
        const result = await this.jsonRoute(route, params);
        return jsonResponse({jsonrpc: "2.0", id: 1, result});
    }

    async jsonRoute(route, params) {
        if (route === "/mi-dia/session") {
            return {db: this.db, uid: this.user.id, csrf_token: "csrf-of-the-test"};
        }
        if (this.callError && route.startsWith("/mi-dia/api/")) {
            return {error: this.callError};
        }
        if (route === "/mi-dia/api/day") {
            return {
                server_time: this.serverTime(),
                user: this.user,
                settings: this.settings,
                orders: JSON.parse(JSON.stringify(this.orders)),
            };
        }
        if (route === "/mi-dia/api/products") {
            return this.products;
        }
        if (route === "/mi-dia/api/sync") {
            const results = params.changes.map((change) => this.applyChange(change));
            return {
                server_time: this.serverTime(),
                offset_seconds: Math.round(
                    (this.now() - Date.parse(params.device_time)) / 1000
                ),
                results,
            };
        }
        throw new Error(`fake server: no route ${route}`);
    }

    findOrder(id) {
        return this.orders.find((o) => o.id === id);
    }

    findLine(order, lineId) {
        return order?.worksheet?.lines.find((l) => l.id === lineId);
    }

    remember(change, result) {
        this.received.set(`${this.user.id}:${change.id}`, {change, result});
        if (result.state === "applied") {
            this.applied.push(change);
        }
        return result;
    }

    applyChange(change) {
        const key = `${this.user.id}:${change.id}`;
        if (this.received.has(key)) {
            return {...this.received.get(key).result, state: "duplicate"};
        }
        const order = this.findOrder(change.order_id);
        const reject = (code, message) =>
            this.remember(change, {
                id: change.id,
                state: "rejected",
                code,
                message,
                data: null,
            });
        let data = {};
        if (!order) {
            return reject("not_own_order", "Esta orden no está asignada a usted.");
        }
        if (change.kind === "answer") {
            const line = this.findLine(order, change.payload.line_id);
            if (!line) {
                return reject(
                    "unknown_line",
                    "La hoja de trabajo de esta orden cambió; esta respuesta ya no tiene pregunta."
                );
            }
            const value = change.payload.value;
            if (
                line.kind === "number" &&
                value !== null &&
                (value < line.min || value > line.max)
            ) {
                return reject(
                    "invalid_value",
                    `El valor debe estar entre ${line.min} y ${line.max} ${line.unit}.`
                );
            }
            const keyName = {
                yes_no: "yes_no",
                number: "number",
                text: "text",
                choice: "option_id",
            }[line.kind];
            line.answer = value === null ? null : {[keyName]: value};
            line.version++;
            data = {line_id: line.id, version: line.version};
        } else if (change.kind === "notes") {
            order.notes = change.payload.text;
        } else if (change.kind === "material_add") {
            const product = this.products.find(
                (p) => p.id === change.payload.product_id
            );
            order.materials.push({
                id: change.payload.material,
                product_id: product ? product.id : null,
                name: product ? product.name : change.payload.description,
                code: product ? product.code : "",
                quantity: change.payload.quantity,
                uom: product ? product.uom : "Unidades",
                mine: true,
            });
            data = {material_id: ++this.recordSeq, added: true};
        } else if (change.kind === "material_remove") {
            order.materials = order.materials.filter(
                (m) => m.id !== change.payload.material
            );
        } else if (change.kind === "timer_start") {
            order.intervals.push({
                id: ++this.recordSeq,
                start: change.device_time,
                stop: null,
                state: "running",
            });
        } else if (change.kind === "timer_stop") {
            const running = order.intervals.find((i) => !i.stop);
            if (running) {
                running.stop = change.device_time;
                running.state = "logged";
            }
        } else if (change.kind === "photo_remove") {
            const line = this.findLine(order, change.payload.line_id);
            // An attachment id, or the change id of a photo the server has.
            const photo =
                this.photoAttachments.get(change.payload.photo) ?? change.payload.photo;
            if (line?.answer?.photos) {
                line.answer.photos = line.answer.photos.filter((p) => p.id !== photo);
            }
        } else if (change.kind === "complete") {
            if (this.blockComplete) {
                return reject("blocked", this.blockComplete);
            }
            order.section = "done";
        }
        return this.remember(change, {
            id: change.id,
            state: "applied",
            code: null,
            message: null,
            data,
        });
    }

    async blob(fields) {
        const key = `${this.user.id}:${fields.id}`;
        if (this.received.has(key)) {
            return {...this.received.get(key).result, state: "duplicate"};
        }
        const bytes = await fields.file.arrayBuffer();
        let hash = sha256Hex(bytes);
        if (this.corruptBlobs > 0) {
            this.corruptBlobs--;
            hash = "0".repeat(64);
        }
        const change = {
            id: fields.id,
            seq: Number(fields.seq),
            order_id: Number(fields.order_id),
            kind: fields.kind,
            fields,
        };
        if (hash !== fields.sha256) {
            // Not remembered: the phone sends the file again (R85).
            return {
                id: fields.id,
                state: "rejected",
                code: "corrupt",
                message: "El archivo llegó dañado; se enviará de nuevo.",
                data: null,
            };
        }
        const order = this.findOrder(change.order_id);
        if (!order) {
            return this.remember(change, {
                id: fields.id,
                state: "rejected",
                code: "not_own_order",
                message: "Esta orden no está asignada a usted.",
                data: null,
            });
        }
        let data = null;
        if (fields.kind === "photo") {
            const attachmentId = ++this.attachmentSeq;
            const line = this.findLine(order, Number(fields.line_id));
            line.answer = line.answer || {photos: []};
            line.answer.photos.push({
                id: attachmentId,
                url: `/web/image/${attachmentId}`,
            });
            line.version++;
            this.photoAttachments.set(fields.id, attachmentId);
            data = {
                line_id: line.id,
                attachment_id: attachmentId,
                url: `/web/image/${attachmentId}`,
                version: line.version,
            };
        } else {
            const signatureId = ++this.recordSeq;
            order.signature = {
                id: signatureId,
                state: "valid",
                signer_name: fields.signer_name,
                captured_at: fields.device_time,
                summary_sha256: fields.summary_sha256,
                superseded_reason: null,
            };
            data = {signature_id: signatureId};
        }
        return this.remember(change, {
            id: fields.id,
            state: "applied",
            code: null,
            message: null,
            data,
        });
    }
}
