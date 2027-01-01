/**
 * The day screen's view of the technician's day: the snapshot downloaded from
 * the server with the changes kept on the phone replayed over it (spec R92),
 * and the checks, blockers and formats the phone applies itself (R2, R8, R19,
 * R23, R46, R54, R75). Pure functions: no storage, no network.
 */

import {_t} from "@web/core/l10n/translation";
import {sprintf} from "@web/core/utils/strings";

/** Fills %(name)s placeholders of a translated text. */
function fmt(template, values) {
    return sprintf(String(template), values);
}

// --- Formats (R2) ------------------------------------------------------------

function zonedParts(iso, tz) {
    const parts = {};
    const formatter = new Intl.DateTimeFormat("en-GB", {
        timeZone: tz || "UTC",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        hourCycle: "h23",
    });
    for (const part of formatter.formatToParts(new Date(iso))) {
        parts[part.type] = part.value;
    }
    return parts;
}

/** HH:MM, 24 h, in the technician's time zone (R1, R2). */
export function formatTime(iso, tz) {
    if (!iso) {
        return "";
    }
    const parts = zonedParts(iso, tz);
    return `${parts.hour}:${parts.minute}`;
}

/** DD/MM/AAAA in the technician's time zone (R1, R2). */
export function formatDate(iso, tz) {
    if (!iso) {
        return "";
    }
    const parts = zonedParts(iso, tz);
    return `${parts.day}/${parts.month}/${parts.year}`;
}

/** «1 h 15 min» (R69). */
export function formatDuration(minutes) {
    const total = Math.max(0, Math.round(minutes));
    const hours = Math.floor(total / 60);
    const rest = total % 60;
    if (!hours) {
        return `${rest} min`;
    }
    return rest ? `${hours} h ${rest} min` : `${hours} h`;
}

/** R3: the singular text when the count is 1, else the plural with %(n)s. */
export function plural(count, singular, pluralText) {
    return count === 1 ? String(singular) : fmt(pluralText, {n: count});
}

/** A number as the messages write it: a dot for decimals, no trailing zeros. */
export function formatPlainNumber(value) {
    return String(Number(value));
}

/** A number with the question's decimals and unit (the report's «245.5 psi»). */
export function formatNumber(value, digits = 0, unit = "") {
    const text = Number(value).toFixed(Math.max(0, digits || 0));
    return unit ? `${text} ${unit}` : text;
}

// --- Checks (R19, R54) -----------------------------------------------------

/** Half-up rounding on the decimal text of the number, as the server does. */
export function roundHalfUp(value, digits = 0) {
    const sign = value < 0 ? -1 : 1;
    const shifted = Math.round(Number(`${Math.abs(value)}e${digits}`));
    return sign * Number(`${shifted}e-${digits}`);
}

function withUnit(text, unit) {
    return unit ? `${text} ${unit}` : text;
}

function numberError(line, value) {
    const hasMin = line.min !== null && line.min !== undefined && line.min !== false;
    const hasMax = line.max !== null && line.max !== undefined && line.max !== false;
    const unit = line.unit || "";
    if (hasMin && hasMax && (value < line.min || value > line.max)) {
        return fmt(
            unit
                ? _t("The value must be between %(min)s and %(max)s %(unit)s.")
                : _t("The value must be between %(min)s and %(max)s."),
            {min: formatPlainNumber(line.min), max: formatPlainNumber(line.max), unit}
        );
    }
    if (hasMin && !hasMax && value < line.min) {
        return fmt(
            unit
                ? _t("The value must be at least %(min)s %(unit)s.")
                : _t("The value must be at least %(min)s."),
            {min: formatPlainNumber(line.min), unit}
        );
    }
    if (hasMax && !hasMin && value > line.max) {
        return fmt(
            unit
                ? _t("The value must be at most %(max)s %(unit)s.")
                : _t("The value must be at most %(max)s."),
            {max: formatPlainNumber(line.max), unit}
        );
    }
    return null;
}

/**
 * Checks a value typed or tapped on the phone for a worksheet line.
 * Returns {value, error}: `value` is what is sent (null = no answer).
 */
