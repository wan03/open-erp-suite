/*
    Copyright 2026 open-erp-suite contributors
    License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

    specs/voip_oca_crm.md, JS unit tests 23 (contacts, recent calls, keypad,
    click-to-call on a contact form), 24, 25, 26 and 27.
*/
import {animationFrame, queryOne} from "@odoo/hoot-dom";
import {
    click,
    contains,
    insertText,
    openFormView,
    start,
    startServer,
} from "@mail/../tests/mail_test_helpers";
import {
    defineModels,
    getService,
    onRpc,
    patchWithCleanup,
} from "@web/../tests/web_test_helpers";
import {describe, expect, test} from "@odoo/hoot";
import {
    fakeSip,
    setupConnectedSoftphone,
    voipCallLogModels,
} from "./voip_call_log_test_helpers.esm";

describe.current.tags("desktop");
defineModels(voipCallLogModels);

function recordRpc(method) {
    const calls = [];
    onRpc("voip.call", method, ({args}) => {
        calls.push(args);
    });
    return calls;
}

async function waitAgentConnected() {
    await contains(".o_menu_systray .o_nav_entry[title='Softphone']");
    for (let i = 0; i < 20 && !fakeSip.userAgent?.started; i++) {
        await animationFrame();
    }
    expect(Boolean(fakeSip.userAgent?.started)).toBe(true);
}

async function openSoftphone() {
    await click(".o_menu_systray .o_nav_entry[title='Softphone']");
    await contains(".o_voip_softphone");
}

async function hangUp() {
    await click(".o_voip_softphone .o_voip_softphone_footer button.text-danger");
}

test("R5: clicking a contact's number calls the server's dial string, linked to the contact", async () => {
    const pyEnv = await startServer();
    const anaId = pyEnv["res.partner"].create({
        name: "Ana Pérez",
        phone: "(809) 555-0100",
    });
    const created = recordRpc("create_call");
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    await openFormView("res.partner", anaId, {
        arch: `<form><field name="name"/><field name="phone" widget="phone"/></form>`,
    });
    await click(".o_field_phone a.o_phone_form_link");
    await contains(".o_voip_softphone .o_voip_call_record", {text: "Ana Pérez"});
    expect(created).toHaveLength(1);
    expect(created[0][0]).toMatchObject({
        res_model: "res.partner",
        res_id: anaId,
        type_call: "outgoing",
        phone_number: "(809) 555-0100",
    });
    expect(fakeSip.dialled).toEqual(["sip:18095550100@pbx.example.test"]);
});

test("R5: a record that is not saved yet gives no linked record", async () => {
    await startServer();
    const created = recordRpc("create_call");
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    await openFormView("res.partner", undefined, {
        arch: `<form><field name="name"/><field name="phone" widget="phone"/></form>`,
        context: {default_phone: "8095550100"},
    });
    await click(".o_field_phone a.o_phone_form_link");
    await contains(".o_voip_softphone .o_voip_softphone_footer button.text-danger");
    expect(created).toHaveLength(1);
    expect(created[0][0].res_model).toBe(undefined);
});

test("AT-23 (R6): a call from the contacts tab is linked to the contact", async () => {
    const pyEnv = await startServer();
    const anaId = pyEnv["res.partner"].create({
        name: "Ana Pérez",
        display_name: "Ana Pérez",
        phone: "809-555-0100",
    });
    const created = recordRpc("create_call");
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    await openSoftphone();
    await click(".o_voip_softphone li a[name='partner_list']");
    await click(".o_voip_softphone .o_voip_partner_item", {text: "Ana Pérez"});
    await click(".o_voip_softphone .o_voip_partner_header button.text-success");
    await contains(".o_voip_softphone .o_voip_call_record", {text: "Ana Pérez"});
    expect(created[0][0]).toMatchObject({
        res_model: "res.partner",
        res_id: anaId,
        partner_id: anaId,
    });
});

