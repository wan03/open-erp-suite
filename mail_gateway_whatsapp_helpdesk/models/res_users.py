# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models

from odoo.addons.mail.tools.discuss import Store


class ResUsers(models.Model):
    _inherit = "res.users"

    def _init_store_data(self, store: Store):
        """R26: the web client offers /soporte only to WhatsApp agents who
        work on tickets."""
        result = super()._init_store_data(store)
        user = self.env.user
        store.add_global_values(
            whatsapp_support_command=bool(
                not user._is_public()
                and user.has_group("mail_gateway.gateway_user")
                and user.has_group("helpdesk_mgmt.group_helpdesk_user_own")
            )
        )
        return result
