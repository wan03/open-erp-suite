/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * specs/website_resource_booking.md R30 and R37.
 */
import {Interaction} from "@web/public/interaction";
import {ReCaptcha} from "@google_recaptcha/js/recaptcha";
import {registry} from "@web/core/registry";

/**
 * R30: a page loaded without `tz` is reloaded in the browser's time zone when
 * it differs from the zone used, keeping the other parameters. Changing the
 * zone selector reloads the page in the chosen zone. Without JavaScript the
 * page keeps working in the zone the server chose.
 */
export class BookingTimezone extends Interaction {
    static selector = ".o_wrb_tz_form";
    dynamicContent = {
        "select.o_wrb_tz_select": {"t-on-change": this.onZoneChange},
    };

    start() {
        const params = new URLSearchParams(window.location.search);
        if (params.has("tz")) {
            return;
        }
        let zone = "";
        try {
            zone = Intl.DateTimeFormat().resolvedOptions().timeZone || "";
        } catch {
            return;
        }
        const select = this.el.querySelector("select.o_wrb_tz_select");
        if (!zone || !select || zone === select.value) {
            return;
        }
        params.set("tz", zone);
        window.location.replace(`${window.location.pathname}?${params.toString()}`);
    }

    onZoneChange() {
        this.el.submit();
    }
}

/**
 * R37: when the website has a reCAPTCHA key, the details form sends a token
 * with the booking. Without a key the form is sent as it is.
 */
export class BookingDetailsForm extends Interaction {
    static selector = "form.o_wrb_details_form";
    dynamicContent = {
        _root: {"t-on-submit": this.onSubmit},
    };

    setup() {
        this.recaptcha = new ReCaptcha();
        this.tokenAdded = false;
    }

    async willStart() {
        this.recaptchaLoaded = Boolean(await this.recaptcha.loadLibs());
    }

    async onSubmit(ev) {
        if (!this.recaptchaLoaded || this.tokenAdded) {
            return;
        }
        ev.preventDefault();
        const tokenObj = await this.waitFor(
            this.recaptcha.getToken("website_resource_booking")
        );
        if (tokenObj.token) {
            const input = document.createElement("input");
            input.type = "hidden";
            input.name = "recaptcha_token_response";
            input.value = tokenObj.token;
            this.el.appendChild(input);
        }
        this.tokenAdded = true;
        this.el.submit();
    }
}

registry
    .category("public.interactions")
    .add("website_resource_booking.booking_timezone", BookingTimezone)
    .add("website_resource_booking.booking_details_form", BookingDetailsForm);
