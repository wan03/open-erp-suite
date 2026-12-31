# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Issue #274: two deliveries for the same identity at the same time never make
two tickets. The lock is checked with real database transactions, each opened
with the registry's cursor, which commits when its block ends."""

from psycopg2 import errors

from odoo import api
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger


@tagged("post_install", "-at_install")
class TestConcurrency(TransactionCase):
    GATEWAY_ID = -274  # no real gateway: the rows are removed at the end

    def tearDown(self):
        with self.registry.cursor() as cr:
            cr.execute(
                "DELETE FROM mail_whatsapp_identity_lock WHERE gateway_id = %s",
                (self.GATEWAY_ID,),
            )
        super().tearDown()

    def lock(self, cr, *identities):
        env = api.Environment(cr, api.SUPERUSER_ID, {})
        env["mail.whatsapp.identity.lock"]._whatsapp_lock(self.GATEWAY_ID, identities)

    def test_second_delivery_runs_again(self):
        """A transaction that started before another one wrote the same
        identity and committed is refused with a serialization failure, which
        Odoo answers by running the request again; a later one goes through."""
        with self.registry.cursor() as second:
            # the second delivery has started: its snapshot is taken
            second.execute("SELECT 1")
            with self.registry.cursor() as first:
                self.lock(first, "18095550199")
            with (
                mute_logger("odoo.sql_db"),
                self.assertRaises(errors.SerializationFailure),
            ):
                self.lock(second, "18095550199")
            second.rollback()
            # run again, it sees the first delivery's work and goes on
            self.lock(second, "18095550199")
        # another identity is never held up
        with self.registry.cursor() as third:
            third.execute("SELECT 1")
            with self.registry.cursor() as first:
                self.lock(first, "18095550198")
            self.lock(third, "18095550197")
