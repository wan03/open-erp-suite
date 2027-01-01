import {afterEach, describe, expect, test} from "@odoo/hoot";
import {waitUntil} from "@odoo/hoot-dom";
import {patchWithCleanup} from "@web/../tests/web_test_helpers";

import {DayController} from "@fieldservice_worker_day/day_screen/controller.esm";
import {
    DeviceStore,
    deviceStoreName,
} from "@fieldservice_worker_day/day_screen/store.esm";
import {
    ANA,
    DB,
    FakeDayServer,
    LINE,
    LUIS,
} from "@fieldservice_worker_day/../tests/helpers/fake_day_server.esm";
import {
    ManualClock,
    makeTestPlatform,
    settle,
    sha256Hex,
    waitUntilTrue,
} from "@fieldservice_worker_day/../tests/helpers/day_test_helpers.esm";
import {useDayScreenSpanish} from "@fieldservice_worker_day/../tests/helpers/catalogue_es.esm";

useDayScreenSpanish();

const controllers = [];
afterEach(async () => {
    for (const ctl of controllers.splice(0)) {
        await ctl.stop();
    }
});

async function startDay({server, clock, platform, user} = {}) {
    clock ||= platform?.clock || new ManualClock();
    server ||= new FakeDayServer({clock, user});
    platform ||= makeTestPlatform({server, clock});
    const ctl = new DayController({platform, boot: {app_version: "19.0.1.0.0"}});
    controllers.push(ctl);
    await ctl.start();
    await ctl.idle();
    return {ctl, server, clock, platform};
}

async function outbox(ctl) {
    return (await ctl.store.getAll("outbox")).sort((a, b) => a.seq - b.seq);
}

function syncedChanges(server) {
    return server
        .routeRequests("/mi-dia/api/sync")
        .map((r) => r.params.changes.map((c) => c.id));
}

function photoFile(text = "jpeg bytes of a filter") {
    return new Blob([text], {type: "image/jpeg"});
}

