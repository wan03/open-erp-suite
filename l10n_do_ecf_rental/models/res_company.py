# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models


class ResCompany(models.Model):
    _inherit = "res.company"

    def _l10n_do_ecf_rental_is_dominican(self):
        return len(self) == 1 and self.country_id.code == "DO"

    @api.model
    def _l10n_do_ecf_rental_legal_sources(self):
        """R125: what each option of the legal settings means for the e-CF
        and the DGII formats, with the Dominican sources of R31. Facts only;
        no option is recommended (R30, R31)."""
        to_check = self.env._("to be checked")
        return {
            "deposit": self.env._(
                "Dominican Republic: as a refundable guarantee, receiving, "
                "applying and returning the deposit make no invoice, so no "
                "e-CF and no 607 row; the deposit receipt is not a fiscal "
                "document. As a collection backed by a fiscal document, the "
                "deposit invoice is an e-CF (type 31 or 32) and its settlement "
                "a credit note (e-CF 34); a credit note dated more than 30 days "
                "after the deposit invoice does not return the ITBIS, and the "
                "company bears the difference. Sources: Reglamento 293-11, "
                "arts. 7, 8 and 28, as cited by DGII."
            ),
            "late": self.env._(
                "Dominican Republic: as additional rent, the e-CF line carries "
                "the ITBIS of the rental service (Ley 11-92, title III; "
                "Reglamento 293-11, art. 7). As compensation, the line carries "
                "the tax for compensation, and a line without ITBIS is written "
                "as exempt in the e-CF (Código Civil, arts. 1226 and 1229, "
                "%(check)s).",
                check=to_check,
            ),
            "damage": self.env._(
                "Dominican Republic: as a service, the e-CF line carries the "
                "taxes of the damage charge product (Ley 11-92, title III). As "
                "compensation, the line carries the tax for compensation, and a "
                "line without ITBIS is written as exempt in the e-CF (Código "
                "Civil, %(check)s).",
                check=to_check,
            ),
            "loss": self.env._(
                "Dominican Republic: as a sale of the item, the e-CF line is a "
                "good with the item's own ITBIS (Ley 11-92, title III). As "
                "compensation, the e-CF line is a service on the loss charge "
                "product with the tax for compensation, and a line without "
                "ITBIS is written as exempt (Código Civil, %(check)s).",
                check=to_check,
            ),
            "compensation_tax": self.env._(
                "Dominican Republic: with no tax, a compensation line is "
                "written as exempt in the e-CF; with an ITBIS tax, it is "
                "written as taxed at that rate."
            ),
        }

    @api.model
    def _rental_legal_sources(self):
        # EXTENDS rental_return (R125): for a Dominican company, the Dominican
        # sources of each option follow the general text.
        sources = super()._rental_legal_sources()
        if not self._l10n_do_ecf_rental_is_dominican():
            return sources
        local = self._l10n_do_ecf_rental_legal_sources()
        return {
            key: f"{text}\n{local[key]}" if key in local else text
            for key, text in sources.items()
        }
