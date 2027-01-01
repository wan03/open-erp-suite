# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Two deliveries for the same identity at the same time never make two
conversations (issue #286, question 2 of #274). The deliveries run in real
database transactions, each opened with the registry's cursor, which commits
when its block ends; what they create is removed at the end."""

from psycopg2 import errors

from odoo import api
from odoo.tests import TransactionCase, tagged
from odoo.tools import mute_logger

PHONE = "18095550177"


class RaceMixin:
    """Two webhook deliveries that meet: the second one started (its snapshot
    of the database is taken) before the first one committed."""

    PHONE_NUMBER_ID = None  # set by each test class, unique to it

    def _race_gateway_values(self, env):
        """Route settings of a subclass."""
        return {}

    def setUp(self):
        super().setUp()
        with self.registry.cursor() as cr:
            env = api.Environment(cr, api.SUPERUSER_ID, {})
            values = {
                "name": f"Race {self.PHONE_NUMBER_ID}",
                "gateway_type": "whatsapp",
                "token": "RACE-TOKEN",
                "webhook_key": f"race-{self.PHONE_NUMBER_ID}",
                "whatsapp_from_phone": self.PHONE_NUMBER_ID,
                "company_id": env.ref("base.main_company").id,
            }
            values.update(self._race_gateway_values(env))
            self.gateway_id = env["mail.gateway"].create(values).id
        self.addCleanup(self._race_cleanup)

    def _race_cleanup(self):
        with self.registry.cursor() as cr:
            env = api.Environment(cr, api.SUPERUSER_ID, {})
            self._race_cleanup_records(env)
            channels = env["discuss.channel"].search(
                [("gateway_id", "=", self.gateway_id)]
            )
            channels.unlink()
            env["mail.guest"].search([("gateway_id", "=", self.gateway_id)]).unlink()
            env["res.partner.gateway.channel"].search(
                [("gateway_id", "=", self.gateway_id)]
            ).unlink()
            if "mail.whatsapp.identity.lock" in env:
                cr.execute(
                    "DELETE FROM mail_whatsapp_identity_lock WHERE gateway_id = %s",
                    (self.gateway_id,),
                )
            env["mail.gateway"].browse(self.gateway_id).unlink()

    def _race_cleanup_records(self, env):
        """Remove what a subclass's route created."""

    def delivery(self, wamid, text):
        return {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "id": "200000000000177",
                    "changes": [
                        {
                            "field": "messages",
                            "value": {
                                "messaging_product": "whatsapp",
                                "metadata": {
                                    "display_phone_number": "18095550000",
                                    "phone_number_id": self.PHONE_NUMBER_ID,
                                },
                                "contacts": [
                                    {"wa_id": PHONE, "profile": {"name": "Rosa"}}
                                ],
                                "messages": [
                                    {
                                        "id": wamid,
                                        "from": PHONE,
                                        "timestamp": "1799070900",
                                        "type": "text",
                                        "text": {"body": text},
                                    }
                                ],
                            },
                        }
                    ],
                }
            ],
        }

    def receive(self, cr, wamid, text):
        env = api.Environment(cr, api.SUPERUSER_ID, {})
        gateway = env["mail.gateway"].browse(self.gateway_id)
        env["mail.gateway.whatsapp"]._receive_update(
            gateway, self.delivery(wamid, text)
        )

    def race(self):
        """The first delivery commits while the second one is running; the
        second one is refused with a serialization failure, which Odoo's
        request handling answers by running it again."""
        with self.registry.cursor() as second:
            second.execute("SELECT 1")  # the second delivery has started
            with self.registry.cursor() as first:
                self.receive(first, "wamid.RACE1", "Uno")
            with (
                mute_logger("odoo.sql_db"),
                self.assertRaises(errors.SerializationFailure),
            ):
                self.receive(second, "wamid.RACE2", "Dos")
            second.rollback()
            self.receive(second, "wamid.RACE2", "Dos")

    def conversations(self):
        with self.registry.cursor() as cr:
            env = api.Environment(cr, api.SUPERUSER_ID, {})
            channels = env["discuss.channel"].search(
                [("gateway_id", "=", self.gateway_id)]
            )
            return [
                (
                    channel.gateway_channel_token,
                    sorted(
                        channel.message_ids.filtered("whatsapp_wamid").mapped(
                            "whatsapp_wamid"
                        )
                    ),
                )
                for channel in channels
            ]


@tagged("post_install", "-at_install")
class TestConcurrency(RaceMixin, TransactionCase):
    PHONE_NUMBER_ID = "100000000000177"

    def test_one_conversation(self):
        """Two messages of a new number delivered at the same time make one
        conversation holding both."""
        self.race()
        self.assertEqual(
            self.conversations(), [(PHONE, ["wamid.RACE1", "wamid.RACE2"])]
        )

    def test_lock_rows(self):
        """A transaction that started before another one wrote the same
        identity and committed is refused; another identity is never held
        up."""
        lock = "mail.whatsapp.identity.lock"
        with self.registry.cursor() as second:
            second.execute("SELECT 1")
            with self.registry.cursor() as first:
                api.Environment(first, api.SUPERUSER_ID, {})[lock]._whatsapp_lock(
                    self.gateway_id, ["18095550199"]
                )
            with (
                mute_logger("odoo.sql_db"),
                self.assertRaises(errors.SerializationFailure),
            ):
                api.Environment(second, api.SUPERUSER_ID, {})[lock]._whatsapp_lock(
                    self.gateway_id, ["18095550199"]
                )
            second.rollback()
            api.Environment(second, api.SUPERUSER_ID, {})[lock]._whatsapp_lock(
                self.gateway_id, ["18095550199"]
            )
        with self.registry.cursor() as third:
            third.execute("SELECT 1")
            with self.registry.cursor() as first:
                api.Environment(first, api.SUPERUSER_ID, {})[lock]._whatsapp_lock(
                    self.gateway_id, ["18095550198"]
                )
            api.Environment(third, api.SUPERUSER_ID, {})[lock]._whatsapp_lock(
                self.gateway_id, ["18095550197"]
            )
