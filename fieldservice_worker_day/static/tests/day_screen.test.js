import {after, afterEach, describe, expect, getFixture, test} from "@odoo/hoot";
import {click, edit, queryAll, queryAllTexts, queryOne} from "@odoo/hoot-dom";
import {animationFrame} from "@odoo/hoot-mock";
import {patchWithCleanup} from "@web/../tests/web_test_helpers";
import {mountComponent} from "@web/env";

import {DayController} from "@fieldservice_worker_day/day_screen/controller.esm";
import {DayScreen} from "@fieldservice_worker_day/day_screen/components/day_screen.esm";
import {DeviceStore} from "@fieldservice_worker_day/day_screen/store.esm";
import {
    FakeDayServer,
    LINE,
} from "@fieldservice_worker_day/../tests/helpers/fake_day_server.esm";
import {
    ManualClock,
    makeTestPlatform,
    settle,
} from "@fieldservice_worker_day/../tests/helpers/day_test_helpers.esm";
import {useDayScreenSpanish} from "@fieldservice_worker_day/../tests/helpers/catalogue_es.esm";

useDayScreenSpanish();

const controllers = [];
afterEach(async () => {
    for (const ctl of controllers.splice(0)) {
        await ctl.stop();
    }
    window.location.hash = "";
});

async function mountDay({server, platform, clock, hash = ""} = {}) {
    clock ||= new ManualClock();
    server ||= new FakeDayServer({clock});
    platform ||= makeTestPlatform({server, clock});
    window.location.hash = hash;
    const ctl = new DayController({platform, boot: {app_version: "19.0.1.0.0"}});
    controllers.push(ctl);
    // A bare environment, as on the page: the screen uses no service, so the
    // test does not depend on the services other installed modules add.
    const app = await mountComponent(DayScreen, getFixture(), {
        env: {},
        props: {controller: ctl},
    });
    after(() => app.destroy());
    await ctl.idle();
    await animationFrame();
    return {ctl, server, platform, clock};
}

async function refresh(ctl) {
    await ctl.idle();
    await animationFrame();
}

describe("the day list (R44-R47, R94)", () => {
    test("today, late, times, role and the status line", async () => {
        await mountDay();
        expect(".o_fsm_day_status").toHaveText("Todo enviado");
        expect(queryAllTexts(".o_fsm_day_section_today .o_fsm_day_card_title")).toEqual(
            ["09:00 OS-0101", "11:00 OS-0102", "13:00 OS-0105"]
        );
        expect(
            ".o_fsm_day_section_today .o_fsm_day_card:eq(2) .o_fsm_day_role"
        ).toHaveText("Apoyo");
        expect(queryAllTexts(".o_fsm_day_section_late .o_fsm_day_card_title")).toEqual([
            "10:00 OS-0104",
        ]);
        expect(".o_fsm_day_card:first .o_fsm_day_progress").toHaveText("0/3");
        expect(".o_fsm_day_card:first .o_fsm_day_card_status").toHaveText(
            "Por iniciar"
        );
        const call = queryOne(".o_fsm_day_card:first a.o_fsm_day_call");
        expect(call.getAttribute("href")).toBe("tel:8095550101");
        const directions = queryOne(".o_fsm_day_card:first a.o_fsm_day_directions");
        expect(directions.getAttribute("target")).toBe("_blank");
        expect(queryAll(".o_fsm_day_card:eq(1) a.o_fsm_day_call")).toHaveLength(0);
    });

    test("R39, R87: an order that is not the technician's, by its address", async () => {
        await mountDay({hash: "#/orden/103"});
        expect(".o_fsm_day_not_own").toHaveText("Esta orden no está asignada a usted.");
    });
});

