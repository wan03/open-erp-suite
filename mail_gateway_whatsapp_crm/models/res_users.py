# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models

from odoo.addons.mail.tools.discuss import Store


class ResUsers(models.Model):
    _inherit = "res.users"

    def _init_store_data(self, store: Store):
        """S1-R4: the web client offers /ventas only to WhatsApp agents who
        sell."""
        result = super()._init_store_data(store)
        user = self.env.user
        store.add_global_values(
            whatsapp_sales_command=bool(
                not user._is_public()
                and user.has_group("mail_gateway.gateway_user")
                and user.has_group("sales_team.group_sale_salesman")
            )
        )
        return result