test("AT-23 (R6): a call again from a recent call keeps its linked record", async () => {
    const pyEnv = await startServer();
    const leadId = pyEnv["crm.lead"].create({name: "20 sillas de oficina"});
    pyEnv["voip.call"].create({
        phone_number: "+1 809-555-0101",
        type_call: "outgoing",
        state: "terminated",
        pbx_id: 1,
        user_id: pyEnv.user.id,
        res_model: "crm.lead",
        res_id: leadId,
        record_name: "20 sillas de oficina",
    });
    const created = recordRpc("create_call");
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    await openSoftphone();
    await click(".o_voip_softphone li a[name='call_list']");
    await click(".o_voip_softphone .o_voip_call_item");
    await click(".o_voip_softphone .o_voip_partner_header button.text-success");
    await contains(".o_voip_softphone .o_voip_call_record", {
        text: "20 sillas de oficina",
    });
    expect(created[0][0]).toMatchObject({res_model: "crm.lead", res_id: leadId});
});

test("AT-23 (R6): a call typed on the keypad has no linked record", async () => {
    await startServer();
    const created = recordRpc("create_call");
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    await openSoftphone();
    await click(".o_voip_softphone button[title='Open Numpad']");
    await insertText(".o_voip_softphone input.o_numpad_input", "8095550100");
    await click(".o_voip_softphone .o_voip_softphone_footer button[title='Call']");
    await contains(".o_voip_softphone .o_voip_softphone_footer button.text-danger");
    expect(created).toHaveLength(1);
    expect(created[0][0].res_model).toBe(undefined);
    expect(created[0][0].phone_number).toBe("8095550100");
    expect(fakeSip.dialled).toEqual(["sip:18095550100@pbx.example.test"]);
});

test("AT-24 (R8): open document and send email act on the activity's record", async () => {
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({
        name: "Carla Gómez",
        display_name: "Carla Gómez",
        email: "carla@example.test",
        phone: "8095550101",
    });
    const typeId = pyEnv["mail.activity.type"].create({
        name: "Call",
        category: "phonecall",
    });
    const [, , leadId] = pyEnv["crm.lead"].create([
        {name: "Otra"},
        {name: "Otra más"},
        {name: "20 sillas de oficina"},
    ]);
    expect(leadId).toBe(3);
    const activityId = pyEnv["mail.activity"].create({
        res_id: leadId,
        res_model: "crm.lead",
        res_name: "20 sillas de oficina",
        user_id: pyEnv.user.id,
        main_partner_id: partnerId,
        main_partner: "Carla Gómez",
        activity_category: "phonecall",
        activity_type_id: typeId,
        summary: "Llamar a Carla",
    });
    // The spec's example uses activity 7 on lead 3: what matters is that the
    // two ids differ.
    expect(activityId).not.toBe(3);
    setupConnectedSoftphone();
    await start();
    const actions = [];
    patchWithCleanup(getService("action"), {
        doAction(action) {
            actions.push(action);
        },
    });
    await openSoftphone();
    await click(".o_voip_softphone li a[name='activity_list']");
    await click(".o_voip_softphone .o_voip_activity_item", {text: "Carla Gómez"});
    await click(".o_voip_softphone button[title='Related document']");
    expect(actions.at(-1)).toMatchObject({res_model: "crm.lead", res_id: 3});
    await click(".o_voip_softphone button[title='Send email']");
    expect(actions.at(-1).res_model).toBe("mail.compose.message");
    expect(actions.at(-1).context).toMatchObject({
        default_model: "crm.lead",
        default_res_ids: [3],
        default_partner_ids: [partnerId],
    });
});

test("AT-25 (R13): a final error response is reported with its status code", async () => {
    await startServer();
    const failed = recordRpc("fail_call");
    const rejected = recordRpc("reject_call");
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    await openSoftphone();
    await click(".o_voip_softphone button[title='Open Numpad']");
    await insertText(".o_voip_softphone input.o_numpad_input", "8095550100");
    await click(".o_voip_softphone .o_voip_softphone_footer button[title='Call']");
    await contains(".o_voip_softphone .o_voip_softphone_footer button.text-danger");
    fakeSip.reject(486);
    await contains(".o_voip_softphone .o_voip_wrap_up");
    expect(failed).toHaveLength(1);
    expect(failed[0][1]).toBe(486);
    expect(rejected).toHaveLength(0);
});

