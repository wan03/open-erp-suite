/* Copyright 2026 open-erp-suite contributors
 * License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
 *
 * specs/payment_binance_pay.md R80: the own payment page counts down to the end
 * of the Binance order and checks the transaction state every 5 seconds. Once
 * the state is final it goes to /payment/status; when the time is up it shows
 * the message and the link back to the document. */
import {Interaction} from "@web/public/interaction";
import {registry} from "@web/core/registry";

const POLL_DELAY = 5000;
const FINAL_STATES = new Set(["authorized", "done", "cancel", "error"]);

function pad(value) {
    return String(value).padStart(2, "0");
}

export class BinancePayPage extends Interaction {
    static selector = "[data-binance-pay-page]";

    setup() {
        this.stateUrl = this.el.dataset.stateUrl;
        this.expireAt = parseInt(this.el.dataset.expire || "0", 10);
        this.countdownEl = this.el.querySelector("[name='binance_countdown']");
        this.countdownBlockEl = this.el.querySelector(
            "[name='binance_countdown_block']"
        );
        this.expiredEl = this.el.querySelector("[name='binance_expired']");
        this.optionsEl = this.el.querySelector("[name='binance_pay_options']");
        this.expired = false;
    }

    start() {
        this.tick();
        const tickId = setInterval(() => this.tick(), 1000);
        this.registerCleanup(() => clearInterval(tickId));
        this.schedulePoll();
    }

    tick() {
        if (this.expired || !this.expireAt) {
            return;
        }
        const left = Math.max(0, Math.floor((this.expireAt - Date.now()) / 1000));
        const hours = Math.floor(left / 3600);
        const minutes = Math.floor((left % 3600) / 60);
        const seconds = left % 60;
        this.countdownEl.textContent = hours
            ? `${hours}:${pad(minutes)}:${pad(seconds)}`
            : `${pad(minutes)}:${pad(seconds)}`;
        if (left === 0) {
            this.expired = true;
            this.countdownBlockEl.classList.add("d-none");
            this.optionsEl.classList.add("d-none");
            this.expiredEl.classList.remove("d-none");
        }
    }

    schedulePoll() {
        this.waitForTimeout(() => this.poll(), POLL_DELAY);
    }

    async poll() {
        let state = null;
        try {
            const response = await this.waitFor(
                fetch(this.stateUrl, {credentials: "same-origin"})
            );
            if (response.ok) {
                state = (await this.waitFor(response.json())).state;
            }
        } catch {
            // The connection dropped: try again at the next turn.
        }
        if (FINAL_STATES.has(state)) {
            window.location.assign("/payment/status");
            return;
        }
        this.schedulePoll();
    }
}

registry
    .category("public.interactions")
    .add("payment_binance_merchant.pay_page", BinancePayPage);