describe("test 46 (R79, R80, R82, R83, R98)", () => {
    test("the device database is fsm_day:<database>:<user id>", async () => {
        const {ctl} = await startDay();
        expect(deviceStoreName(DB, 7)).toBe("fsm_day:hoot_db:7");
        expect(ctl.storeName).toBe("fsm_day:hoot_db:7");
        const names = (await indexedDB.databases()).map((d) => d.name);
        expect(names).toInclude("fsm_day:hoot_db:7");
        expect(await ctl.store.get("meta", "device_id")).toMatch(/^[0-9a-f-]{36}$/);
    });

    test("typing writes a draft within 300 ms and one merged outbox change", async () => {
        const {ctl, clock, server} = await startDay();
        ctl.typeAnswer(102, LINE.Q5(102), "Ruido");
        await clock.advance(299);
        expect(await ctl.store.get("drafts", `102:${LINE.Q5(102)}`)).toBe(undefined);
        await clock.advance(1);
        await ctl.idle();
        expect((await ctl.store.get("drafts", `102:${LINE.Q5(102)}`)).raw).toBe(
            "Ruido"
        );
        expect((await outbox(ctl)).map((c) => c.payload.value)).toEqual(["Ruido"]);
        ctl.typeAnswer(102, LINE.Q5(102), "Ruido fuerte");
        await clock.advance(300);
        await ctl.idle();
        const changes = await outbox(ctl);
        expect(changes.map((c) => [c.kind, c.payload])).toEqual([
            ["answer", {line_id: LINE.Q5(102), value: "Ruido fuerte"}],
        ]);
        expect(server.routeRequests("/mi-dia/api/sync").length).toBe(0);
        await clock.advance(1000);
        await ctl.idle();
        const [request] = server.routeRequests("/mi-dia/api/sync");
        expect(request.params.changes.map((c) => c.payload.value)).toEqual([
            "Ruido fuerte",
        ]);
        expect(request.params.device_id).toBe(await ctl.store.get("meta", "device_id"));
        expect(request.params.app_version).toBe("19.0.1.0.0");
        expect(ctl.statusText()).toBe("Todo enviado");
    });

    test("changes go in sequence order; a photo only after earlier ones are confirmed", async () => {
        const {ctl, clock, server} = await startDay();
        server.failNext(1, "network");
        await ctl.answer(101, LINE.Q3(101), LINE.DANADO(101));
        await ctl.addPhoto(101, LINE.Q4(101), photoFile());
        await ctl.answer(101, LINE.Q1(101), "yes");
        const queued = await outbox(ctl);
        expect(queued.map((c) => c.kind)).toEqual(["answer", "photo", "answer"]);
        expect(queued[0].seq < queued[1].seq && queued[1].seq < queued[2].seq).toBe(
            true
        );
        await clock.advance(1000);
        await ctl.idle();
        expect(
            server.requests
                .filter(
                    (r) =>
                        r.route.startsWith("/mi-dia/api/s") || r.route.endsWith("blob")
                )
                .map((r) => r.route)
        ).toEqual(["/mi-dia/api/sync"]);
        await clock.advance(2000);
        await ctl.idle();
        const routes = server.requests
            .filter(
                (r) => r.route === "/mi-dia/api/sync" || r.route === "/mi-dia/api/blob"
            )
            .map((r) => r.route);
        expect(routes).toEqual([
            "/mi-dia/api/sync",
            "/mi-dia/api/sync",
            "/mi-dia/api/blob",
            "/mi-dia/api/sync",
        ]);
        const [blob] = server.routeRequests("/mi-dia/api/blob");
        expect(blob.fields.id).toBe(queued[1].id);
        expect(blob.fields.kind).toBe("photo");
        expect(blob.fields.line_id).toBe(String(LINE.Q4(101)));
        expect(blob.fields.sha256).toBe(
            sha256Hex(await blob.fields.file.arrayBuffer())
        );
        expect(blob.fields.csrf_token).toBe("csrf-of-the-test");
        expect(await outbox(ctl)).toEqual([]);
    });

    test("a page opened without signal gets its token before sending a photo", async () => {
        const clock = new ManualClock();
        const server = new FakeDayServer({clock});
        const platform = makeTestPlatform({server, clock});
        const {ctl} = await startDay({server, clock, platform});
        await ctl.stop();
        // Opened again without signal: the user and the day come from the
        // phone, the token does not (it is never kept).
        server.failNext(1);
        const {ctl: again} = await startDay({server, clock, platform});
        expect(again.csrfToken).toBe("");
        await again.answer(101, LINE.Q3(101), LINE.DANADO(101));
        await again.addPhoto(101, LINE.Q4(101), photoFile());
        await clock.advance(1000);
        await again.idle();
        const blobs = server.routeRequests("/mi-dia/api/blob");
        expect(blobs.map((b) => b.fields.csrf_token)).toEqual(["csrf-of-the-test"]);
    });

    test("a confirmed photo stays on the phone until the next snapshot lists it", async () => {
        const {ctl, clock} = await startDay();
        await ctl.answer(101, LINE.Q3(101), LINE.DANADO(101));
        const photo = await ctl.addPhoto(101, LINE.Q4(101), photoFile());
        await clock.advance(1000);
        await ctl.idle();
        expect(await outbox(ctl)).toEqual([]);
        expect((await ctl.store.get("blobs", photo.id)).confirmed).toBe(true);
        const q4 = ctl.order(101).worksheet.lines.find((l) => l.id === LINE.Q4(101));
        expect(q4.answer.photos.length).toBe(1);
        await ctl.refreshSnapshot();
        await ctl.idle();
        expect(await ctl.store.get("blobs", photo.id)).toBe(undefined);
        const after = ctl.order(101).worksheet.lines.find((l) => l.id === LINE.Q4(101));
        expect(after.answer.photos.map((p) => p.id)).toEqual([9001]);
    });

    test("R83: batches hold at most 20 changes", async () => {
        const {ctl, clock, server} = await startDay();
        for (let i = 0; i < 23; i++) {
            await ctl.addMaterial(101, {description: `Tornillo ${i}`, quantity: 1});
        }
        await clock.advance(1000);
        await ctl.idle();
        expect(syncedChanges(server).map((ids) => ids.length)).toEqual([20, 3]);
    });
});