describe("answering on the phone (R52-R54, R80, R94)", () => {
    test("taps and typing are kept first, marked «Sin enviar», then sent", async () => {
        const {ctl, clock, server} = await mountDay({hash: "#/orden/102"});
        server.failNext(1, "network");
        await click(
            `.o_fsm_day_line[data-line-id="${LINE.Q1(102)}"] button:contains(Sí)`
        );
        await refresh(ctl);
        await click(`.o_fsm_day_line[data-line-id="${LINE.Q5(102)}"] textarea`);
        await edit("Compresor con ruido");
        await clock.advance(300);
        await refresh(ctl);
        expect(
            `.o_fsm_day_line[data-line-id="${LINE.Q5(102)}"] .o_fsm_day_counter`
        ).toHaveText("19/500");
        expect(queryAll(".o_fsm_day_line .o_fsm_day_unsent")).toHaveLength(2);
        expect(".o_fsm_day_status").toHaveText("2 por enviar");
        await clock.advance(1000);
        await refresh(ctl);
        expect(".o_fsm_day_status").toHaveText("Sin conexión — 2 por enviar");
        await clock.advance(2000);
        await refresh(ctl);
        expect(".o_fsm_day_status").toHaveText("Todo enviado");
        expect(queryAll(".o_fsm_day_line .o_fsm_day_unsent")).toHaveLength(0);
    });

    test("an invalid number shows its message and is not sent", async () => {
        const {ctl, clock, server} = await mountDay({hash: "#/orden/102"});
        await click(`.o_fsm_day_line[data-line-id="${LINE.Q2(102)}"] input`);
        await edit("700");
        await clock.advance(300);
        await refresh(ctl);
        expect(
            `.o_fsm_day_line[data-line-id="${LINE.Q2(102)}"] .o_fsm_day_error`
        ).toHaveText("El valor debe estar entre 0 y 600 psi.");
        const input = queryOne(`.o_fsm_day_line[data-line-id="${LINE.Q2(102)}"] input`);
        expect(input.getAttribute("inputmode")).toBe("decimal");
        expect(".o_fsm_day_status").toHaveText("Todo enviado");
        expect(server.routeRequests("/mi-dia/api/sync")).toHaveLength(0);
    });

    test("R8: the photo question appears only for «Dañado», with the photo notice", async () => {
        const {ctl} = await mountDay({hash: "#/orden/101"});
        expect(
            queryAll(`.o_fsm_day_line[data-line-id="${LINE.Q4(101)}"]`)
        ).toHaveLength(0);
        await click(
            `.o_fsm_day_line[data-line-id="${LINE.Q3(101)}"] label:contains(Dañado)`
        );
        await refresh(ctl);
        expect(
            `.o_fsm_day_line[data-line-id="${LINE.Q4(101)}"] .o_fsm_day_photo_notice`
        ).toHaveText(
            "Fotografíe solo el equipo y el trabajo realizado. Evite que aparezcan personas o documentos personales."
        );
        const camera = queryOne(
            `.o_fsm_day_line[data-line-id="${LINE.Q4(101)}"] input[capture]`
        );
        expect(camera.getAttribute("capture")).toBe("environment");
        expect(".o_fsm_day_worksheet_progress").toHaveText(
            "1 de 4 obligatorias respondidas"
        );
    });
});

describe("messages that cannot be missed (R81, R89, R90, R97)", () => {
    test("test 47: the device store failing shows a message with no way to close it", async () => {
        const {ctl} = await mountDay({hash: "#/orden/102"});
        patchWithCleanup(DeviceStore.prototype, {
            async transaction() {
                throw new DOMException(
                    "The quota has been exceeded.",
                    "QuotaExceededError"
                );
            },
        });
        await click(
            `.o_fsm_day_line[data-line-id="${LINE.Q1(102)}"] button:contains(Sí)`
        );
        await settle();
        await animationFrame();
        expect(".o_fsm_day_store_error").toHaveText(
            "No se pudo guardar en el teléfono. No cierre esta pantalla y libere espacio."
        );
        expect(queryAll(".o_fsm_day_store_error button")).toHaveLength(0);
        expect(ctl.state.storeError).toBe(true);
    });

    test("test 48: little space left for photos", async () => {
        const clock = new ManualClock();
        const server = new FakeDayServer({clock});
        const platform = makeTestPlatform({server, clock});
        platform.storage = {quota: 130 * 2 ** 20, usage: 100 * 2 ** 20};
        await mountDay({server, platform, clock});
        expect(".o_fsm_day_low_space").toHaveText(
            "Queda poco espacio en el teléfono para fotos (30 MB)."
        );
    });

    test("R89: the session ended", async () => {
        const {ctl, clock, server} = await mountDay({hash: "#/orden/102"});
        server.sessionExpired = true;
        await click(
            `.o_fsm_day_line[data-line-id="${LINE.Q1(102)}"] button:contains(Sí)`
        );
        await click(
            `.o_fsm_day_line[data-line-id="${LINE.Q3(102)}"] label:contains(Sucio)`
        );
        // The taps are stored first; sending is due one second later.
        await refresh(ctl);
        await clock.advance(1000);
        await refresh(ctl);
        expect(".o_fsm_day_session_expired").toHaveText(
            "Su sesión terminó. Entre de nuevo para enviar 2 cambios. Entrar"
        );
        expect(".o_fsm_day_session_expired a").toHaveAttribute(
            "href",
            "/web/login?redirect=%2Fmi-dia"
        );
    });
});