export function validateAnswer(line, raw) {
    if (raw === null || raw === undefined) {
        return {value: null, error: null};
    }
    switch (line.kind) {
        case "yes_no":
            if (raw === "yes" || raw === "no") {
                return {value: raw, error: null};
            }
            return {
                value: null,
                error: String(
                    _t("The chosen option does not belong to this question.")
                ),
            };
        case "number": {
            const text = String(raw).trim();
            if (!text) {
                return {value: null, error: null};
            }
            if (!/^[-+]?(\d+\.?\d*|\.\d+)$/.test(text)) {
                return {
                    value: null,
                    error: String(_t("Enter a number; use a dot for decimals.")),
                };
            }
            const value = roundHalfUp(Number(text), line.digits || 0);
            if (!Number.isFinite(value)) {
                return {
                    value: null,
                    error: String(_t("Enter a number; use a dot for decimals.")),
                };
            }
            return {value, error: numberError(line, value)};
        }
        case "text": {
            const value = String(raw).trim();
            if (!value) {
                return {value: null, error: null};
            }
            const length = Array.from(value).length;
            const max = line.max_length || 500;
            if (length > max) {
                return {
                    value,
                    error: fmt(
                        _t("The text has %(n)s characters; the maximum is %(max)s."),
                        {
                            n: length,
                            max,
                        }
                    ),
                };
            }
            return {value, error: null};
        }
        case "choice": {
            const id = Number(raw);
            if ((line.options || []).some((option) => option.id === id)) {
                return {value: id, error: null};
            }
            return {
                value: null,
                error: String(
                    _t("The chosen option does not belong to this question.")
                ),
            };
        }
        default:
            return {value: null, error: null};
    }
}

// --- Answers and visibility (R8) ---------------------------------------------

/** The answer of a line as a plain value (yes/no, number, text, option id). */
export function answerValue(line) {
    const answer = line.answer;
    if (answer === null || answer === undefined || answer === false) {
        return null;
    }
    if (typeof answer !== "object") {
        return answer;
    }
    for (const key of ["yes_no", "number", "text", "option_id"]) {
        if (
            answer[key] !== undefined &&
            answer[key] !== null &&
            answer[key] !== false
        ) {
            return answer[key];
        }
    }
    return null;
}

export function linePhotos(line) {
    return (line.answer && line.answer.photos) || [];
}

export function isAnswered(line) {
    if (line.kind === "photo") {
        return linePhotos(line).length > 0;
    }
    return answerValue(line) !== null;
}

/** Map line id -> visible, in sequence (a condition refers to an earlier line). */
export function lineVisibility(lines) {
    const visible = new Map();
    const byId = new Map(lines.map((line) => [line.id, line]));
    for (const line of [...lines].sort(
        (a, b) => (a.sequence ?? 0) - (b.sequence ?? 0)
    )) {
        const condition = line.condition;
        if (!condition) {
            visible.set(line.id, true);
            continue;
        }
        const source = byId.get(condition.line_id);
        if (!source || !visible.get(source.id)) {
            visible.set(line.id, false);
            continue;
        }
        const value = answerValue(source);
        if (condition.yes_no) {
            visible.set(line.id, value === condition.yes_no);
        } else {
            visible.set(
                line.id,
                value !== null && Number(value) === Number(condition.option_id)
            );
        }
    }
    return visible;
}

export function visibleLines(order) {
    const lines = order.worksheet?.lines || [];
    const visible = lineVisibility(lines);
    return lines
        .filter((line) => visible.get(line.id))
        .sort((a, b) => (a.sequence ?? 0) - (b.sequence ?? 0));
}

// --- Blockers, progress and status (R23, R46, R53, R75, R76) ---------------

const PHONE_CODES = new Set([
    "worksheet_missing",
    "worksheet_photos",
    "signature_missing",
]);

export function hasValidSignature(order) {
    return Boolean(
        order.signature &&
            order.signature.state !== "superseded" &&
            !order.signatureSuperseded
    );
}

export function orderBlockers(order) {
    const blockers = [];
    for (const line of visibleLines(order)) {
        if (!line.required || line.kind === "section") {
            continue;
        }
        if (line.kind === "photo") {
            const count = linePhotos(line).length;
            const min = line.photo_min || 1;
            if (count < min) {
                blockers.push({
                    code: "worksheet_photos",
                    message: fmt(
                        _t("%(question)s: has %(n)s of %(min)s required photos."),
                        {
                            question: line.label,
                            n: count,
                            min,
                        }
                    ),
                });
            }
        } else if (!isAnswered(line)) {
            blockers.push({
                code: "worksheet_missing",
                message: fmt(_t("Missing answer: %(question)s"), {
                    question: line.label,
                }),
            });
        }
    }
    if (order.signature_required && !hasValidSignature(order)) {
        blockers.push({
            code: "signature_missing",
            message: String(_t("The customer's signature is missing.")),
        });
    }
    for (const blocker of order.blockers || []) {
        if (!PHONE_CODES.has(blocker.code)) {
            blockers.push(blocker);
        }
    }
    return blockers;
}