describe("test 47 (R81, R90): the phone out of space, another user's changes", () => {
    test("a failing write shows the message, sends nothing, and is retried every 5 s", async () => {
        const {ctl, clock, server} = await startDay();
        let failing = true;
        patchWithCleanup(DeviceStore.prototype, {
            async transaction(...args) {
                if (failing) {
                    throw new DOMException(
                        "The quota has been exceeded.",
                        "QuotaExceededError"
                    );
                }
                return super.transaction(...args);
            },
        });
        ctl.answer(102, LINE.Q1(102), "yes");
        await settle();
        expect(ctl.state.storeError).toBe(true);
        expect(ctl.storeErrorText()).toBe(
            "No se pudo guardar en el teléfono. No cierre esta pantalla y libere espacio."
        );
        await clock.advance(5000);
        await ctl.idle({allowStoreError: true});
        expect(ctl.state.storeError).toBe(true);
        expect(server.routeRequests("/mi-dia/api/sync").length).toBe(0);
        failing = false;
        await clock.advance(5000);
        await ctl.idle();
        expect(ctl.state.storeError).toBe(false);
        expect((await outbox(ctl)).map((c) => c.payload.value)).toEqual(["yes"]);
        await clock.advance(1000);
        await ctl.idle();
        expect(syncedChanges(server).length).toBe(1);
    });

    test("another user's unsent changes on this phone are counted, not shown or sent", async () => {
        const clock = new ManualClock();
        const anaServer = new FakeDayServer({clock, user: ANA});
        const {ctl: ana, platform} = await startDay({server: anaServer, clock});
        platform.online = false;
        anaServer.failNext(10, "network");
        await ana.answer(101, LINE.Q1(101), "yes");
        await ana.answer(101, LINE.Q2(101), "245.5");
        await ana.stop();
        const luisServer = new FakeDayServer({clock, user: LUIS, orders: []});
        platform.server = luisServer;
        platform.fetch = (url, init) => luisServer.fetch(url, init);
        platform.online = true;
        const {ctl: luis} = await startDay({server: luisServer, clock, platform});
        expect(luis.storeName).toBe("fsm_day:hoot_db:8");
        expect(luis.state.otherUserPending).toBe(2);
        expect(luis.otherUserText()).toBe(
            "En este teléfono hay 2 cambios sin enviar de otro usuario."
        );
        await clock.advance(60000);
        await luis.idle();
        expect(luisServer.routeRequests("/mi-dia/api/sync").length).toBe(0);
    });
});

