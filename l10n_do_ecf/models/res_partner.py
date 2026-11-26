from odoo import api, fields, models

from ..const import PARTNER_FISCAL_CATEGORIES
from ..tools import xmltools


class ResPartner(models.Model):
    _inherit = "res.partner"

    l10n_do_ecf_fiscal_category = fields.Selection(
        selection=PARTNER_FISCAL_CATEGORIES,
        string="Fiscal category (e-CF)",
        compute="_compute_l10n_do_ecf_fiscal_category",
        store=True,
        readonly=False,
        help="Used to propose the e-CF type of a new invoice.",
    )
    # R70a: certificates trusted to sign this buyer's ACECF and ARECF.
    l10n_do_ecf_trusted_certificate_ids = fields.One2many(
        "l10n_do_ecf.trusted.certificate",
        "partner_id",
        string="Trusted e-CF certificates",
    )

    @api.depends("vat", "country_id")
    def _compute_l10n_do_ecf_fiscal_category(self):
        """R78: foreign country -> foreign; 9 or 11 digits -> taxpayer; empty ->
        final consumer (our design)."""
        for partner in self:
            if partner.country_id and partner.country_id.code != "DO":
                partner.l10n_do_ecf_fiscal_category = "foreign"
            elif len(xmltools.only_digits(partner.vat)) in (9, 11):
                if partner.l10n_do_ecf_fiscal_category not in (
                    "government",
                    "special_regime",
                ):
                    partner.l10n_do_ecf_fiscal_category = "taxpayer"
            elif not partner.vat:
                partner.l10n_do_ecf_fiscal_category = "final_consumer"
            elif not partner.l10n_do_ecf_fiscal_category:
                partner.l10n_do_ecf_fiscal_category = "final_consumer"

    def _l10n_do_ecf_is_foreign(self):
        self.ensure_one()
        return bool(self.country_id and self.country_id.code != "DO")
