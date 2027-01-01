/**
 * One order on the phone (spec R51-R56, R57-R59, R65-R68, R73, R76, R78).
 */

import {Component, useState} from "@odoo/owl";
import {_t} from "@web/core/l10n/translation";
import {sprintf} from "@web/core/utils/strings";

import {
    addressText,
    formatDate,
    formatDuration,
    formatTime,
    hasValidSignature,
    intervalMinutes,
    isDone,
    orderBlockers,
    orderProgress,
    orderStatus,
    runningInterval,
    searchProducts,
    visibleLines,
} from "../model.esm";
import {WorksheetLine} from "./worksheet_line.esm";

export class OrderPage extends Component {
    static template = "fieldservice_worker_day.OrderPage";
    static components = {WorksheetLine};
    static props = ["controller", "order", "revision?", "go"];

    setup() {
        this.ctl = this.props.controller;
        this.cs = useState(this.ctl.state);
        const draft = this.ctl.draft(this.props.order.id, "notes");
        this.local = useState({
            notes: draft ? draft.raw : this.props.order.notes || "",
            search: "",
            productId: null,
            quantity: "1",
            other: false,
            description: "",
        });
    }

    get order() {
        return this.props.order;
    }

    get address() {
        return addressText(this.order.location);
    }

    get readonly() {
        return isDone(this.order);
    }

    get time() {
        return formatTime(this.order.scheduled_start, this.cs.tz);
    }

    get lines() {
        return visibleLines(this.order);
    }

    get progress() {
        return orderProgress(this.order);
    }

    get progressText() {
        const {answered, total} = this.progress;
        return sprintf(String(_t("%(r)s of %(t)s required answered")), {
            r: answered,
            t: total,
        });
    }

    get signedText() {
        const signature = this.order.signature;
        const when = signature.captured_at
            ? `${formatDate(signature.captured_at, this.cs.tz)} ${formatTime(signature.captured_at, this.cs.tz)}`
            : "";
        return sprintf(String(_t("Signed by %(name)s %(when)s")), {
            name: signature.signer_name,
            when,
        }).trim();
    }

    get blockers() {
        return orderBlockers(this.order);
    }

    get status() {
        return orderStatus(this.order);
    }

    get running() {
        return runningInterval(this.order);
    }

    get timerAction() {
        if (this.running) {
            return "pause";
        }
        return (this.order.intervals || []).length ? "resume" : "start";
    }

    get totalTime() {
        return formatDuration(intervalMinutes(this.order, this.ctl.nowIso()));
    }

    intervalText(interval) {
        const start = formatTime(interval.start, this.cs.tz);
        const stop = interval.stop ? formatTime(interval.stop, this.cs.tz) : "…";
        return `${start} – ${stop}`;
    }

    get signatureValid() {
        return hasValidSignature(this.order);
    }

    get signatureSuperseded() {
        return Boolean(this.order.signature) && !hasValidSignature(this.order);
    }

    get productResults() {
        return searchProducts(this.ctl.data.products, this.local.search);
    }

    get chosenProduct() {
        return (
            this.ctl.data.products.find((p) => p.id === this.local.productId) || null
        );
    }

    onTimer() {
        const id = this.order.id;
        if (this.timerAction === "pause") {
            this.ctl.pauseTimer(id);
        } else if (this.timerAction === "resume") {
            this.ctl.resumeTimer(id);
        } else {
            this.ctl.startTimer(id);
        }
    }

    onNotesInput(ev) {
        this.local.notes = ev.target.value;
        this.ctl.typeNotes(this.order.id, ev.target.value);
    }

    chooseProduct(product) {
        this.local.productId = product.id;
        this.local.search = product.name;
    }

    async addMaterial() {
        const change = await this.ctl.addMaterial(this.order.id, {
            product_id: this.local.other ? null : this.local.productId,
            description: this.local.other ? this.local.description : "",
            quantity: this.local.quantity,
        });
        if (change) {
            Object.assign(this.local, {
                search: "",
                productId: null,
                quantity: "1",
                description: "",
            });
        }
    }

    complete() {
        this.ctl.complete(this.order.id);
    }
}
