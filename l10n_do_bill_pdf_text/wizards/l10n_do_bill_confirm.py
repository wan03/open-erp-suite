"""R46.2: the dialog of "Confirm values" with the open warnings."""

from markupsafe import Markup

from odoo import api, fields, models


class L10nDoBillConfirm(models.TransientModel):
    _name = "l10n_do_bill.confirm"
    _description = "Confirm the values read from a document"

    reading_id = fields.Many2one("l10n_do_bill.reading", required=True)
    warnings_html = fields.Html(
        string="Warnings", compute="_compute_warnings_html", sanitize=False
    )

    def _l10n_do_bill_warnings(self):
        self.ensure_one()
        return self.reading_id._l10n_do_bill_open_checks("warning").with_env(self.env)

    @api.depends("reading_id")
    @api.depends_context("lang")
    def _compute_warnings_html(self):
        for wizard in self:
            items = Markup("").join(
                Markup("<li>%s</li>") % message
                for message in wizard._l10n_do_bill_warnings().mapped("message")
            )
            wizard.warnings_html = Markup("<p>%s</p><ul>%s</ul>") % (
                self.env._("Before confirming, review these warnings:"),
                items,
            )

    def action_confirm(self):
        self.ensure_one()
        codes = sorted(set(self._l10n_do_bill_warnings().mapped("code")))
        self.reading_id._l10n_do_bill_confirm_all(codes)
        return {"type": "ir.actions.act_window_close"}
