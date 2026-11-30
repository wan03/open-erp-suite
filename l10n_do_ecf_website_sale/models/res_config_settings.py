from odoo import api, fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    l10n_do_ecf_price_currency_warning = fields.Char(
        string="Currency warning",
        compute="_compute_l10n_do_ecf_price_currency_warning",
    )

    @api.depends("website_id")
    def _compute_l10n_do_ecf_price_currency_warning(self):
        """R14: DO websites should price in pesos (Ley 358-05 Art. 87). Warn only."""
        for settings in self:
            website = settings.website_id
            warning = False
            if website and website._l10n_do_ecf_ws_is_do():
                currency = website._l10n_do_ecf_ws_price_currency()
                if currency and currency.name != "DOP":
                    warning = self.env._(
                        "Dominican law requires prices in pesos (RD$). This website's "
                        "prices are in %(currency)s.",
                        currency=currency.name,
                    )
            settings.l10n_do_ecf_price_currency_warning = warning