describe("test 48 (R84, R91, R97)", () => {
    test("after two failures the third attempt comes 2 s + 4 s later, with the same ids", async () => {
        const {ctl, clock, server} = await startDay();
        server.failNext(1, "network");
        server.failNext(1, "500");
        await ctl.answer(101, LINE.Q1(101), "yes");
        await ctl.answer(101, LINE.Q2(101), "245.5");
        await clock.advance(1000);
        await ctl.idle();
        await clock.advance(1999);
        expect(syncedChanges(server).length).toBe(1);
        await clock.advance(1);
        await ctl.idle();
        expect(syncedChanges(server).length).toBe(2);
        await clock.advance(3999);
        expect(syncedChanges(server).length).toBe(2);
        await clock.advance(1);
        await ctl.idle();
        const attempts = server.routeRequests("/mi-dia/api/sync");
        expect(attempts.length).toBe(3);
        expect(attempts[1].at - attempts[0].at).toBe(2000);
        expect(attempts[2].at - attempts[1].at).toBe(4000);
        const ids = syncedChanges(server);
        expect(ids[1]).toEqual(ids[0]);
        expect(ids[2]).toEqual(ids[0]);
        expect(ctl.statusText()).toBe("Todo enviado");
    });

    test("a timeout of 30 s counts as a failure and the batch is sent again", async () => {
        const {ctl, clock, server} = await startDay();
        server.failNext(1, "timeout");
        await ctl.answer(101, LINE.Q1(101), "yes");
        await clock.advance(1000);
        await clock.advance(30000);
        await ctl.idle();
        await clock.advance(2000);
        await ctl.idle();
        const ids = syncedChanges(server);
        expect(ids.length).toBe(2);
        expect(ids[1]).toEqual(ids[0]);
        expect(await outbox(ctl)).toEqual([]);
    });

    test("«Salir» with an empty outbox deletes the device database, then signs out", async () => {
        const {ctl, platform} = await startDay();
        await ctl.logout();
        await settle();
        const names = (await indexedDB.databases()).map((d) => d.name);
        expect(names).not.toInclude("fsm_day:hoot_db:7");
        expect(platform.navigatedTo).toBe("/web/session/logout?redirect=/mi-dia");
    });

    test("«Salir» with 2 unsent changes asks, and keeps them", async () => {
        const {ctl, platform, server} = await startDay();
        server.failNext(10, "network");
        await ctl.answer(101, LINE.Q1(101), "yes");
        await ctl.answer(101, LINE.Q2(101), "245.5");
        const asked = [];
        platform.confirm = async (message) => {
            asked.push(message);
            return true;
        };
        await ctl.logout();
        expect(asked).toEqual([
            "Tiene 2 cambios sin enviar. Quedarán guardados en este teléfono hasta que vuelva a entrar. ¿Salir?",
        ]);
        const names = (await indexedDB.databases()).map((d) => d.name);
        expect(names).toInclude("fsm_day:hoot_db:7");
        expect(platform.navigatedTo).toBe("/web/session/logout?redirect=/mi-dia");
    });

    test("with 30 MB free the screen warns about space for photos, and asks to persist once", async () => {
        const clock = new ManualClock();
        const server = new FakeDayServer({clock});
        const platform = makeTestPlatform({server, clock});
        platform.storage = {quota: 130 * 2 ** 20, usage: 100 * 2 ** 20};
        const {ctl} = await startDay({server, clock, platform});
        expect(ctl.state.lowSpaceMb).toBe(30);
        expect(ctl.lowSpaceText()).toBe(
            "Queda poco espacio en el teléfono para fotos (30 MB)."
        );
        expect(platform.persistCalls).toBe(1);
        await ctl.stop();
        await startDay({server, clock, platform});
        expect(platform.persistCalls).toBe(1);
    });
});

