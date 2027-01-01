/**
 * The Spanish catalogue of the day screen, as the page gets it from
 * i18n/es.po (controllers/day_screen.py). GENERATED from es.po by
 * tests/test_day_screen_translations.py (`write_catalogue_fixture`), which
 * also fails when this file and es.po differ. Do not edit by hand.
 */

import { beforeEach } from "@odoo/hoot";
import { patchWithCleanup } from "@web/../tests/web_test_helpers";
import { translatedTerms, translationLoaded } from "@web/core/l10n/translation";

// prettier-ignore
export const DAY_SCREEN_ES = {};

/** Show the day screen in Spanish in the tests of this file. */
export function useDayScreenSpanish() {
    beforeEach(() => {
        patchWithCleanup(translatedTerms, {
            [translationLoaded]: true,
            fieldservice_worker_day: DAY_SCREEN_ES,
        });
    });
}
