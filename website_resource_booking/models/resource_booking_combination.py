# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class ResourceBookingCombination(models.Model):
    _inherit = "resource.booking.combination"

    def _website_person_users(self):
        """R26, R42: active internal users of the person resources, in the
        order of the resources' ids."""
        self.ensure_one()
        resources = self.sudo().resource_ids.filtered(
            lambda res: res.resource_type == "user"
        )
        return (
            resources.sorted("id")
            .user_id.filtered(lambda user: user.active and not user.share)
            .with_env(self.env)
        )
