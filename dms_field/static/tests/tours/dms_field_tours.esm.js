/*
    Copyright 2026 open-erp-suite contributors
    License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

    Issue #309 (survey T5): the folder of a contact, seen on screen, in
    Spanish. Each tour is started by dms_field/tests/test_tour.py, which
    describes the made-up data.
*/
import {registry} from "@web/core/registry";

const openDocumentsTab = [
    {
        content: "The contact form is open",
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

registry.category("web_tour.tours").add("dms_field_record_tour", {
    steps: () => [
        ...openDocumentsTab,
        {
            content: "The contact's file is listed",
            trigger: ".dms_tree .jstree-anchor:contains(contrato.pdf)",
        },
        {
            content: "So is the file of its subfolder",
            trigger: ".dms_tree .jstree-anchor:contains(anexo.txt)",
        },
        {
            content: "A name that looks like HTML is shown as typed, never as markup",
            trigger: ".dms_tree .jstree-anchor:contains(cursiva)",
            run() {
                if (!treeNames().includes("<i>cursiva<i>.txt")) {
                    throw new Error(`Names shown: ${treeNames().join(", ")}`);
                }
                if (document.querySelector(".dms_tree .jstree-anchor i:not([class])")) {
                    throw new Error("The file name was rendered as HTML");
                }
            },
        },
        treeLacks("secreto-b.pdf"),
        {
            content: "Select the file",
            trigger: ".dms_tree .jstree-anchor:contains(contrato.pdf)",
            run: "click",
        },
        {
            content: "Its preview reads in Spanish",
            trigger: ".o_preview_directory .bottom_buttons a:contains(Descargar)",
        },
    ],
});

registry.category("web_tour.tours").add("dms_field_other_model_tour", {
    steps: () => [
        ...openDocumentsTab,
        {
            content: "The contact's own file is listed",
            trigger: ".dms_tree .jstree-anchor:contains(contrato.pdf)",
        },
        {
            content:
                "Only the contact's folder is shown, not a folder of another model",
            trigger: ".dms_tree .jstree-anchor:contains(contrato.pdf)",
            run() {
                const roots = document.querySelectorAll(
                    ".dms_tree > ul.jstree-container-ul > li"
                );
                if (roots.length !== 1) {
                    throw new Error(`${roots.length} folders shown at the top`);
                }
            },
        },
        treeLacks("plantilla.txt"),
    ],
});

registry.category("web_tour.tours").add("dms_field_no_group_tour", {
    steps: () => [
        ...openDocumentsTab,
        {
            content: "The tab offers no folder of the contact",
            trigger: ".o_dms_add_directory:not(.o_hidden)",
        },
        {
            content: "No file of the contact is shown",
            trigger: ".dms_treeview",
            run() {
                const names = treeNames();
                if (names.some((n) => n.includes("contrato") || n.includes("anexo"))) {
                    throw new Error(`The tree shows: ${names.join(", ")}`);
                }
            },
        },
    ],
});

registry.category("web_tour.tours").add("dms_field_files_list_tour", {
    steps: () => [
        {
            content: "The files list shows the files of the contact Ana may open",
            trigger: ".o_list_view .o_data_row td[name='name']:contains(contrato.pdf)",
        },
        {
            content: "and none of the contact of the other company",
            trigger: ".o_list_view .o_data_row td[name='name']:contains(anexo.txt)",
            run() {
                const shown = [
                    ...document.querySelectorAll(
                        ".o_list_view .o_data_row td[name='name']"
                    ),
                ].map((cell) => cell.textContent.trim());
                if (shown.some((name) => name.includes("-b."))) {
                    throw new Error(`Rows shown: ${shown.join(", ")}`);
                }
            },
        },
    ],
});

// Issue #328: a contact renamed on screen gives its folder the new name.
registry.category("web_tour.tours").add("dms_field_rename_tour", {
    steps: () => [
        {
            content: "The contact form is open",
            trigger: ".o_form_view .o_notebook",
        },
        {
            content: "Type the contact's new name",
            trigger: ".o_form_view .o_field_widget[name='name'] :is(textarea, input)",
            run: "edit Cliente Renombrado SRL",
        },
        {
            content: "Save the contact",
            trigger: ".o_form_view .o_form_button_save",
            run: "click",
        },
        {
            content: "The contact is saved",
            trigger: ".o_form_saved",
        },
        ...openDocumentsTab,
        {
            content: "The contact's folder still holds its file",
            trigger: ".dms_tree .jstree-anchor:contains(contrato.pdf)",
        },
    ],
});

// Issue #328: the renamed contact's folder, in the folders list, carries the new name.
registry.category("web_tour.tours").add("dms_field_renamed_folder_list_tour", {
    steps: () => [
        {
            content: "The folders list is shown",
            trigger: ".o_list_view .o_data_row td[name='name']",
        },
        {
            content: "The contact's folder is listed under the contact's new name",
            trigger: ".o_list_view .o_data_row td[name='name']",
            run() {
                const names = [
                    ...document.querySelectorAll(".o_data_row td[name='name']"),
                ].map((cell) => cell.textContent.trim());
                if (!names.some((name) => name === "Cliente Renombrado SRL")) {
                    throw new Error(`Folders listed: ${names.join(", ")}`);
                }
                if (names.includes("Cliente Ficticio SRL")) {
                    throw new Error(`Old name listed: ${names.join(", ")}`);
                }
            },
        },
    ],
});
