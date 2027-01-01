/**
 * Starts the day screen on /mi-dia (spec R42). The page is shown in Spanish
 * whatever the user's language (section 1): the page shell carries the
 * Spanish catalogue, so no translation is downloaded and the page also opens
 * offline (R93).
 */

import {whenReady} from "@odoo/owl";
import {localization} from "@web/core/l10n/localization";
import {
    translatedTerms,
    translatedTermsGlobal,
    translationIsReady,
    translationLoaded,
} from "@web/core/l10n/translation";
import {registry} from "@web/core/registry";
import {mountComponent} from "@web/env";

import {DayScreen} from "./components/day_screen.esm";
import {DayController} from "./controller.esm";
import {makeBrowserPlatform} from "./platform.esm";
import {registerServiceWorker} from "./service_worker_client.esm";

function dayScreenLocalization(catalogue) {
    return {
        start() {
            translatedTerms.fieldservice_worker_day = {...catalogue};
            Object.assign(translatedTermsGlobal, catalogue);
            translatedTerms[translationLoaded] = true;
            translationIsReady.resolve(true);
            Object.assign(localization, {
                code: "es_DO",
                dateFormat: "dd/MM/yyyy",
                timeFormat: "HH:mm",
                dateTimeFormat: "dd/MM/yyyy HH:mm",
                decimalPoint: ".",
                thousandsSep: ",",
                grouping: [3, 0],
                direction: "ltr",
                multiLang: false,
                weekStart: 1,
            });
            return localization;
        },
    };
}

export async function startDayScreen(boot) {
    await whenReady();
    registry
        .category("services")
        .add("localization", dayScreenLocalization(boot.catalogue || {}), {
            force: true,
        });
    const controller = new DayController({platform: makeBrowserPlatform(), boot});
    const target = document.createElement("div");
    target.className = "o_fsm_day_root";
    document.body.appendChild(target);
    await mountComponent(DayScreen, target, {props: {controller}});
    document.getElementById("fsm_day_shell_loading")?.remove();
    registerServiceWorker(controller, boot);
    return controller;
}