describe("time, completion and signature (R58, R70, R76, R105)", () => {
    test("starting another order asks before stopping the running one", async () => {
        const {ctl, platform} = await mountDay({hash: "#/orden/101"});
        platform.positions = [{latitude: 19.4517, longitude: -70.697, accuracy: 25}];
        await click(".o_fsm_day_bottom_bar button:contains(Iniciar)");
        await refresh(ctl);
        expect(".o_fsm_day_location_notice").toHaveText(
            "La empresa guarda la ubicación de este teléfono al iniciar y al completar cada orden. No se registra su ubicación en ningún otro momento. Entendido"
        );
        await click(".o_fsm_day_location_notice button");
        await refresh(ctl);
        expect(platform.lastPositionOptions).toEqual({
            enableHighAccuracy: false,
            timeout: 10000,
            maximumAge: 60000,
        });
        const [start] = (await ctl.store.getAll("outbox")).filter(
            (c) => c.kind === "timer_start"
        );
        expect(start.payload.location).toEqual({
            latitude: 19.4517,
            longitude: -70.697,
            accuracy: 25,
        });
        expect(".o_fsm_day_bottom_bar .o_fsm_day_timer_action").toHaveText("Pausar");
        const asked = [];
        platform.confirm = async (message) => {
            asked.push(message);
            return true;
        };
        window.location.hash = "#/orden/102";
        await refresh(ctl);
        await click(".o_fsm_day_bottom_bar button:contains(Iniciar)");
        await refresh(ctl);
        expect(asked).toEqual(["Se detendrá el tiempo de OS-0101. ¿Continuar?"]);
        const kinds = (await ctl.store.getAll("outbox"))
            .sort((a, b) => a.seq - b.seq)
            .map((c) => [c.kind, c.order_id]);
        expect(kinds).toEqual([
            ["timer_start", 101],
            ["timer_stop", 101],
            ["timer_start", 102],
        ]);
        const changes = (await ctl.store.getAll("outbox")).sort(
            (a, b) => a.seq - b.seq
        );
        expect(changes[1].device_time).toBe(changes[2].device_time);
        expect(changes[2].payload.location).toEqual({available: false});
    });

    test("«Completar orden» lists what is missing; the signature needs a stroke", async () => {
        const {ctl} = await mountDay({hash: "#/orden/101"});
        expect(queryAllTexts(".o_fsm_day_blockers li")).toEqual([
            "Falta responder: ¿El equipo enciende?",
            "Falta responder: Presión de refrigerante",
            "Falta responder: Estado del filtro",
            "Falta la firma del cliente.",
        ]);
        expect(
            ".o_fsm_day_bottom_bar button:contains(Completar orden)"
        ).not.toBeEnabled();
        window.location.hash = "#/orden/101/firma";
        await refresh(ctl);
        expect(".o_fsm_day_signature_statement").toHaveText(
            "Con mi firma confirmo que se realizó el servicio descrito arriba."
        );
        expect("button:contains(Aceptar firma)").not.toBeEnabled();
        expect(queryAll("input.o_fsm_day_signer_id")).toHaveLength(0);
    });
});
