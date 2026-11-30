/*
    Copyright 2026 open-erp-suite contributors
    License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

    specs/voip_oca_crm.md, JS unit test 23 (lead form) and the lead part of
    the pop-up (R23, R34, R36).
*/
import {
    VoipCall,
    fakeSip,
    setupConnectedSoftphone,
    voipCallLogModels,
} from "@voip_oca_call_log/../tests/voip_call_log_test_helpers.esm";
import {animationFrame, queryOne} from "@odoo/hoot-dom";
import {
    click,
    contains,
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
import {CrmLead} from "@crm/../tests/mock_server/mock_models/crm_lead";

describe.current.tags("desktop");

class VoipCallCrm extends VoipCall {
    _identify(number) {
        const result = super._identify(number);
        const digits = (number || "").replace(/\D/g, "").slice(-10);
        const partnerIds = result.partners.map((p) => p.id);
        result.leads = this.env["crm.lead"]
            .search_read([], ["id", "name", "phone", "partner_id"])
            .filter(
                (lead) =>
                    (lead.phone &&
                        lead.phone.replace(/\D/g, "").slice(-10) === digits) ||
                    (lead.partner_id && partnerIds.includes(lead.partner_id[0]))
            )
            .map((lead) => ({
                id: lead.id,
                name: lead.name,
                stage: "New",
                user: "Sam Seller",
                expected_revenue: "$ 1,500.00",
            }));
        return result;
    }
    _callData(id) {
        const [call] = this.browse(id);
        return {
            ...super._callData(id),
            leadDefaults: {
                default_phone: call.phone_number,
                default_user_id: call.user_id,
            },
        };
    }
}

defineModels({...voipCallLogModels, CrmLead, VoipOcaCall: VoipCallCrm});

async function waitAgentConnected() {
    await contains(".o_menu_systray .o_nav_entry[title='Softphone']");
    for (let i = 0; i < 20 && !fakeSip.userAgent?.started; i++) {
        await animationFrame();
    }
    expect(Boolean(fakeSip.userAgent?.started)).toBe(true);
}

test("AT-23 (R5, R35): clicking a lead's number links the call to the lead", async () => {
    const pyEnv = await startServer();
    const leadId = pyEnv["crm.lead"].create({
        name: "20 sillas de oficina",
        phone: "(809) 555-0101",
    });
    const created = [];
    onRpc("voip.call", "create_call", ({args}) => {
        created.push(args[0]);
    });
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    await openFormView("crm.lead", leadId, {
        arch: `<form><field name="name"/><field name="phone" widget="phone"/></form>`,
    });
    await click(".o_field_phone a.o_phone_form_link");
    await contains(".o_voip_softphone .o_voip_softphone_footer button.text-danger");
    expect(created).toHaveLength(1);
    expect(created[0]).toMatchObject({res_model: "crm.lead", res_id: leadId});
    expect(fakeSip.dialled).toEqual(["sip:18095550101@pbx.example.test"]);
});

test("R23, R34: the pop-up lists the caller's open leads; clicking one opens and links it", async () => {
    const pyEnv = await startServer();
    const leadId = pyEnv["crm.lead"].create({
        name: "20 sillas de oficina",
        phone: "(809) 555-0101",
    });
    pyEnv["crm.lead"].create({name: "Otra sin teléfono"});
    const linked = [];
    onRpc("voip.call", "set_linked_record", ({args}) => {
        linked.push(args.slice(1));
    });
    setupConnectedSoftphone();
    await start();
    await waitAgentConnected();
    const actions = [];
    patchWithCleanup(getService("action"), {
        doAction(action) {
            actions.push(action);
        },
    });
    fakeSip.deliverInvite("8095550101");
    await contains(".o_voip_softphone .o_voip_lead", {count: 1});
    await contains(".o_voip_softphone .o_voip_lead", {text: "20 sillas de oficina"});
    const details = queryOne(".o_voip_softphone .o_voip_lead").textContent;
    for (const text of ["New", "Sam Seller", "$ 1,500.00"]) {
        expect(details).toInclude(text);
    }
    await click(".o_voip_softphone .o_voip_lead");
    await animationFrame();
    expect(linked).toEqual([["crm.lead", leadId]]);
    expect(actions.at(-1)).toMatchObject({res_model: "crm.lead", res_id: leadId});
    expect(actions.at(-1).target).not.toBe("new");
});

test("R36: an unknown caller can be saved as a new lead", async () => {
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
    await contains(".o_voip_softphone .o_voip_unknown_caller");
    await click(".o_voip_softphone .o_voip_new_lead");
    const [action, options] = actions.at(-1);
    expect(action.res_model).toBe("crm.lead");
    expect(action.target).toBe("new");
    expect(action.context).toMatchObject({default_phone: "18495550104"});
    expect(Number.isInteger(action.context.default_user_id)).toBe(true);
    expect(Number.isInteger(action.context.voip_link_call_id)).toBe(true);
    expect(typeof options.onClose).toBe("function");
});
