/*
    Copyright 2027 open-erp-suite contributors
    License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

    Issue #323: the documents tab of an invoice, seen on screen, in Spanish.
    Each tour is started by account_dms_field/tests/test_tour.py, which
    describes the made-up data.
*/
import {registry} from "@web/core/registry";

const openDocumentsTab = [
    {
        content: "The invoice form is open",
        trigger: ".o_form_view .o_notebook",
    },
    {
        content: "Open the documents tab",
        trigger: ".o_notebook .nav-link:contains(Documentos)",
        run: "click",
    },
];

const treeNames = () =>
    [...document.querySelectorAll(".dms_tree .jstree-anchor")].map((anchor) =>
        anchor.textContent.trim()
    );

const treeLacks = (name) => ({
    content: `The tree does not show ${name}`,
    trigger: ".dms_tree .jstree-anchor",
    run() {
        if (treeNames().some((text) => text.includes(name))) {
            throw new Error(`The tree shows ${name}: ${treeNames().join(", ")}`);
        }
    },
});

const invoiceFiles = [
    {
        content: "The invoice's file is listed",
        trigger: ".dms_tree .jstree-anchor:contains(contrato.pdf)",
    },
    {
        content: "So is the file of its subfolder",
        trigger: ".dms_tree .jstree-anchor:contains(anexo.txt)",
    },
    treeLacks("secreto-b.pdf"),
    treeLacks("anexo-b.txt"),
];

const rowTexts = (selector) =>
    [...document.querySelectorAll(selector)].map((cell) => cell.textContent.trim());

registry.category("web_tour.tours").add("account_dms_field_invoice_tour", {
    steps: () => [
        ...openDocumentsTab,
        ...invoiceFiles,
        {
            content: "Select the invoice's folder",
            trigger: ".dms_tree > ul > li:first-child > .jstree-anchor",
            run: "click",
        },
        {
            content: "Its preview says how many files it holds",
            trigger: ".o_preview_directory p:contains(Archivos) span:contains(2)",
        },
        {
            content: "Drop a new file on the folder of the posted invoice",
            trigger: ".dms_document_col_preview .o_preview_directory",
            run() {
                const data = new DataTransfer();
                data.items.add(
                    new File(["Recibo ficticio"], "recibo.txt", {type: "text/plain"})
                );
                document.querySelector(".dms_document_col_preview").dispatchEvent(
                    new DragEvent("drop", {
                        dataTransfer: data,
                        bubbles: true,
                        cancelable: true,
                    })
                );
            },
        },
        {
            content: "The new file is in the invoice's folder",
            trigger: ".dms_tree .jstree-anchor:contains(recibo.txt)",
        },
    ],
});

registry.category("web_tour.tours").add("account_dms_field_cancelled_tour", {
    steps: () => [...openDocumentsTab, ...invoiceFiles],
});

registry.category("web_tour.tours").add("account_dms_field_entry_tour", {
    steps: () => [
        {
            content: "The journal entry's form is open",
            trigger: ".o_form_view .o_notebook .nav-link",
        },
        {
            content: "It has no documents tab",
            trigger: ".o_form_view .o_notebook",
            run() {
                if (rowTexts(".o_notebook .nav-link").includes("Documentos")) {
                    throw new Error("A journal entry shows a documents tab");
                }
            },
        },
    ],
});

registry.category("web_tour.tours").add("account_dms_field_no_rights_files_tour", {
    steps: () => [
        {
            content: "The files list is shown",
            trigger: ".o_list_view",
        },
        {
            content: "It lists no file of an invoice",
            trigger: ".o_list_view",
            run() {
                const shown = rowTexts(".o_list_view .o_data_row td[name='name']");
                const names = ["contrato", "anexo", "secreto"];
                if (shown.some((text) => names.some((name) => text.includes(name)))) {
                    throw new Error(`Rows shown: ${shown.join(", ")}`);
                }
            },
        },
    ],
});

registry.category("web_tour.tours").add("account_dms_field_no_rights_folders_tour", {
    steps: () => [
        {
            content: "The archive folder is listed, with nothing in it for Bruno",
            trigger:
                ".o_list_view .o_data_row:has(td[name='name']:contains(Archivo de facturas))",
            run() {
                const row = [...document.querySelectorAll(".o_data_row")].find(
                    (tr) =>
                        tr.querySelector("td[name='name']").textContent.trim() ===
                        "Archivo de facturas"
                );
                for (const name of ["count_files", "count_directories"]) {
                    const text = row.querySelector(`td[name='${name}']`).textContent;
                    if (text.trim() !== "0") {
                        throw new Error(`${name} of the archive is ${text}`);
                    }
                }
            },
        },
        {
            content: "No folder of an invoice is listed",
            trigger: ".o_list_view .o_data_row",
            run() {
                const shown = rowTexts(".o_list_view .o_data_row");
                if (shown.some((text) => text.includes("Draft Invoice"))) {
                    throw new Error(`Rows shown: ${shown.join(" | ")}`);
                }
            },
        },
    ],
});

registry.category("web_tour.tours").add("account_dms_field_no_rights_groups_tour", {
    steps: () => [
        {
            content: "The access groups list shows the invoicing group",
            trigger: ".o_list_view .o_data_row td[name='name']:contains(Facturación)",
        },
        {
            content: "but no group made for an invoice",
            trigger: ".o_list_view .o_data_row",
            run() {
                const shown = rowTexts(".o_list_view .o_data_row td[name='name']");
                if (shown.some((text) => text.includes("Journal Entry"))) {
                    throw new Error(`Rows shown: ${shown.join(", ")}`);
                }
            },
        },
    ],
});

// Issue #328: posting the invoice on screen renames its folder.
registry.category("web_tour.tours").add("account_dms_field_post_tour", {
    steps: () => [
        {
            content: "The draft invoice's form is open",
            trigger: ".o_form_view .o_notebook",
        },
        {
            content: "Confirm the invoice",
            trigger: ".o_form_view .o_statusbar_buttons button[name='action_post']",
            run: "click",
        },
        {
            content: "The invoice is posted",
            trigger: ".o_form_view .o_statusbar_buttons button[name='button_draft']",
        },
        ...openDocumentsTab,
        ...invoiceFiles,
    ],
});

// Issue #328: the posted invoice's folder, among the subfolders of the folder that
// holds the invoices' folders, carries the invoice's number.
registry.category("web_tour.tours").add("account_dms_field_posted_folder_list_tour", {
    steps: () => [
        {
            content: "The folder's subfolders are shown",
            trigger: ".o_form_view .o_data_row td[name='name']",
        },
        {
            content: "The invoice's folder is listed under the invoice's number",
            trigger: ".o_form_view .o_data_row td[name='name']",
            run() {
                const names = [
                    ...document.querySelectorAll(".o_data_row td[name='name']"),
                ].map((cell) => cell.textContent.trim());
                if (!names.some((name) => /^INV-\d{4}-\d+$/.test(name))) {
                    throw new Error(`Folders listed: ${names.join(", ")}`);
                }
                if (names.includes("Draft Invoice")) {
                    throw new Error(`Old name listed: ${names.join(", ")}`);
                }
            },
        },
    ],
});
