/*
    Copyright 2026 open-erp-suite contributors
    License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

    In browser tours (web.assets_tests only), the softphone loads the fake SIP
    agent instead of SIP.js, so that no socket is ever opened.
*/
import {fakeSip, installFakeSip} from "../fake_sip/fake_sip.esm";

installFakeSip();
fakeSip.markBody = true;
window.voipFakeSip = fakeSip;
