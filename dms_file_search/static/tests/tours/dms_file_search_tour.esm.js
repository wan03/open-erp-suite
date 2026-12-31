/*
    Copyright 2026 open-erp-suite contributors
    License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

    Issue #300 and survey T6: Ana searches the files by their text from the
    search view, in Spanish. She sees her matching file with a piece of its
    text, and the files that could not be read marked as such, never the
    management files.
*/
import {registry} from "@web/core/registry";

const rowsAre = (names) => ({
    content: `The list shows exactly: ${names.join(", ")}`,
    trigger: ".o_list_view .o_data_row",
    run() {
        const shown = [...document.querySelectorAll(".o_list_view .o_data_row")]
            .map((row) => row.querySelector("td[name='name']").textContent.trim())
            .sort();
        if (JSON.stringify(shown) !== JSON.stringify([...names].sort())) {
            throw new Error(`Rows shown: ${shown.join(", ")}`);
        }
    },
});

// `:contains` ignores case: "Indexados" would also match "Incluir los no
// indexados". These pick an exact label.
const clickFilter = (label) => ({
    content: `Click the filter "${label}"`,
    trigger: ".o_filter_menu .o-dropdown-item",
    run() {
        const item = [
            ...document.querySelectorAll(".o_filter_menu .o-dropdown-item"),
        ].find((el) => el.textContent.trim() === label);
        if (!item) {
            throw new Error(`No filter "${label}"`);
        }
        item.click();
    },
});

const removeFacet = (label) => ({
    content: `Remove the facet "${label}"`,
    trigger: ".o_searchview_facet",
    run() {
        const facet = [...document.querySelectorAll(".o_searchview_facet")].find(
            (el) => el.querySelector(".o_facet_values").textContent.trim() === label
        );
        if (!facet) {
            throw new Error(`No facet "${label}"`);
        }
        facet.querySelector(".o_facet_remove").click();
    },
});

registry.category("web_tour.tours").add("dms_file_search_tour", {
    steps: () => [
        {
            content: "The files list is open",
            trigger: ".o_list_view .o_data_row td[name='name']:contains(contrato.pdf)",
        },
        {
            content: "Type the words to look for",
            trigger: "input.o_searchview_input",
            run: "edit mantenimiento 2027",
        },
        {
            content: "Search them in the text of the files",
            trigger:
                ".o_searchview_autocomplete .o-dropdown-item:contains(Texto del archivo)",
            run: "click",
        },
        {
            content: "The search is applied",
            trigger: ".o_searchview_facet:contains(Texto del archivo)",
        },
        {
            content: "Files that do not mention the words are gone",
            trigger:
                ".o_list_view:not(:has(.o_data_row td[name='name']:contains(acta.pdf)))",
        },
        rowsAre(["contrato.pdf"]),
        {
            content: "The match shows a piece of its text",
            trigger:
                ".o_data_row:has(td[name='name']:contains(contrato.pdf)) td[name='content_excerpt']:contains(servicio de mantenimiento 2027)",
        },
        {
            content: "The screen says how many of her files could not be read",
            trigger:
                ".o_dms_file_search_unread:contains(2 archivos que puede abrir no se pudieron leer)",
        },
        {
            content: "Open the search options",
            trigger: ".o_control_panel .o_searchview_dropdown_toggler",
            run: "click",
        },
        clickFilter("Incluir los no indexados"),
        {
            content: "The unread files are listed",
            trigger: ".o_list_view .o_data_row td[name='name']:contains(roto.pdf)",
        },
        rowsAre(["contrato.pdf", "foto.png", "roto.pdf"]),
        {
            content: "A file that could not be read is listed as not indexed",
            trigger:
                ".o_data_row:has(td[name='name']:contains(roto.pdf)) td[name='index_state']:contains(Sin indexar)",
        },
        clickFilter("Indexados"),
        {
            content: "The unread files are hidden by the filter",
            trigger:
                ".o_list_view:not(:has(.o_data_row td[name='name']:contains(roto.pdf)))",
        },
        rowsAre(["contrato.pdf"]),
        {
            content: "Switch to the kanban view",
            trigger: ".o_switch_view.o_kanban",
            run: "click",
        },
        {
            content: "The kanban view is shown",
            trigger: ".o_kanban_view .o_kanban_record:contains(contrato.pdf)",
        },
        removeFacet("Indexados"),
        {
            content: "The kanban view also says how many files could not be read",
            trigger:
                ".o_kanban_view .o_dms_file_search_unread:contains(2 archivos que puede abrir no se pudieron leer)",
        },
        {
            content: "and never shows the management files",
            trigger: ".o_kanban_view .o_kanban_record:contains(roto.pdf)",
            run() {
                const text = document.querySelector(".o_kanban_view").textContent;
                if (text.includes("secreto") || text.includes("gerencia")) {
                    throw new Error("A management file is shown");
                }
            },
        },
    ],
});
