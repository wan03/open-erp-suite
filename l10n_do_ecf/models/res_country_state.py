from odoo import fields, models


class ResCountryState(models.Model):
    _inherit = "res.country.state"

    l10n_do_ecf_dgii_code = fields.Char(
        string="DGII province code",
        size=6,
        help="Code of DGII's territorial table, e.g. 010000 for Distrito Nacional.",
    )
