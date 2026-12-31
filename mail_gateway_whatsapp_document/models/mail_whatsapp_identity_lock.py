# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import fields, models


class MailWhatsappIdentityLock(models.Model):
    """One row per WhatsApp identity and gateway, written by every webhook
    delivery that carries a message of that identity, before the message is
    handled.

    Two deliveries for the same identity (the same webhook sent twice, or two
    messages of a new number at the same time) then cannot both create a
    conversation, or the lead or ticket of a route (helpdesk spec S1-R1): the
    second one waits on the row, and Postgres refuses its write once the first
    one has committed, because Odoo's transactions are REPEATABLE READ. Odoo
    answers that refusal by running the request again, and the second run
    sees the conversation, the document and the message of the first one."""

    _name = "mail.whatsapp.identity.lock"
    _description = "Order of WhatsApp messages of one identity"
    _log_access = False

    gateway_id = fields.Integer(required=True, index=True)
    identity = fields.Char(required=True)
    date = fields.Datetime(required=True)

    _identity_unique = models.Constraint(
        "UNIQUE(gateway_id, identity)",
        "One lock row per gateway and identity.",
    )

    def _whatsapp_lock(self, gateway_id, identities):
        """Write the rows of ``identities``, in a fixed order to avoid
        deadlocks. Raises Postgres' serialization failure, which Odoo retries,
        when another transaction wrote one of them after this one started."""
        for identity in sorted(set(identities)):
            self.env.cr.execute(
                """
                INSERT INTO mail_whatsapp_identity_lock (gateway_id, identity, date)
                VALUES (%s, %s, (now() AT TIME ZONE 'UTC'))
                ON CONFLICT (gateway_id, identity)
                DO UPDATE SET date = EXCLUDED.date
                """,
                (gateway_id, identity),
            )
