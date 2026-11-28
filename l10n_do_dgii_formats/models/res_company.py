from odoo import fields, models

from ..const import DEFAULT_CONSUMER_THRESHOLD


class ResCompany(models.Model):
    _inherit = "res.company"

    # R89
    l10n_do_dgii_consumer_threshold = fields.Monetary(
        string="Consumer invoice threshold (607)",
        currency_field="currency_id",
        default=DEFAULT_CONSUMER_THRESHOLD,
        help="Consumer invoices (type 02) with an invoiced amount at least this "
        "high are written in 607; smaller ones go to the consumer summary.",
    )

    def _l10n_do_dgii_vat(self):
        """R2: the company's RNC or cédula, digits only."""
        self.ensure_one()
        return "".join(ch for ch in (self.vat or "") if ch.isdigit())

    def _l10n_do_dgii_missing_conditions(self):
        """R1, R2: the conditions this company does not meet, as messages."""
        self.ensure_one()
        missing = []
        if self.country_id.code != "DO":
            missing.append(
                self.env._("the company's country is not Dominican Republic")
            )
        if self.currency_id.name != "DOP":
            missing.append(self.env._("the company's currency is not DOP"))
        if len(self._l10n_do_dgii_vat()) not in (9, 11):
            missing.append(
                self.env._(
                    "the company's tax ID is not a 9-digit RNC or 11-digit cédula"
                )
            )
        return missing