test("AT-25 (R13, R26): a caller who gives up before answer is missed", async () => {
    await startServer();
    const created = recordRpc("create_call");
    const missed = recordRpc("miss_call");
    const rejected = recordRpc("reject_call");
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    const invitation = fakeSip.deliverInvite(
        "8095550100",
        "a84b4c76e66710@pbx.example.test"
    );
    await contains(".o_voip_softphone button[title='Accept']");
    expect(created[0][0]).toMatchObject({
        type_call: "incoming",
        phone_number: "8095550100",
        sip_call_id: "a84b4c76e66710@pbx.example.test",
    });
    fakeSip.cancelInvite(invitation);
    await contains(".o_voip_softphone .o_voip_wrap_up");
    expect(missed).toHaveLength(1);
    expect(rejected).toHaveLength(0);
});

test("AT-26 (R24): a second INVITE during a call is answered busy and logged missed", async () => {
    const pyEnv = await startServer();
    pyEnv["res.partner"].create({
        name: "Ana Pérez",
        display_name: "Ana Pérez",
        phone: "8095550100",
    });
    const created = recordRpc("create_call");
    const {tones} = setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    const first = fakeSip.deliverInvite("8095550100");
    await click(".o_voip_softphone button[title='Accept']");
    expect(first.accepted).toBe(true);
    await contains(".o_voip_softphone button[title='Mute']");
    const ringsBefore = tones.filter((t) => t === "calltone").length;
    const second = fakeSip.deliverInvite("8295550102");
    await animationFrame();
    await animationFrame();
    expect(second.rejectedWith).toBe(486);
    expect(created).toHaveLength(2);
    expect(created[1][0]).toMatchObject({
        phone_number: "8295550102",
        type_call: "incoming",
        state: "missed",
    });
    expect(tones.filter((t) => t === "calltone")).toHaveLength(ringsBefore);
    await contains(".o_voip_softphone .o_voip_caller_number", {text: "8095550100"});
    await contains(".o_voip_softphone button[title='Mute']");
    // The first call is still the one in progress.
    await hangUp();
    await contains(".o_voip_softphone .o_voip_wrap_up");
    expect(fakeSip.log.filter(([what]) => what === "bye")).toHaveLength(1);
});

test("AT-27 (R18): wrap-up after an activity call: done ticked when talked; Save sends the values", async () => {
    const pyEnv = await startServer();
    const partnerId = pyEnv["res.partner"].create({
        name: "Carla Gómez",
        display_name: "Carla Gómez",
        phone: "8095550101",
    });
    const typeId = pyEnv["mail.activity.type"].create({
        name: "Call",
        category: "phonecall",
    });
    const activityId = pyEnv["mail.activity"].create({
        res_id: partnerId,
        res_model: "res.partner",
        user_id: pyEnv.user.id,
        main_partner_id: partnerId,
        main_partner: "Carla Gómez",
        activity_category: "phonecall",
        activity_type_id: typeId,
        summary: "Llamar a Carla",
    });
    const created = recordRpc("create_call");
    const saved = recordRpc("save_wrap_up");
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    await openSoftphone();
    await click(".o_voip_softphone li a[name='activity_list']");
    await click(".o_voip_softphone .o_voip_activity_item", {text: "Carla Gómez"});
    await click(".o_voip_softphone .o_voip_partner_header button.text-success");
    await contains(".o_voip_softphone .o_voip_softphone_footer button.text-danger");
    expect(created[0][0]).toMatchObject({
        activity_id: activityId,
        res_model: "res.partner",
        res_id: partnerId,
    });
    fakeSip.answer();
    await contains(".o_voip_softphone button[title='Mute']");
    await hangUp();
    await contains(".o_voip_softphone .o_voip_wrap_up");
    expect(".o_voip_wrap_up select.o_voip_wrap_up_outcome").toHaveValue("answered");
    expect(".o_voip_wrap_up input.o_voip_wrap_up_activity_done").toBeChecked();
    await insertText(
        ".o_voip_wrap_up textarea.o_voip_wrap_up_note",
        "Envío cotización"
    );
    await click(".o_voip_wrap_up .o_voip_wrap_up_save");
    await contains(".o_voip_softphone .o_voip_wrap_up", {count: 0});
    expect(saved).toHaveLength(1);
    expect(saved[0].slice(1)).toEqual([
        "answered",
        "Envío cotización",
        true,
        false,
        false,
    ]);
});

