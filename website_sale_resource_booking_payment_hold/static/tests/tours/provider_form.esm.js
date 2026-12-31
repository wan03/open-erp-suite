/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * specs/payment_btcpay_coins.md R105: the booking hold setting on a payment
 * provider's form, with its Spanish label. */
import {registry} from "@web/core/registry";

registry
    .category("web_tour.tours")
    .add("website_sale_resource_booking_payment_hold_provider", {
        steps: () => [
            {
                content: "Open the configuration tab",
                trigger: ".o_form_view .o_notebook a[name='configuration']",
                run: "click",
            },
            {
                content: "The setting has its Spanish label",
                trigger:
                    ".o_form_view label[for^='booking_hold_hours']:contains('Mantener reservas mientras se confirma el pago (horas)')",
            },
            {
                content: "Hold bookings for 48 hours",
                trigger: ".o_form_view div[name='booking_hold_hours'] input",
                run: "edit 48",
            },
            {
                content: "Save",
                trigger: ".o_form_view .o_form_button_save",
                run: "click",
            },
            {
                content: "Saved",
                trigger:
                    ".o_form_view .o_form_saved div[name='booking_hold_hours'] input:value(48)",
            },
        ],
    });