export function orderProgress(order) {
    let total = 0;
    let answered = 0;
    for (const line of visibleLines(order)) {
        if (!line.required || line.kind === "section") {
            continue;
        }
        total++;
        const done =
            line.kind === "photo"
                ? linePhotos(line).length >= (line.photo_min || 1)
                : isAnswered(line);
        answered += done ? 1 : 0;
    }
    return {answered, total};
}

export function runningInterval(order) {
    return (order.intervals || []).find((interval) => !interval.stop) || null;
}

export function isDone(order) {
    return (
        order.section === "done" ||
        order.section === "completed" ||
        Boolean(order.completed)
    );
}

export function orderStatus(order) {
    if ((order.rejectedEntries || []).length) {
        return String(_t("Changes not applied"));
    }
    if (isDone(order)) {
        return String(_t("Completed"));
    }
    if (order.completionQueued) {
        return String(_t("Completed — to be sent"));
    }
    if ((order.intervals || []).length) {
        return String(_t("In progress"));
    }
    return String(_t("Not started"));
}

// --- Replay of the changes kept on the phone (R92) ------------------------

function clone(value) {
    return JSON.parse(JSON.stringify(value));
}

const AFTER_SIGNATURE_KINDS = new Set([
    "answer",
    "photo",
    "photo_remove",
    "material_add",
    "material_remove",
    "notes",
    "timer_start",
    "timer_stop",
]);

function answerFor(line, value) {
    if (value === null || value === undefined) {
        return null;
    }
    const key = {yes_no: "yes_no", number: "number", text: "text", choice: "option_id"}[
        line.kind
    ];
    return key ? {[key]: value} : null;
}

function applyChange(order, change, {unsent, products}) {
    const lines = order.worksheet?.lines || [];
    const payload = change.payload || {};
    const findLine = (id) => lines.find((line) => line.id === id);
    switch (change.kind) {
        case "answer": {
            const line = findLine(payload.line_id);
            if (line) {
                line.answer = answerFor(line, payload.value);
                line.unsent = unsent;
            }
            break;
        }
        case "photo": {
            const line = findLine(payload.line_id);
            if (line) {
                const photos = linePhotos(line).filter(
                    (photo) => photo.client_id !== change.id
                );
                photos.push({id: change.id, client_id: change.id, local: true, unsent});
                line.answer = {photos};
                line.unsent = line.unsent || unsent;
            }
            break;
        }
        case "photo_remove": {
            const line = findLine(payload.line_id);
            if (line) {
                const photos = linePhotos(line).filter(
                    (photo) =>
                        photo.id !== payload.photo && photo.client_id !== payload.photo
                );
                line.answer = {photos};
                line.unsent = line.unsent || unsent;
            }
            break;
        }
        case "notes":
            order.notes = payload.text || "";
            order.notesUnsent = unsent;
            break;
        case "material_add": {
            const product = products.find((p) => p.id === payload.product_id);
            order.materials = (order.materials || []).filter(
                (m) => m.id !== payload.material
            );
            order.materials.push({
                id: payload.material,
                product_id: payload.product_id || false,
                name: product ? product.name : payload.description,
                quantity: payload.quantity,
                uom: product ? product.uom : String(_t("Units")),
                unsent,
                mine: true,
            });
            break;
        }
        case "material_remove":
            order.materials = (order.materials || []).filter(
                (m) => m.id !== payload.material
            );
            break;
        case "timer_start":
            for (const interval of order.intervals || []) {
                if (!interval.stop) {
                    interval.stop = change.device_time;
                }
            }
            order.intervals = [
                ...(order.intervals || []),
                {start: change.device_time, stop: null, unsent},
            ];
            break;
        case "timer_stop":
            for (const interval of order.intervals || []) {
                if (!interval.stop) {
                    interval.stop = change.device_time;
                }
            }
            break;
        case "signature":
            order.signature = {
                state: "valid",
                signer_name: payload.signer_name,
                captured_at: change.device_time,
                local: true,
                unsent,
            };
            order.signatureSeq = change.seq;
            order.signatureSuperseded = false;
            break;
        case "complete":
            if (unsent) {
                order.completionQueued = true;
            }
            break;
    }
    if (
        AFTER_SIGNATURE_KINDS.has(change.kind) &&
        order.signatureSeq !== undefined &&
        change.seq > order.signatureSeq
    ) {
        order.signatureSuperseded = true;
    }
}

function sectionSort(a, b) {
    return (
        String(a.scheduled_start || "").localeCompare(
            String(b.scheduled_start || "")
        ) ||
        (a.sequence ?? 0) - (b.sequence ?? 0) ||
        String(a.name).localeCompare(String(b.name))
    );
}

/**
 * The day as shown: the snapshot, then the confirmed changes not yet in a
 * snapshot, then the unsent ones, in sequence order.
 */
