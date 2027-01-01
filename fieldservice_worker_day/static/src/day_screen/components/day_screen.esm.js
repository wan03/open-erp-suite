/**
 * The phone page /mi-dia (spec sections J, K, N-P): the status line, the
 * messages that cannot be missed, the day list and, by address, an order, its
 * signature page and the list of changes not applied.
 */

import {Component, onMounted, onWillUnmount, useState} from "@odoo/owl";
import {_t} from "@web/core/l10n/translation";
import {sprintf} from "@web/core/utils/strings";

import {addressText, formatTime, orderProgress, orderStatus} from "../model.esm";
import {OrderPage} from "./order_page.esm";
import {SignaturePage} from "./signature_page.esm";

/** `#/orden/101`, `#/orden/101/firma`, `#/no-aplicados`, or the list. */
export function parseRoute(hash) {
    const match = /^#\/orden\/(\d+)(\/firma)?$/.exec(hash || "");
    if (match) {
        return {name: match[2] ? "signature" : "order", orderId: Number(match[1])};
    }
    if (hash === "#/no-aplicados") {
        return {name: "rejected"};
    }
    return {name: "list"};
}

export class DayCard extends Component {
    static template = "fieldservice_worker_day.DayCard";
    static props = ["order", "tz", "showCompany", "revision?"];

    get address() {
        return addressText(this.props.order.location);
    }

    get time() {
        return formatTime(this.props.order.scheduled_start, this.props.tz);
    }

    get progress() {
        const {answered, total} = orderProgress(this.props.order);
        return `${answered}/${total}`;
    }

    get status() {
        return orderStatus(this.props.order);
    }
}

export class DayScreen extends Component {
    static template = "fieldservice_worker_day.DayScreen";
    static components = {DayCard, OrderPage, SignaturePage};
    static props = ["controller"];

    setup() {
        this.ctl = this.props.controller;
        this.cs = useState(this.ctl.state);
        this.route = useState({...parseRoute(window.location.hash)});
        this.ui = useState({showDone: false});
        const onHash = () =>
            Object.assign(
                this.route,
                {orderId: null},
                parseRoute(window.location.hash)
            );
        onMounted(() => {
            window.addEventListener("hashchange", onHash);
            if (this.cs.phase === "loading" && !this.ctl.started) {
                this.ctl.started = true;
                this.ctl.start();
            }
        });
        onWillUnmount(() => window.removeEventListener("hashchange", onHash));
    }

    get order() {
        const id = this.route.orderId;
        return this.cs.day?.orders.find((order) => order.id === id) || null;
    }

    go(hash) {
        window.location.hash = hash;
        Object.assign(this.route, {orderId: null}, parseRoute(hash));
    }

    get statusText() {
        return this.ctl.statusText(this.cs);
    }

    get rejectedLinkText() {
        return sprintf(String(_t("Not applied (%(n)s)")), {n: this.cs.rejected.length});
    }

    get showCompany() {
        return (this.cs.day?.companies || 0) > 1;
    }

    answerConfirm(value) {
        this.cs.confirm?.resolve(value);
    }
}
