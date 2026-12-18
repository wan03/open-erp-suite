# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, models
from odoo.exceptions import ValidationError


class ResUsers(models.Model):
    _inherit = "res.users"

    @api.constrains("voip_pbx_id", "company_ids")
    def _check_voip_pbx_company(self):
        """R31: a user's PBX has no company or one of the user's companies."""
        for user in self.sudo():
            company = user.voip_pbx_id.company_id
            if company and company not in user.company_ids:
                raise ValidationError(
                    self.env._(
                        "The PBX %(pbx)s belongs to %(company)s, which is not one "
                        "of the companies of %(user)s.",
                        pbx=user.voip_pbx_id.name,
                        company=company.name,
                        user=user.name,
                    )
                )