describe("what loses data in real life", () => {
    test("the page closed in the middle of typing keeps what was typed", async () => {
        const clock = new ManualClock();
        const server = new FakeDayServer({clock});
        const platform = makeTestPlatform({server, clock});
        const {ctl} = await startDay({server, clock, platform});
        ctl.typeAnswer(102, LINE.Q5(102), "Compresor con ru");
        await clock.advance(100);
        window.dispatchEvent(new Event("pagehide"));
        await ctl.idle();
        await ctl.stop();
        expect(server.routeRequests("/mi-dia/api/sync").length).toBe(0);
        const {ctl: reopened} = await startDay({server, clock, platform});
        const q5 = reopened
            .order(102)
            .worksheet.lines.find((l) => l.id === LINE.Q5(102));
        expect(q5.answer).toEqual({text: "Compresor con ru"});
        expect(q5.unsent).toBe(true);
        await clock.advance(1000);
        await reopened.idle();
        expect(server.findLine(server.findOrder(102), LINE.Q5(102)).answer).toEqual({
            text: "Compresor con ru",
        });
    });

    test("an invalid number stays as a draft, with its message, and is not sent", async () => {
        const {ctl, clock, server} = await startDay();
        ctl.typeAnswer(102, LINE.Q2(102), "700");
        await clock.advance(300);
        await ctl.idle();
        expect(ctl.draft(102, LINE.Q2(102))).toEqual({
            raw: "700",
            error: "El valor debe estar entre 0 y 600 psi.",
        });
        expect(await outbox(ctl)).toEqual([]);
        await clock.advance(5000);
        expect(server.routeRequests("/mi-dia/api/sync").length).toBe(0);
        expect(ctl.statusText()).toBe("Todo enviado");
    });

    test("the same user with the page open twice loses nothing", async () => {
        const clock = new ManualClock();
        const server = new FakeDayServer({clock});
        const platform = makeTestPlatform({server, clock});
        const {ctl: first} = await startDay({server, clock, platform});
        const {ctl: second} = await startDay({server, clock, platform});
        expect(second.storeName).toBe(first.storeName);
        server.hang = true;
        await first.answer(102, LINE.Q5(102), "Uno");
        await clock.advance(1000);
        // The first page is sending "Uno" (the server does not answer yet).
        expect(syncedChanges(server).length).toBe(1);
        await second.answer(102, LINE.Q1(102), "yes");
        await second.answer(102, LINE.Q5(102), "Dos");
        await clock.advance(1000);
        // Only one page sends at a time.
        expect(syncedChanges(server).length).toBe(1);
        server.hang = false;
        await clock.advance(30000);
        await first.idle();
        await second.idle();
        await clock.advance(30000);
        await first.idle();
        await second.idle();
        const seqs = server.applied.map((c) => c.seq);
        expect(new Set(seqs).size).toBe(seqs.length);
        expect(server.findLine(server.findOrder(102), LINE.Q5(102)).answer).toEqual({
            text: "Dos",
        });
        expect(server.findLine(server.findOrder(102), LINE.Q1(102)).answer).toEqual({
            yes_no: "yes",
        });
        expect(await outbox(first)).toEqual([]);
    });

    test("R89: a session that ended stops sending and keeps the outbox", async () => {
        const clock = new ManualClock();
        const server = new FakeDayServer({clock});
        const platform = makeTestPlatform({server, clock});
        const {ctl} = await startDay({server, clock, platform});
        server.sessionExpired = true;
        await ctl.answer(102, LINE.Q1(102), "yes");
        await ctl.answer(102, LINE.Q3(102), LINE.SUCIO(102));
        await clock.advance(1000);
        await ctl.idle();
        expect(ctl.state.sessionExpired).toBe(true);
        expect(ctl.sessionText()).toBe(
            "Su sesión terminó. Entre de nuevo para enviar 2 cambios."
        );
        expect(ctl.loginUrl()).toBe("/web/login?redirect=%2Fmi-dia");
        const before = server.requests.length;
        await clock.advance(120000);
        await ctl.idle();
        expect(server.requests.length).toBe(before);
        expect((await outbox(ctl)).length).toBe(2);
        await ctl.stop();
        // Signed in again as the same user: the page opens again and sends.
        server.sessionExpired = false;
        const {ctl: again} = await startDay({server, clock, platform});
        await clock.advance(1000);
        await again.idle();
        expect(again.statusText()).toBe("Todo enviado");
        expect(server.findLine(server.findOrder(102), LINE.Q3(102)).answer).toEqual({
            option_id: LINE.SUCIO(102),
        });
    });

    test("R105: a position nobody gives holds the start 10 s at most", async () => {
        const {ctl, clock, server, platform} = await startDay();
        await ctl.acknowledgeLocationNotice();
        platform.positions.push("never");
        ctl.startTimer(101);
        await waitUntil(() => platform.positionCalls === 1);
        const start = () => ctl.data.outbox.find((c) => c.kind === "timer_start");
        await waitUntil(start);
        await clock.advance(10000);
        await waitUntil(() => !start().awaiting_location, {
            message: "the start still waits for a position after 10 s",
        });
        expect(start().payload.location).toEqual({available: false});
        const id = start().id;
        await clock.advance(1000);
        await ctl.idle();
        expect(syncedChanges(server).flat()).toInclude(id);
    });

    test("the status line claims nothing before the phone has read what it holds", async () => {
        const clock = new ManualClock();
        const server = new FakeDayServer({clock});
        const platform = makeTestPlatform({server, clock});
        const {ctl} = await startDay({server, clock, platform});
        await ctl.answer(102, LINE.Q1(102), "yes");
        await ctl.answer(102, LINE.Q3(102), LINE.SUCIO(102));
        expect((await outbox(ctl)).length).toBe(2);
        await ctl.stop();
        // The page opens again: until its store is read it does not know.
        const again = new DayController({platform, boot: {app_version: "19.0.1.0.0"}});
        controllers.push(again);
        expect(again.statusText()).toBe("");
        await again.start();
        expect(again.statusText()).toBe("2 por enviar");
        await clock.advance(1000);
        await again.idle();
        expect(again.statusText()).toBe("Todo enviado");
    });

    test("a new version of the app keeps the unsent changes of the old one", async () => {
        // An older version left a database with only its outbox and one change.
        const name = "fsm_day:hoot_db:7";
        await new Promise((resolve, reject) => {
            const request = indexedDB.open(name, 3);
            request.onupgradeneeded = () => {
                const outboxStore = request.result.createObjectStore("outbox", {
                    keyPath: "id",
                });
                outboxStore.put({
                    id: "old-change",
                    seq: 1,
                    kind: "answer",
                    order_id: 101,
                    payload: {line_id: LINE.Q1(101), value: "no"},
                    device_time: "2027-03-15T11:00:00Z",
                    base_version: 0,
                });
            };
            request.onsuccess = () => {
                request.result.close();
                resolve();
            };
            request.onerror = () => reject(request.error);
        });
        const {ctl, clock, server} = await startDay();
        expect((await outbox(ctl)).map((c) => c.id)).toEqual(["old-change"]);
        await ctl.answer(101, LINE.Q2(101), "10");
        expect((await outbox(ctl)).map((c) => c.seq)).toEqual([1, 2]);
        await clock.advance(1000);
        await ctl.idle();
        expect(server.applied.map((c) => c.id)[0]).toBe("old-change");
    });

    test("R99: a waiting new version is activated only with an empty outbox and no field focused", async () => {
        const {ctl, server, clock} = await startDay();
        const posted = [];
        ctl.updates.registration = {
            active: {state: "activated"},
            waiting: {postMessage: (message) => posted.push(message)},
        };
        server.failNext(1, "network");
        await ctl.answer(101, LINE.Q1(101), "yes");
        expect(ctl.updates.tryActivate()).toBe(false);
        await clock.advance(1000);
        await ctl.idle();
        // Still unsent after a failed sending: the old version stays.
        expect(ctl.state.pendingCount).toBe(1);
        expect(posted).toEqual([]);
        const input = document.createElement("input");
        document.body.appendChild(input);
        input.focus();
        await clock.advance(2000);
        await ctl.idle();
        // Everything is sent, but a field has focus.
        expect(ctl.state.pendingCount).toBe(0);
        expect(posted).toEqual([]);
        input.blur();
        input.remove();
        expect(ctl.updates.tryActivate()).toBe(true);
        expect(posted).toEqual([{type: "FSM_DAY_ACTIVATE"}]);
    });

    test("R99: the first service worker of a phone takes over without reloading the page", async () => {
        // On the first install the new worker is briefly "waiting" while no
        // worker is active yet: there is no old version to replace.
        const {ctl} = await startDay();
        const posted = [];
        ctl.updates.registration = {
            active: null,
            waiting: {postMessage: (message) => posted.push(message)},
        };
        expect(ctl.updates.tryActivate()).toBe(false);
        expect(ctl.updates.activated).toBe(false);
        expect(posted).toEqual([]);
    });
});

