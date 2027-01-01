import {describe, expect, test} from "@odoo/hoot";

import {
    buildDay,
    canonicalJson,
    formatDate,
    formatDuration,
    formatTime,
    lineVisibility,
    orderBlockers,
    orderProgress,
    orderStatus,
    plural,
    roundHalfUp,
    searchProducts,
    validateAnswer,
} from "@fieldservice_worker_day/day_screen/model.esm";
import {
    LINE,
    anaOrders,
    wtLines,
} from "@fieldservice_worker_day/../tests/helpers/fake_day_server.esm";
import {sha256Hex} from "@fieldservice_worker_day/../tests/helpers/day_test_helpers.esm";
import {useDayScreenSpanish} from "@fieldservice_worker_day/../tests/helpers/catalogue_es.esm";

useDayScreenSpanish();

const TZ = "America/Santo_Domingo";

function line(orderId, name) {
    return wtLines(orderId).find((l) => l.id === LINE[name](orderId));
}

function answered(lines, answers) {
    return lines.map((l) => (l.id in answers ? {...l, answer: answers[l.id]} : l));
}

describe("R8 visibility", () => {
    test("a conditional question is shown only for its expected option", () => {
        const lines = wtLines(101);
        expect(lineVisibility(lines).get(LINE.Q4(101))).toBe(false);
        const damaged = answered(lines, {
            [LINE.Q3(101)]: {option_id: LINE.DANADO(101)},
        });
        expect(lineVisibility(damaged).get(LINE.Q4(101))).toBe(true);
        const clean = answered(lines, {[LINE.Q3(101)]: {option_id: LINE.LIMPIO(101)}});
        expect(lineVisibility(clean).get(LINE.Q4(101))).toBe(false);
        expect(lineVisibility(clean).get(LINE.Q5(101))).toBe(true);
    });

    test("a question whose source is hidden is hidden, and a yes/no condition works", () => {
        const lines = [
            {id: 1, kind: "yes_no", condition: null, answer: {yes_no: "no"}},
            {
                id: 2,
                kind: "yes_no",
                condition: {line_id: 1, yes_no: "yes"},
                answer: {yes_no: "yes"},
            },
            {id: 3, kind: "text", condition: {line_id: 2, yes_no: "yes"}, answer: null},
        ];
        const visible = lineVisibility(lines);
        expect(visible.get(2)).toBe(false);
        expect(visible.get(3)).toBe(false);
    });
});

describe("R19 and R54: the same checks and messages as the server", () => {
    test("numbers are rounded half-up before the limits are checked", () => {
        const q2 = line(101, "Q2");
        expect(validateAnswer(q2, "600.04")).toEqual({value: 600, error: null});
        expect(validateAnswer(q2, "600.05").error).toBe(
            "El valor debe estar entre 0 y 600 psi."
        );
        expect(validateAnswer(q2, "12.35")).toEqual({value: 12.4, error: null});
        expect(validateAnswer(q2, "-1").error).toBe(
            "El valor debe estar entre 0 y 600 psi."
        );
        expect(validateAnswer(q2, "700").error).toBe(
            "El valor debe estar entre 0 y 600 psi."
        );
        expect(validateAnswer(q2, "  ")).toEqual({value: null, error: null});
        expect(roundHalfUp(2.675, 2)).toBe(2.68);
        expect(roundHalfUp(-2.5, 0)).toBe(-3);
    });

    test("one limit, and no unit", () => {
        const onlyMax = {kind: "number", min: null, max: 10, digits: 0, unit: ""};
        expect(validateAnswer(onlyMax, "11").error).toBe(
            "El valor debe ser como máximo 10."
        );
        const onlyMin = {kind: "number", min: 5, max: null, digits: 0, unit: "m"};
        expect(validateAnswer(onlyMin, "4").error).toBe(
            "El valor debe ser al menos 5 m."
        );
        expect(validateAnswer(onlyMin, "abc").error).toBe(
            "Escriba un número; use punto para los decimales."
        );
    });

    test("text is trimmed and limited to its maximum length", () => {
        const q5 = line(101, "Q5");
        expect(validateAnswer(q5, "  Ruido  ")).toEqual({value: "Ruido", error: null});
        expect(validateAnswer(q5, " ")).toEqual({value: null, error: null});
        expect(validateAnswer(q5, "x".repeat(501)).error).toBe(
            "El texto tiene 501 caracteres; el máximo es 500."
        );
        expect(validateAnswer(q5, "ñ".repeat(500)).error).toBe(null);
    });

    test("an option must belong to the question", () => {
        const q3 = line(101, "Q3");
        expect(validateAnswer(q3, LINE.SUCIO(101))).toEqual({
            value: LINE.SUCIO(101),
            error: null,
        });
        expect(validateAnswer(q3, 999).error).toBe(
            "La opción elegida no pertenece a esta pregunta."
        );
        expect(validateAnswer(line(101, "Q1"), "maybe").error).toBe(
            "La opción elegida no pertenece a esta pregunta."
        );
    });
});

