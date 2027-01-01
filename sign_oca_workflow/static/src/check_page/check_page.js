// @odoo-module ignore
/* Copyright 2026 open-erp-suite contributors
   License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl). */

/*
 * The public check page (specs/sign_oca_workflow.md R82): the SHA-256 of the
 * chosen file is computed here, with the Web Crypto API; only the fingerprint and
 * the code are sent. The file input has no name and the form is never submitted
 * as such.
 */
(function () {
    "use strict";

    async function sha256Hex(file) {
        const digest = await window.crypto.subtle.digest(
            "SHA-256",
            await file.arrayBuffer()
        );
        return Array.from(new Uint8Array(digest))
            .map((byte) => byte.toString(16).padStart(2, "0"))
            .join("");
    }

    function start() {
        const form = document.querySelector(".o_sign_workflow_check");
        if (!form) {
            return;
        }
        const code = form.querySelector("#o_sign_workflow_check_code");
        const fingerprint = form.querySelector("#o_sign_workflow_check_sha256");
        const fileBox = form.querySelector(".o_sign_workflow_check_file");
        const file = form.querySelector("#o_sign_workflow_check_pdf");
        const result = document.querySelector(".o_sign_workflow_check_result");
        const canHash = Boolean(
            window.isSecureContext && window.crypto && window.crypto.subtle
        );
        if (canHash) {
            fileBox.classList.remove("d-none");
            file.addEventListener("change", async () => {
                if (file.files.length) {
                    fingerprint.value = await sha256Hex(file.files[0]);
                }
            });
        }
        form.addEventListener("submit", async (event) => {
            event.preventDefault();
            if (canHash && file.files.length && !fingerprint.value) {
                fingerprint.value = await sha256Hex(file.files[0]);
            }
            const response = await window.fetch("/verificar-firma/consulta", {
                method: "POST",
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({
                    jsonrpc: "2.0",
                    method: "call",
                    id: Date.now(),
                    params: {code: code.value, sha256: fingerprint.value},
                }),
            });
            const payload = await response.json();
            const answer = payload.result || {};
            result.textContent = answer.message || "";
            result.classList.remove("d-none", "alert-success", "alert-warning");
            result.classList.add(answer.found ? "alert-success" : "alert-warning");
        });
    }

    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", start);
    } else {
        start();
    }
})();
