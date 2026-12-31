# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import api, models

from odoo.addons.rental_return.wizards.rental_legal_settings_wizard import SETTINGS


class RentalLegalSettingsWizard(models.TransientModel):
    _inherit = "rental.legal.settings.wizard"

    @api.depends("company_id")
    def _compute_help(self):
        # EXTENDS rental_return (R125): the sources of the wizard's company,
        # with the Dominican ones for a Dominican company.
        res = super()._compute_help()
        for wizard in self:
            company = wizard.company_id.sudo()
            if not company._l10n_do_ecf_rental_is_dominican():
                continue
            sources = company._rental_legal_sources()
            for key in SETTINGS:
                wizard[f"{key}_help"] = sources[key]
        return res