describe("R23, R53, R75, R76: the blockers the phone knows", () => {
    test("missing answers, photos and signature, in sequence", () => {
        const [o1] = anaOrders();
        o1.worksheet.lines = answered(o1.worksheet.lines, {
            [LINE.Q3(101)]: {option_id: LINE.DANADO(101)},
        });
        expect(orderBlockers(o1)).toEqual([
            {
                code: "worksheet_missing",
                message: "Falta responder: ¿El equipo enciende?",
            },
            {
                code: "worksheet_missing",
                message: "Falta responder: Presión de refrigerante",
            },
            {
                code: "worksheet_photos",
                message: "Foto del filtro dañado: tiene 0 de 1 fotos obligatorias.",
            },
            {code: "signature_missing", message: "Falta la firma del cliente."},
        ]);
        expect(orderProgress(o1)).toEqual({answered: 1, total: 4});
    });

    test("a blocker the phone cannot check comes from the snapshot", () => {
        const [o1] = anaOrders();
        o1.signature = {state: "valid", signer_name: "Pedro Almonte"};
        o1.worksheet.lines = answered(o1.worksheet.lines, {
            [LINE.Q1(101)]: {yes_no: "yes"},
            [LINE.Q2(101)]: {number: 245.5},
            [LINE.Q3(101)]: {option_id: LINE.LIMPIO(101)},
        });
        expect(orderBlockers(o1)).toEqual([]);
        o1.blockers = [
            {
                code: "document_missing",
                message: "Falta el documento firmado por el cliente.",
            },
        ];
        expect(orderBlockers(o1)).toEqual(o1.blockers);
    });
});

describe("R92: the snapshot plus the unsent changes replayed over it", () => {
    test("answers, notes, materials, timer and completion are replayed", () => {
        const snapshot = {
            server_time: "2027-03-15T12:00:00Z",
            user: {tz: TZ},
            orders: anaOrders(),
        };
        const change = (seq, kind, payload, extra = {}) => ({
            id: `c${seq}`,
            seq,
            order_id: 101,
            kind,
            payload,
            device_time: "2027-03-15T12:01:00Z",
            ...extra,
        });
        const day = buildDay({
            snapshot,
            applied: [change(1, "answer", {line_id: LINE.Q1(101), value: "yes"})],
            outbox: [
                change(2, "answer", {line_id: LINE.Q2(101), value: 245.5}),
                change(3, "notes", {text: "Se limpió el filtro."}),
                change(4, "material_add", {material: "m1", product_id: 1, quantity: 2}),
                change(5, "timer_start", {}),
                change(6, "complete", {}),
            ],
            products: [
                {
                    id: 1,
                    name: "Filtro de aire 20x25",
                    code: "FIL-2025",
                    uom: "Unidades",
                },
            ],
        });
        const o1 = day.orders.find((o) => o.id === 101);
        const q1 = o1.worksheet.lines.find((l) => l.id === LINE.Q1(101));
        const q2 = o1.worksheet.lines.find((l) => l.id === LINE.Q2(101));
        expect(q1.answer).toEqual({yes_no: "yes"});
        expect(q1.unsent).toBe(false);
        expect(q2.answer).toEqual({number: 245.5});
        expect(q2.unsent).toBe(true);
        expect(o1.notes).toBe("Se limpió el filtro.");
        expect(o1.materials.map((m) => [m.name, m.quantity, m.unsent])).toEqual([
            ["Filtro de aire 20x25", 2, true],
        ]);
        expect(o1.intervals.length).toBe(1);
        expect(o1.completionQueued).toBe(true);
        expect(orderStatus(o1)).toBe("Completada — por enviar");
        expect(day.pendingCount).toBe(5);
        expect(day.today.map((o) => o.name)).toEqual(["OS-0101", "OS-0102", "OS-0105"]);
        expect(day.late.map((o) => o.name)).toEqual(["OS-0104"]);
    });

    test("R46 statuses", () => {
        const [o1] = anaOrders();
        expect(orderStatus(o1)).toBe("Por iniciar");
        o1.intervals = [{start: "2027-03-15T12:00:00Z", stop: null}];
        expect(orderStatus(o1)).toBe("En curso");
        o1.rejectedEntries = [{id: "x"}];
        expect(orderStatus(o1)).toBe("Con cambios no aplicados");
        o1.rejectedEntries = [];
        o1.section = "done";
        expect(orderStatus(o1)).toBe("Completada");
    });
});

describe("R2, R3, R69, R71: formats and the signed summary", () => {
    test("dates, times and durations", () => {
        expect(formatTime("2027-03-15T13:00:00Z", TZ)).toBe("09:00");
        expect(formatTime("2027-03-15T17:00:00Z", TZ)).toBe("13:00");
        expect(formatDate("2027-03-15T02:00:00Z", TZ)).toBe("14/03/2027");
        expect(formatDuration(75)).toBe("1 h 15 min");
        expect(formatDuration(45)).toBe("45 min");
        expect(formatDuration(120)).toBe("2 h");
    });

    test("singular when the count is 1", () => {
        expect(plural(1, "1 cambio", "%(n)s cambios")).toBe("1 cambio");
        expect(plural(3, "1 cambio", "%(n)s cambios")).toBe("3 cambios");
    });

    test("canonical JSON: sorted keys, no spaces, UTF-8; its SHA-256", () => {
        const text = canonicalJson({b: [1, {z: "ñ", a: null}], a: "Pedro Almonte"});
        expect(text).toBe('{"a":"Pedro Almonte","b":[1,{"a":null,"z":"ñ"}]}');
        expect(sha256Hex("abc")).toBe(
            "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
        );
    });

    test("R65: products found by name or reference, ignoring case and accents", () => {
        const products = [
            {id: 1, name: "Filtro de aire 20x25", code: "FIL-2025"},
            {id: 2, name: "Gas refrigerante R-410A", code: "GAS-410"},
            {id: 3, name: "Válvula de expansión", code: "VAL-1"},
        ];
        expect(searchProducts(products, "valvula").map((p) => p.id)).toEqual([3]);
        expect(searchProducts(products, "gas-4").map((p) => p.id)).toEqual([2]);
        expect(searchProducts(products, "FILTRO").map((p) => p.id)).toEqual([1]);
    });
});
