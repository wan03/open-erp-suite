/* Spec specs/l10n_do_ecf_receiver_import.md, the browser journey of acceptance tests
 * 2 and 10: on the vendor bills, upload F31, its PDF and a refused file; the import
 * opens with one imported and one refused line, the refusal in Spanish; open the bill
 * from the import and see the PDF preview and the banner. The test stores the three
 * files as attachments of the user (signing happens in Python). */
import {inputFiles} from "@web/../tests/utils";
import {registry} from "@web/core/registry";
import {rpc} from "@web/core/network/rpc";

const FILES = [
    "199009029E310000000101.xml",
    "199009029E310000000101.pdf",
    "otro-comprador.xml",
];

async function tourFiles() {
    const records = await rpc("/web/dataset/call_kw/ir.attachment/search_read", {
        model: "ir.attachment",
        method: "search_read",
        args: [
            [
                ["name", "in", FILES],
                ["description", "=", "tour"],
            ],
        ],
        kwargs: {fields: ["name", "datas", "mimetype"]},
    });
    return FILES.map((name) => {
        const record = records.find((r) => r.name === name);
        const bytes = Uint8Array.from(atob(record.datas), (c) => c.charCodeAt(0));
        const type = name.endsWith(".pdf") ? "application/pdf" : "application/xml";
        return new File([bytes], name, {type});
    });
}

registry.category("web_tour.tours").add("l10n_do_ecf_receiver_import_tour", {
    url: "/odoo/action-account.action_move_in_invoice_type",
    steps: () => [
        {
            content: "Upload F31, its PDF and a file for another buyer",
            // The visible Upload button; its file input is hidden, so the files
            // are given to the input directly, as a file picker would.
            trigger: '.o_control_panel button[data-hotkey="shift+i"]',
            async run() {
                await inputFiles(
                    ".o_control_panel input.o_input_file",
                    await tourFiles()
                );
            },
        },
        {
            content: "The import opens: F31 imported",
            // Checks, signature and the DGII query run while the user waits.
            timeout: 30000,
            trigger:
                '.o_form_view .o_field_widget[name="line_ids"] .o_data_row:contains("199009029E310000000101.xml"):contains("Importado")',
        },
        {
            content: "The other file is refused, with its reason in Spanish",
            trigger:
                '.o_form_view .o_field_widget[name="line_ids"] .o_data_row:contains("otro-comprador.xml"):contains("Rechazado"):contains("El comprador (RNC 199009045) no es esta empresa.")',
        },
        {
            content: "Open the bill from the import",
            trigger:
                '.o_data_row:contains("199009029E310000000101.xml") button[name="action_open_bill"]',
            run: "click",
        },
        {
            content: "The bill shows that no receipt was sent",
            trigger:
                '.o_form_view:contains("Importado desde un archivo: no se envió acuse de recibo (ARECF) al proveedor.")',
        },
        {
            content: "The supplier's PDF is previewed beside the bill",
            trigger: ".o_attachment_preview iframe",
        },
    ],
});
