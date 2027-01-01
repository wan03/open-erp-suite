/* global SignaturePad */
/**
 * On-site signature (spec R69-R71): the summary the customer signs, the
 * signer's name (and identity number with L3 = name_id), and Community's
 * drawing pad library in draw mode only. «Aceptar firma» keeps everything on
 * the phone before anything is sent.
 */

import {Component, onMounted, onWillUnmount, useRef, useState} from "@odoo/owl";

import {
    answerText,
    formatDuration,
    intervalMinutes,
    isAnswered,
    visibleLines,
} from "../model.esm";

export class SignaturePage extends Component {
    static template = "fieldservice_worker_day.SignaturePage";
    static props = ["controller", "order", "revision?", "go"];

    setup() {
        this.ctl = this.props.controller;
        this.cs = useState(this.ctl.state);
        this.local = useState({name: "", idNumber: "", hasStroke: false, busy: false});
        this.canvasRef = useRef("canvas");
        onMounted(() => this.setupPad());
        onWillUnmount(() => this.pad?.off?.());
    }

    setupPad() {
        const canvas = this.canvasRef.el;
        if (!canvas) {
            return;
        }
        const ratio = Math.max(window.devicePixelRatio || 1, 1);
        canvas.width = (canvas.offsetWidth || 320) * ratio;
        canvas.height = (canvas.offsetHeight || 180) * ratio;
        canvas.getContext("2d").scale(ratio, ratio);
        if (typeof SignaturePad === "undefined") {
            return;
        }
        this.pad = new SignaturePad(canvas, {
            penColor: "#0b2a4a",
            backgroundColor: "rgb(255,255,255)",
            minWidth: 1.5,
            maxWidth: 3,
        });
        this.pad.addEventListener("endStroke", () => {
            this.local.hasStroke = !this.pad.isEmpty();
        });
    }

    get order() {
        return this.props.order;
    }

    get askId() {
        return this.cs.settings.signer_id_mode === "name_id";
    }

    get lines() {
        return visibleLines(this.order).filter(
            (line) => line.kind !== "section" && isAnswered(line)
        );
    }

    answer(line) {
        return answerText(line);
    }

    get totalTime() {
        return formatDuration(intervalMinutes(this.order, this.ctl.nowIso()));
    }

    get summary() {
        return this.ctl.signatureSummaryFor(this.order.id, {
            signerName: this.local.name,
            signerIdNumber: this.local.idNumber,
        });
    }

    clearPad() {
        this.pad?.clear();
        this.local.hasStroke = false;
    }

    async canvasPng() {
        const canvas = this.canvasRef.el;
        const blob = await new Promise((resolve) =>
            canvas.toBlob(resolve, "image/png")
        );
        return blob.arrayBuffer();
    }

    async accept() {
        if (!this.local.hasStroke || this.local.busy) {
            return;
        }
        this.local.busy = true;
        try {
            const png = await this.canvasPng();
            const change = await this.ctl.acceptSignature(this.order.id, {
                signerName: this.local.name,
                signerIdNumber: this.local.idNumber,
                png,
            });
            if (change) {
                this.props.go(`#/orden/${this.order.id}`);
            }
        } finally {
            this.local.busy = false;
        }
    }
}
