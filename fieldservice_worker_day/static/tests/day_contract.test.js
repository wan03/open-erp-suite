/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * The contract between the phone and the server (spec section R) where the two
 * halves of the module were joined (issue #335): the times a photo or a
 * signature carries, and how an upload's answer is read.
 */

import {afterEach, describe, expect, test} from "@odoo/hoot";

import {DayController} from "@fieldservice_worker_day/day_screen/controller.esm";
import {
    FakeDayServer,
    LINE,
} from "@fieldservice_worker_day/../tests/helpers/fake_day_server.esm";
import {
    ManualClock,
    makeTestPlatform,
} from "@fieldservice_worker_day/../tests/helpers/day_test_helpers.esm";
import {useDayScreenSpanish} from "@fieldservice_worker_day/../tests/helpers/catalogue_es.esm";

useDayScreenSpanish();

const controllers = [];
afterEach(async () => {
    for (const ctl of controllers.splice(0)) {
        await ctl.stop();
    }
});

async function startDay() {
    const clock = new ManualClock();
    const server = new FakeDayServer({clock});
    const platform = makeTestPlatform({server, clock});
    const ctl = new DayController({platform, boot: {app_version: "19.0.1.0.0"}});
    controllers.push(ctl);
    await ctl.start();
    await ctl.idle();
    return {ctl, server, clock};
}

function photoFile() {
    return new Blob(["jpeg bytes of a filter"], {type: "image/jpeg"});
}

async function outbox(ctl) {
    return (await ctl.store.getAll("outbox")).sort((a, b) => a.seq - b.seq);
}

describe("section R: photos and signatures (issue #335)", () => {
    test("R60: device_time is when the photo was made, sent_time when it is sent", async () => {
        const {ctl, clock, server} = await startDay();
        await ctl.answer(101, LINE.Q3(101), LINE.DANADO(101));
        await clock.advance(1000);
        await ctl.idle();
        // Made at 12:00:01; the first upload (12:00:02) gets no answer.
        const photo = await ctl.addPhoto(101, LINE.Q4(101), photoFile());
        server.failNext(1, "network");
        await clock.advance(1000);
        await ctl.idle();
        await clock.advance(2000);
        await ctl.idle();
        const uploads = server.routeRequests("/mi-dia/api/blob");
        expect(uploads.map((r) => r.fields.id)).toEqual([photo.id, photo.id]);
        expect(uploads.map((r) => r.fields.device_time)).toEqual([
            "2027-03-15T12:00:01Z",
            "2027-03-15T12:00:01Z",
        ]);
        expect(uploads.map((r) => r.fields.sent_time)).toEqual([
            "2027-03-15T12:00:02Z",
            "2027-03-15T12:00:04Z",
        ]);
        expect(await outbox(ctl)).toEqual([]);
    });

    test("R85, R87: a plain 413 is «too_large»; the file stays on the phone, with the message", async () => {
        const {ctl, clock, server} = await startDay();
        await ctl.answer(101, LINE.Q3(101), LINE.DANADO(101));
        await clock.advance(1000);
        await ctl.idle();
        const photo = await ctl.addPhoto(101, LINE.Q4(101), photoFile());
        server.failNext(1, "413");
        await clock.advance(1000);
        await ctl.idle();
        await clock.advance(120000);
        await ctl.idle();
        // Not sent again: the server would refuse it the same way.
        expect(server.routeRequests("/mi-dia/api/blob").length).toBe(1);
        expect(await outbox(ctl)).toEqual([]);
        expect(ctl.state.sessionExpired).toBe(false);
        expect(
            ctl.state.rejected.map((r) => [r.id, r.order_name, r.code, r.message])
        ).toEqual([
            [photo.id, "OS-0101", "too_large", "El archivo es demasiado grande."],
        ]);
        const kept = await ctl.store.get("blobs", photo.id);
        expect(kept.sha256).toMatch(/^[0-9a-f]{64}$/);
        expect(kept.confirmed).toBe(false);
    });

    async function uploadAnsweredWith(mode) {
        const {ctl, clock, server} = await startDay();
        await ctl.answer(101, LINE.Q3(101), LINE.DANADO(101));
        await clock.advance(1000);
        await ctl.idle();
        const photo = await ctl.addPhoto(101, LINE.Q4(101), photoFile());
        server.failNext(1, mode);
        await clock.advance(1000);
        await ctl.idle();
        expect(ctl.state.sessionExpired).toBe(true);
        expect(ctl.sessionText()).toBe(
            "Su sesión terminó. Entre de nuevo para enviar 1 cambio."
        );
        // Nothing more is sent, and the photo waits for the next sign-in.
        await clock.advance(120000);
        await ctl.idle();
        expect(server.routeRequests("/mi-dia/api/blob").length).toBe(1);
        expect((await outbox(ctl)).map((c) => c.id)).toEqual([photo.id]);
        expect(ctl.state.rejected).toEqual([]);
    }

    test("R89: an upload answered with a redirect means the session ended", async () => {
        await uploadAnsweredWith("redirect");
    });

    test("R89: an upload answered with an HTML page means the session ended", async () => {
        await uploadAnsweredWith("html");
    });
});
