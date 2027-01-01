# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).


def migrate(cr, version):
    """S1-R3: WhatsApp gateways that create leads keep doing so with the route
    ``sales``; the others keep ``none``."""
    if not version:
        return
    cr.execute(
        """
        UPDATE mail_gateway
           SET whatsapp_route = 'sales'
         WHERE gateway_type = 'whatsapp'
           AND whatsapp_lead_team_id IS NOT NULL
        """
    )
