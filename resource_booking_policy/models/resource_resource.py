# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models
from odoo.tools import SQL


class ResourceResource(models.Model):
    _inherit = "resource.resource"

    # R14: bumped by every transaction that books the resource.
    booking_lock_seq = fields.Integer(default=0, copy=False, readonly=True)

    def _booking_lock(self):
        """R14: claim these resources for the current transaction.

        One UPDATE bumps the counter of every resource, taking the row locks in
        ascending id order so that two bookings never wait on each other in a
        cycle. Under PostgreSQL's repeatable-read isolation (Odoo's default),
        a concurrent transaction that books any of these resources then waits
        for this one and fails with a serialisation error once it commits.
        """
        if not self:
            return
        self.env.cr.execute(
            SQL(
                """
                WITH claimed AS (
                    SELECT id FROM resource_resource
                    WHERE id = ANY(%s)
                    ORDER BY id
                    FOR UPDATE
                )
                UPDATE resource_resource AS resource
                SET booking_lock_seq = resource.booking_lock_seq + 1
                FROM claimed
                WHERE resource.id = claimed.id
                """,
                sorted(self.ids),
            )
        )
        self.invalidate_recordset(["booking_lock_seq"])
