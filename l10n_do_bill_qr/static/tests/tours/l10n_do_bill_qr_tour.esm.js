/* Spec specs/l10n_do_bill_pdf_text.md, browser tour (b): test 19's journey. The bill
 * read from E31-QR is open: the QR values in the tab, the xml_missing banner line; the
 * DGII dialog shows the link rebuilt from the values. */
import {registry} from "@web/core/registry";

const VALUES = '.o_field_widget[name="l10n_do_bill_value_ids"]';
const E31_URL =
    "https://ecf.dgii.gov.do/ecf/ConsultaTimbre?RncEmisor=199009029&RncComprador=199009012&ENCF=E310000000101&FechaEmision=10-11-2026&MontoTotal=3950.00&FechaFirma=10-11-2026%2009:15:00&CodigoSeguridad=Xy7%2BpQ";

function valueRow(label) {
    return `${VALUES} .o_data_row:has(td[name="label"]:contains("${label}"))`;
}

registry.category("web_tour.tours").add("l10n_do_bill_qr_read_bill_tour", {
    steps: () => [
        {
            content: "The banner says the e-CF's XML has not arrived",
            trigger:
                '.alert[name="l10n_do_bill_banner"]:contains("No se ha recibido el XML de este e-CF.")',
        },
        {
            content: "Open the document reading tab",
            trigger: 'a.nav-link:contains("Lectura del documento")',
            run: "click",
        },
        {
            content: "The security code comes from the QR code on page 1",
            trigger: `${valueRow("Código de seguridad")}:contains("Xy7+pQ"):contains("Código QR en la página 1")`,
        },
        {
            content: "The e-NCF comes from the QR code too",
            trigger: `${valueRow("NCF o e-NCF")}:contains("E310000000101"):contains("Código QR")`,
        },
        {
            content: "Open the DGII check",
            trigger: 'button[name="action_l10n_do_bill_dgii_check"]',
            run: "click",
        },
        {
            content: "The dialog links to DGII's page, rebuilt from the values",
            trigger: `.modal a[href="${E31_URL}"]:contains("Verificar en la página de la DGII")`,
        },
        {
            content: "The link opens in a new tab of the user's browser (R37)",
            trigger: `.modal a[href="${E31_URL}"][target="_blank"][rel~="noopener"][rel~="noreferrer"]`,
        },
    ],
});
