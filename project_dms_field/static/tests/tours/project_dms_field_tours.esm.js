/*
    Copyright 2027 open-erp-suite contributors
    License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

    Issue #323: the documents tab of a project, seen on screen, in Spanish.
    Each tour is started by project_dms_field/tests/test_tour.py, which
    describes the made-up data.
*/
import {registry} from "@web/core/registry";

const openDocumentsTab = [
    {
        content: "The project form is open",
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

const rowTexts = (selector) =>
    [...document.querySelectorAll(selector)].map((cell) => cell.textContent.trim());

const reserved = ["Obra Reservada", "secreto.pdf", "plano-reservado.txt"];

const showsNothingReserved = (selector) => ({
    content: "Nothing of the reserved project is shown",
    trigger: selector,
    run() {
        const shown = rowTexts(selector);
        if (shown.some((text) => reserved.some((name) => text.includes(name)))) {
            throw new Error(`Shown: ${shown.join(" | ")}`);
        }
    },
});

registry.category("web_tour.tours").add("project_dms_field_project_tour", {
    steps: () => [
        ...openDocumentsTab,
        {
            content: "The project's file is listed",
            trigger: ".dms_tree .jstree-anchor:contains(contrato.pdf)",
        },
        {
            content: "So is the file of its subfolder",
            trigger: ".dms_tree .jstree-anchor:contains(anexo.txt)",
        },
        showsNothingReserved(".dms_tree .jstree-anchor"),
        {
            content: "Select the project's folder (shown with the storage's name)",
            trigger: ".dms_tree > ul > li:first-child > .jstree-anchor",
            run: "click",
        },
        {
            content: "Its preview says how many files it holds",
            trigger: ".o_preview_directory p:contains(Archivos) span:contains(2)",
        },
        {
            content: "Drop a new file on the project's folder",
            trigger: ".dms_document_col_preview .o_preview_directory",
            run() {
                const data = new DataTransfer();
                data.items.add(
                    new File(["Acta ficticia"], "acta.txt", {type: "text/plain"})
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
            content: "The new file is in the project's folder",
            trigger: ".dms_tree .jstree-anchor:contains(acta.txt)",
        },
    ],
});

registry.category("web_tour.tours").add("project_dms_field_no_group_tour", {
    steps: () => [
        ...openDocumentsTab,
        {
            content: "The tab shows the tree, without the project's files",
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

registry.category("web_tour.tours").add("project_dms_field_files_tour", {
    steps: () => [
        {
            content: "The files list shows the files of the open project",
            trigger: ".o_list_view .o_data_row td[name='name']:contains(contrato.pdf)",
        },
        showsNothingReserved(".o_list_view .o_data_row"),
    ],
});

registry.category("web_tour.tours").add("project_dms_field_folders_tour", {
    steps: () => [
        {
            content: "The folders list shows the open project's folder",
            trigger: ".o_list_view .o_data_row td[name='name']:contains(Obra Ficticia)",
        },
        showsNothingReserved(".o_list_view .o_data_row"),
    ],
});

registry.category("web_tour.tours").add("project_dms_field_groups_tour", {
    steps: () => [
        {
            content: "The access groups list shows the group of the template",
            trigger: ".o_list_view .o_data_row td[name='name']:contains(Obras)",
        },
        showsNothingReserved(".o_list_view .o_data_row"),
        {
            content: "and counts only the folders Ana may open",
            trigger: ".o_list_view .o_data_row td[name='name']:contains(Obras)",
            run() {
                const row = [...document.querySelectorAll(".o_data_row")].find(
                    (tr) =>
                        tr.querySelector("td[name='name']").textContent.trim() ===
                        "Obras"
                );
                const count = row.querySelector("td[name='count_directories']");
                if (count.textContent.trim() !== "2") {
                    throw new Error(`The group counts ${count.textContent} folders`);
                }
            },
        },
    ],
});

// Issue #328: a project renamed on screen gives its folder the new name.
registry.category("web_tour.tours").add("project_dms_field_rename_tour", {
    steps: () => [
        {
            content: "The project form is open",
            trigger: ".o_form_view .o_notebook",
        },
        {
            content: "Type the project's new name",
            trigger: ".o_form_view .o_field_widget[name='name'] :is(textarea, input)",
            run: "edit Obra Ficticia Norte",
        },
        {
            content: "Save the project",
            trigger: ".o_form_view .o_form_button_save",
            run: "click",
        },
        {
            content: "The project is saved",
            trigger: ".o_form_saved",
        },
        ...openDocumentsTab,
        {
            content: "The project's folder still holds its file",
            trigger: ".dms_tree .jstree-anchor:contains(contrato.pdf)",
        },
    ],
});

// Issue #328: the renamed project's folder, in the folders list, carries the new name.
registry.category("web_tour.tours").add("project_dms_field_renamed_folder_list_tour", {
    steps: () => [
        {
            content: "The folders list is shown",
            trigger: ".o_list_view .o_data_row td[name='name']",
        },
        {
            content: "The project's folder is listed under the project's new name",
            trigger: ".o_list_view .o_data_row td[name='name']",
            run() {
                const names = [
                    ...document.querySelectorAll(".o_data_row td[name='name']"),
                ].map((cell) => cell.textContent.trim());
                if (!names.some((name) => name === "Obra Ficticia Norte")) {
                    throw new Error(`Folders listed: ${names.join(", ")}`);
                }
                if (names.includes("Obra Ficticia")) {
                    throw new Error(`Old name listed: ${names.join(", ")}`);
                }
            },
        },
    ],
});