describe("R85-R88: results of the server", () => {
    test("a change received again by the server is confirmed once", async () => {
        const {ctl, clock, server} = await startDay();
        await ctl.answer(101, LINE.Q1(101), "yes");
        const [change] = await outbox(ctl);
        server.applyChange({...change, device_time: change.device_time});
        await clock.advance(1000);
        await ctl.idle();
        expect(await outbox(ctl)).toEqual([]);
        expect(ctl.state.rejected).toEqual([]);
    });

    test("a rejected change keeps the name of an order that has left the day", async () => {
        const {ctl, clock, server} = await startDay();
        await ctl.answer(102, LINE.Q1(102), "yes");
        server.orders = server.orders.filter((o) => o.id !== 102);
        // The day is loaded again before the answer is sent: OS-0102 is gone.
        await ctl.refreshSnapshot();
        expect(ctl.data.snapshot.orders.map((o) => o.name)).not.toInclude("OS-0102");
        await clock.advance(1000);
        await ctl.idle();
        expect(ctl.state.rejected.map((r) => [r.order_name, r.message])).toEqual([
            ["OS-0102", "Esta orden no está asignada a usted."],
        ]);
    });

    test("a rejected change is listed until «Entendido», and does not stop the next ones", async () => {
        const {ctl, clock, server} = await startDay();
        await ctl.answer(102, LINE.Q1(102), "yes");
        server.orders = server.orders.filter((o) => o.id !== 102);
        await ctl.answer(101, LINE.Q1(101), "yes");
        await clock.advance(1000);
        await ctl.idle();
        expect(ctl.state.rejected.map((r) => [r.order_name, r.message])).toEqual([
            ["OS-0102", "Esta orden no está asignada a usted."],
        ]);
        expect(ctl.statusText()).toBe("Todo enviado · 1 no aplicado");
        expect(server.findLine(server.findOrder(101), LINE.Q1(101)).answer).toEqual({
            yes_no: "yes",
        });
        await ctl.acknowledge(ctl.state.rejected[0].id);
        expect(ctl.state.rejected).toEqual([]);
        expect(await ctl.store.getAll("rejected")).toEqual([]);
    });

    test("a photo that arrives damaged is sent again up to 3 times, then kept and marked", async () => {
        const {ctl, clock, server} = await startDay();
        await ctl.answer(101, LINE.Q3(101), LINE.DANADO(101));
        server.corruptBlobs = 4;
        const photo = await ctl.addPhoto(101, LINE.Q4(101), photoFile());
        for (let i = 0; i < 6; i++) {
            await clock.advance(2000);
            await ctl.idle();
        }
        expect(server.routeRequests("/mi-dia/api/blob").length).toBe(4);
        const kept = await ctl.store.get("blobs", photo.id);
        expect(kept.damaged).toBe(true);
        expect(ctl.damagedText(kept)).toBe(
            "Foto dañada en el teléfono; tómela de nuevo."
        );
        expect(await outbox(ctl)).toEqual([]);
    });

    test("R60, R95: every sending carries the phone time and what is still pending", async () => {
        const {ctl, clock, server} = await startDay();
        server.failNext(1, "network");
        await ctl.answer(101, LINE.Q1(101), "yes");
        await clock.advance(1000);
        await ctl.answer(102, LINE.Q1(102), "no");
        await clock.advance(2000);
        await ctl.idle();
        const [, second] = server.routeRequests("/mi-dia/api/sync");
        expect(second.params.device_time).toBe("2027-03-15T12:00:03Z");
        expect(second.params.pending.total).toBe(2);
        expect(second.params.pending.orders).toEqual([
            {order_id: 101, count: 1, oldest: "2027-03-15T12:00:00Z"},
            {order_id: 102, count: 1, oldest: "2027-03-15T12:00:01Z"},
        ]);
        await waitUntilTrue(() => ctl.state.pendingCount === 0, {message: "all sent"});
    });

    test("R43, R40: a whole-call error shows the server's message only", async () => {
        const clock = new ManualClock();
        const server = new FakeDayServer({clock});
        server.callError = {
            code: "setup_incomplete",
            message:
                "La empresa aún no completó la configuración de la jornada del técnico. Avise a su supervisor.",
        };
        const {ctl} = await startDay({server, clock});
        expect(ctl.state.phase).toBe("gate");
        expect(ctl.state.gateMessage).toBe(server.callError.message);
    });

    test("R93: no connection the first time", async () => {
        const clock = new ManualClock();
        const server = new FakeDayServer({clock});
        server.failNext(5, "network");
        const {ctl} = await startDay({server, clock});
        expect(ctl.state.phase).toBe("first_offline");
        expect(ctl.firstOfflineText()).toBe(
            "Necesita conexión la primera vez que abre su jornada en este teléfono."
        );
    });
});
