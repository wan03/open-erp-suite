"""R37, R49: the DGII dialog: the check link, and the record of the check."""

from markupsafe import Markup

from odoo import api, fields, models

from ..const import DGII_RESULTS


class L10nDoBillDgiiCheckWizard(models.TransientModel):
    _name = "l10n_do_bill.dgii_check.wizard"
    _description = "Check a vendor bill on DGII's page"

    move_id = fields.Many2one("account.move", string="Bill", required=True)
    url = fields.Char(string="Link", compute="_compute_link")
    link_html = fields.Html(string="DGII page", compute="_compute_link", sanitize=False)
    result = fields.Selection(DGII_RESULTS)
    note = fields.Text()

    def _l10n_do_bill_url(self):
        """R37: the URL rebuilt from the bill's current values with issuer R84's
        rules, environment ecf; never the decoded QR text."""
        self.ensure_one()
        reading = self.move_id.sudo().l10n_do_bill_reading_id
        get = reading._l10n_do_bill_get
        encf = reading._l10n_do_bill_fiscal()
        code = get("security_code")
        if not encf.startswith("E") or not code:
            return None
        total = get("total")
        total_text = f"{total:.2f}" if total is not None else ""
        rnc = get("supplier_rnc") or ""
        issued = get("invoice_date")
        signed = get("signature_time")
        Move = self.env["account.move"]
        if issued and signed and total_text:
            return Move._l10n_do_ecf_qr_url_from_values(
                "ecf",
                rnc,
                get("buyer_rnc"),
                encf,
                issued,
                total_text,
                signed,
                code,
                False,
            )
        if encf[1:3] == "32" and total_text:
            return Move._l10n_do_ecf_qr_url_from_values(
                "ecf", rnc, None, encf, issued, total_text, signed, code, True
            )
        return None

    @api.depends("move_id")
    @api.depends_context("lang")
    def _compute_link(self):
        param = self.env["ir.config_parameter"].sudo().get_param
        for wizard in self:
            reading = wizard.move_id.sudo().l10n_do_bill_reading_id
            url = wizard._l10n_do_bill_url() if reading else None
            wizard.url = url or False
            if url:
                wizard.link_html = Markup(
                    '<a href="%s" target="_blank" rel="noopener noreferrer">%s</a>'
                ) % (url, self.env._("Check on DGII's page"))
                continue
            if reading._l10n_do_bill_is_encf():
                if reading._l10n_do_bill_get("security_code"):
                    text = self.env._(
                        "The link needs the issue date and the digital signature time."
                    )
                else:
                    text = self.env._(
                        "The link cannot be built without the security code."
                    )
                wizard.link_html = Markup("<p>%s</p>") % text
                continue
            html = Markup("<p>%s</p>") % self.env._(
                "Look up this NCF on DGII's website, then record what you saw."
            )
            check_url = param("l10n_do_bill.ncf_check_url")
            if check_url and check_url.startswith("https://"):
                html += Markup(
                    '<p><a href="%s" target="_blank" rel="noopener noreferrer">'
                    "%s</a></p>"
                ) % (check_url, check_url)
            wizard.link_html = html

    def action_record(self):
        """R49: the record; user and time come from the server."""
        self.ensure_one()
        self.move_id._l10n_do_bill_reading()
        if not self.result:
            return {"type": "ir.actions.act_window_close"}
        self.env["l10n_do_bill.dgii_check"].sudo().create(
            {
                "move_id": self.move_id.id,
                "result": self.result,
                "note": self.note or False,
                "url": self.url or False,
            }
        )
        return {"type": "ir.actions.act_window_close"}