test("AT-27 (R18): wrap-up of a keypad call: no activity option; Skip calls nothing", async () => {
    await startServer();
    const saved = recordRpc("save_wrap_up");
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    await openSoftphone();
    await click(".o_voip_softphone button[title='Open Numpad']");
    await insertText(".o_voip_softphone input.o_numpad_input", "8095550100");
    await click(".o_voip_softphone .o_voip_softphone_footer button[title='Call']");
    await hangUp();
    await contains(".o_voip_softphone .o_voip_wrap_up");
    expect(".o_voip_wrap_up select.o_voip_wrap_up_outcome").toHaveValue("no_answer");
    expect(".o_voip_wrap_up .o_voip_wrap_up_activity_done").toHaveCount(0);
    await click(".o_voip_wrap_up .o_voip_wrap_up_skip");
    await contains(".o_voip_softphone .o_voip_wrap_up", {count: 0});
    expect(saved).toHaveLength(0);
});

test("R18, R21: the follow-up fields are sent when ticked", async () => {
    const pyEnv = await startServer();
    pyEnv["res.partner"].create({
        name: "Ana Pérez",
        display_name: "Ana Pérez",
        phone: "8095550100",
    });
    const saved = recordRpc("save_wrap_up");
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    fakeSip.deliverInvite("8095550100");
    await click(".o_voip_softphone button[title='Accept']");
    await contains(".o_voip_softphone button[title='Mute']");
    fakeSip.hangUp(fakeSip.invitations.at(-1));
    await contains(".o_voip_softphone .o_voip_wrap_up");
    await click(".o_voip_wrap_up input.o_voip_wrap_up_followup");
    await contains(".o_voip_wrap_up input.o_voip_wrap_up_followup_date");
    expect(queryOne(".o_voip_wrap_up input.o_voip_wrap_up_followup_date").value).toBe(
        "2026-12-03"
    );
    expect(".o_voip_wrap_up input.o_voip_wrap_up_followup_summary").toHaveValue(
        "Follow-up call"
    );
    await click(".o_voip_wrap_up .o_voip_wrap_up_save");
    await contains(".o_voip_softphone .o_voip_wrap_up", {count: 0});
    expect(saved[0].slice(1)).toEqual([
        "answered",
        "",
        false,
        "2026-12-03",
        "Follow-up call",
    ]);
});

test("R23: an ambiguous caller lists the candidates; picking one links it", async () => {
    const pyEnv = await startServer();
    const acmeId = pyEnv["res.partner"].create({
        name: "Acme Muebles SRL",
        display_name: "Acme Muebles SRL",
        phone: "8295550102",
    });
    pyEnv["res.partner"].create({
        name: "Bruno Díaz",
        display_name: "Bruno Díaz",
        phone: "(829) 555-0102",
    });
    const linked = recordRpc("set_linked_record");
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    fakeSip.deliverInvite("8295550102");
    await contains(".o_voip_softphone .o_voip_candidate", {count: 2});
    await click(".o_voip_softphone .o_voip_candidate", {text: "Acme Muebles SRL"});
    await contains(".o_voip_softphone .o_voip_call_record", {text: "Acme Muebles SRL"});
    expect(linked[0].slice(1)).toEqual(["res.partner", acmeId]);
    await contains(".o_voip_softphone .o_voip_candidate", {count: 0});
});

test("R23, R36: an unknown caller can be saved as a new contact", async () => {
    await startServer();
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    const actions = [];
    patchWithCleanup(getService("action"), {
        doAction(action, options) {
            actions.push([action, options]);
        },
    });
    fakeSip.deliverInvite("18495550104");
    await contains(".o_voip_softphone .o_voip_unknown_caller", {
        text: "Unknown caller",
    });
    await click(".o_voip_softphone .o_voip_new_contact");
    const [action, options] = actions.at(-1);
    expect(action.res_model).toBe("res.partner");
    expect(action.context).toMatchObject({default_phone: "18495550104"});
    expect(Number.isInteger(action.context.voip_link_call_id)).toBe(true);
    expect(typeof options.onClose).toBe("function");
});
