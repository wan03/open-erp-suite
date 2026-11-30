/*
    Copyright 2026 open-erp-suite contributors
    License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

    specs/voip_oca_crm.md, tours 28, 29 and 30, against the fake SIP agent
    that voip_oca_call_log loads in tours.
*/
import {registry} from "@web/core/registry";

const fakeSip = () => window.voipFakeSip;

const waitConnected = {
    content: "Wait for the softphone to connect to the fake SIP agent",
    trigger: "body.o_voip_fake_sip_started",
};

const hangUp = {
    content: "Hang up",
    trigger: ".o_voip_softphone .o_voip_softphone_footer button.text-danger",
    run: "click",
};

// Tour 28 (R5, R10, R17, R18, R19)
registry.category("web_tour.tours").add("voip_oca_crm_tour_click_to_call", {
    steps: () => [
        waitConnected,
        {
            content: "Click the lead's phone number (the link shows on hover)",
            trigger: ".o_form_view .o_field_phone a.o_phone_form_link:not(:visible)",
            run: "click",
        },
        {
            content: "The widget shows the call to the lead",
            trigger:
                ".o_voip_softphone .o_voip_call_record:contains(20 sillas de oficina)",
        },
        {
            content: "The far end answers",
            trigger: ".o_voip_softphone .o_voip_softphone_footer button.text-danger",
            run() {
                fakeSip().answer();
            },
        },
        {
            content: "The call is established",
            trigger: ".o_voip_softphone button[title='Mute']",
        },
        hangUp,
        {
            content: "Pick the outcome in the wrap-up panel",
            trigger: ".o_voip_wrap_up select.o_voip_wrap_up_outcome",
            run: "select answered",
        },
        {
            content: "Write the note",
            trigger: ".o_voip_wrap_up textarea.o_voip_wrap_up_note",
            run: "edit Envío cotización",
        },
        {
            content: "Save the wrap-up",
            trigger: ".o_voip_wrap_up .o_voip_wrap_up_save",
            run: "click",
        },
        {
            content: "The lead's chatter shows the call note",
            trigger:
                ".o-mail-Message:contains(Outgoing call to +1 809-555-0101 by Sam Seller):contains(Talked.):contains(Envío cotización)",
        },
    ],
});

// Tour 29 (R23, R34)
registry.category("web_tour.tours").add("voip_oca_crm_tour_incoming_lead", {
    steps: () => [
        waitConnected,
        {
            content: "An incoming call from Ana's number",
            trigger: "body.o_voip_fake_sip_started",
            run() {
                fakeSip().deliverInvite("18095550100");
            },
        },
        {
            content: "The pop-up names Ana",
            trigger: ".o_voip_softphone:contains(Ana Pérez)",
        },
        {
            content: "The pop-up lists Ana's lead with stage and salesperson; open it",
            trigger:
                ".o_voip_softphone .o_voip_lead:contains(Mesa de reuniones):contains(New):contains(Sam Seller)",
            run: "click",
        },
        {
            content: "The lead form opens",
            trigger: ".o_breadcrumb:contains(Mesa de reuniones)",
        },
        {
            content: "Answer",
            trigger: ".o_voip_softphone button[title='Accept']",
            run: "click",
        },
        {
            content: "The call is established",
            trigger: ".o_voip_softphone button[title='Mute']",
        },
        hangUp,
        {
            content: "Skip the wrap-up",
            trigger: ".o_voip_wrap_up .o_voip_wrap_up_skip",
            run: "click",
        },
        {
            content: "The wrap-up panel is closed",
            trigger: ".o_voip_softphone:not(:has(.o_voip_wrap_up))",
        },
    ],
});

// Tour 30 (R36)
registry.category("web_tour.tours").add("voip_oca_crm_tour_unknown_caller", {
    steps: () => [
        waitConnected,
        {
            content: "An incoming call from an unknown number",
            trigger: "body.o_voip_fake_sip_started",
            run() {
                fakeSip().deliverInvite("18495550104");
            },
        },
        {
            content: "The pop-up says the caller is unknown",
            trigger:
                ".o_voip_softphone .o_voip_unknown_caller:contains(Unknown caller)",
        },
        {
            content: "It shows the number in international form",
            trigger:
                ".o_voip_softphone .o_voip_caller_number:contains(+1 849-555-0104)",
        },
        {
            content: "Create a lead",
            trigger: ".o_voip_softphone .o_voip_new_lead",
            run: "click",
        },
        {
            content: "Name the lead",
            trigger:
                ".modal .o_form_view .o_field_widget[name='name'] :is(input, textarea)",
            run: "edit Lead desde llamada",
        },
        {
            content: "Save it",
            trigger: ".modal .o_form_button_save",
            run: "click",
        },
        {
            content: "The dialog is closed and the call shows the new lead",
            trigger:
                "body:not(:has(.modal)) .o_voip_softphone .o_voip_call_record:contains(Lead desde llamada)",
        },
    ],
});