export function buildDay({
    snapshot,
    applied = [],
    outbox = [],
    rejected = [],
    products = [],
    signatureSeqs = {},
}) {
    const orders = clone(snapshot?.orders || []);
    const byId = new Map(orders.map((order) => [order.id, order]));
    for (const order of orders) {
        if (signatureSeqs[order.id] !== undefined && order.signature) {
            order.signatureSeq = signatureSeqs[order.id];
        }
        if (order.signature && order.signature.state === "superseded") {
            order.signatureSuperseded = true;
        }
    }
    const replay = [
        ...applied.map((change) => [change, false]),
        ...outbox.map((change) => [change, true]),
    ].sort((a, b) => a[0].seq - b[0].seq);
    for (const [change, unsent] of replay) {
        const order = byId.get(change.order_id);
        if (order) {
            applyChange(order, change, {unsent, products});
        }
    }
    for (const order of orders) {
        order.rejectedEntries = rejected.filter((entry) => entry.order_id === order.id);
        order.pendingCount = outbox.filter(
            (change) => change.order_id === order.id
        ).length;
    }
    const today = orders
        .filter((o) => o.section === "today" && !isDone(o))
        .sort(sectionSort);
    const late = orders
        .filter((o) => o.section === "late" && !isDone(o))
        .sort(sectionSort);
    const done = orders.filter((o) => isDone(o)).sort(sectionSort);
    return {
        orders,
        today,
        late,
        done,
        pendingCount: outbox.length,
        companies: new Set(orders.map((o) => o.company)).size,
    };
}

// --- Signature summary (R69, R71) -------------------------------------------

/** JSON with sorted keys and no insignificant spaces (R71). */
export function canonicalJson(value) {
    if (Array.isArray(value)) {
        return `[${value.map((item) => canonicalJson(item ?? null)).join(",")}]`;
    }
    if (value && typeof value === "object") {
        const keys = Object.keys(value)
            .filter((key) => value[key] !== undefined)
            .sort();
        return `{${keys.map((key) => `${JSON.stringify(key)}:${canonicalJson(value[key])}`).join(",")}}`;
    }
    return JSON.stringify(value ?? null);
}

export function answerText(line) {
    if (line.kind === "photo") {
        const n = linePhotos(line).length;
        return plural(n, _t("1 photo"), _t("%(n)s photos"));
    }
    const value = answerValue(line);
    if (value === null) {
        return "";
    }
    if (line.kind === "yes_no") {
        return String(value === "yes" ? _t("Yes") : _t("No"));
    }
    if (line.kind === "number") {
        return formatNumber(value, line.digits, line.unit);
    }
    if (line.kind === "choice") {
        return (
            (line.options || []).find((option) => option.id === Number(value))?.label ||
            ""
        );
    }
    return String(value);
}

export function intervalMinutes(order, nowIso) {
    let ms = 0;
    for (const interval of order.intervals || []) {
        const stop = interval.stop || nowIso;
        ms += Math.max(0, Date.parse(stop) - Date.parse(interval.start));
    }
    return ms / 60000;
}

/** What the customer sees before signing, and what the hash covers (R69). */
export function signatureSummary(
    order,
    {tz, nowIso, statement, signerName, signerIdNumber}
) {
    const summary = {
        order: order.name,
        date: formatDate(nowIso, tz),
        location: [order.location?.name, order.location?.street, order.location?.city]
            .filter(Boolean)
            .join(", "),
        lines: visibleLines(order)
            .filter((line) => line.kind !== "section" && isAnswered(line))
            .map((line) => ({question: line.label, answer: answerText(line)})),
        materials: (order.materials || []).map((m) => ({
            name: m.name,
            quantity: m.quantity,
            uom: m.uom || "",
        })),
        total_time: formatDuration(intervalMinutes(order, nowIso)),
        statement,
        signer_name: signerName,
    };
    if (signerIdNumber) {
        summary.signer_id_number = signerIdNumber;
    }
    return summary;
}

// --- Products (R65) ---------------------------------------------------------

/** «Street, City» of an order's address, leaving out the empty parts. */
export function addressText(location) {
    return [location?.street, location?.city].filter(Boolean).join(", ");
}

export function normalizeSearch(text) {
    return String(text || "")
        .normalize("NFD")
        .replace(/[\u0300-\u036f]/g, "")
        .toLowerCase()
        .trim();
}

export function searchProducts(products, query, limit = 30) {
    const needle = normalizeSearch(query);
    if (!needle) {
        return [];
    }
    return products
        .filter(
            (product) =>
                normalizeSearch(product.name).includes(needle) ||
                normalizeSearch(product.code).includes(needle)
        )
        .slice(0, limit);
}
