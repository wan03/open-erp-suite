# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Common data of specs/payment_btcpay_coins.md, section 15.11 (M5).

All data is fictional. The clock follows section 15.1: 2026-12-01 12:00 UTC.
The booked slot is a Monday thirteen days later, so that no minimum notice of
the booking modules installed next to this one refuses it. The booking type
has one resource combination only: two bookings at the same time would be on
the same resources, which is what "the same slot" means here.
"""

from datetime import datetime, timedelta

from freezegun import freeze_time

from odoo import Command
from odoo.tests import TransactionCase, new_test_user

MODULE = "website_sale_resource_booking_payment_hold"

# Section 15.1: the clock of the acceptance tests
NOW = datetime(2026, 12, 1, 12, 0)
# A Monday, 09:00 UTC, in the opening hours of the test calendar
SLOT = datetime(2026, 12, 14, 9, 0)


def at(hour, minute=0, second=0, days=0):
    """2026-12-01 (plus `days`) at the given UTC time, naive."""
    return datetime(2026, 12, 1, hour, minute, second) + timedelta(days=days)


class HoldCommon(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(
            context=dict(
                cls.env.context,
                tracking_disable=True,
                mail_notify_force_send=False,
                no_reset_password=True,
                tz="UTC",
            )
        )
        cls.setup_hold_data()

    @classmethod
    def setup_hold_data(cls):
        env = cls.env
        cls.website = env["website"].get_current_website()
        cls.therapist = new_test_user(
            env,
            login="hold_therapist",
            name="Fictional Therapist",
            email="therapist@example.com",
            groups="base.group_user",
            tz="UTC",
        )
        cls.salesperson = new_test_user(
            env,
            login="hold_salesperson",
            name="Fictional Salesperson",
            email="salesperson@example.com",
            groups="sales_team.group_sale_salesman",
            tz="UTC",
        )
        calendar = env["resource.calendar"].create(
            {
                "name": "Fictional Mondays",
                "tz": "UTC",
                "attendance_ids": [
                    Command.create(
                        {
                            "name": "Monday",
                            "dayofweek": "0",
                            "hour_from": 8,
                            "hour_to": 17,
                            "day_period": "morning",
                        }
                    )
                ],
            }
        )
        room = env["resource.resource"].create(
            {
                "name": "Fictional treatment room",
                "resource_type": "material",
                "calendar_id": calendar.id,
                "tz": "UTC",
            }
        )
        person = env["resource.resource"].create(
            {
                "name": "Fictional Therapist",
                "resource_type": "user",
                "user_id": cls.therapist.id,
                "calendar_id": calendar.id,
                "tz": "UTC",
            }
        )
        combination = env["resource.booking.combination"].create(
            {"resource_ids": [Command.set([room.id, person.id])]}
        )
        cls.booking_type = env["resource.booking.type"].create(
            {
                "name": "Fictional massage",
                "resource_calendar_id": calendar.id,
                "combination_rel_ids": [
                    Command.create({"combination_id": combination.id})
                ],
                "duration": 1,
                "slot_duration": 1,
            }
        )
        cls.product = env["product.product"].create(
            {
                "name": "Fictional massage, one hour",
                "type": "service",
                "list_price": 100,
                "resource_booking_type_id": cls.booking_type.id,
                "resource_booking_timeout": 1,
                "website_published": True,
            }
        )
        pm_unknown = env.ref("payment.payment_method_unknown")
        # D1: a provider in test state whose payments can wait in `pending`
        cls.provider = env["payment.provider"].create(
            {
                "name": "Fictional slow provider",
                "code": "none",
                "state": "test",
                "payment_method_ids": [Command.set(pm_unknown.ids)],
            }
        )
        pm_unknown.active = True
        cls.payment_method = pm_unknown
        cls.customer_a = env["res.partner"].create(
            {"name": "Fictional Customer A", "email": "customer.a@example.com"}
        )
        cls.customer_b = env["res.partner"].create(
            {"name": "Fictional Customer B", "email": "customer.b@example.com"}
        )

    # Helpers

    def make_held_cart(self, partner, when, start=SLOT, salesperson=True):
        """A shop order with one bookable line, whose booking the visitor
        scheduled at `start`; the cart was made at `when`."""
        with freeze_time(when):
            # The expiration of a new hold is a computed, not stored value
            self.product.invalidate_recordset(["resource_booking_expiration"])
            order = (
                self.env["sale.order"]
                .with_context(website_id=self.website.id)
                .create(
                    {
                        "website_id": self.website.id,
                        "partner_id": partner.id,
                        "user_id": salesperson and self.salesperson.id,
                        "order_line": [
                            Command.create({"product_id": self.product.id})
                        ],
                    }
                )
            )
            if not salesperson:
                # The shop gives its orders a salesperson by default
                order.user_id = False
            booking = order.order_line.resource_booking_ids
            self.assertEqual(len(booking), 1)
            booking.write(
                {
                    "start": start,
                    "prereserved_name": partner.name,
                    "prereserved_email": partner.email,
                }
            )
        self.assertEqual(booking.state, "scheduled")
        return order, booking

    def make_transaction(self, order, when, provider=None):
        """A transaction of the shop for `order`, created at `when`."""
        with freeze_time(when):
            return self.env["payment.transaction"].create(
                {
                    "provider_id": (provider or self.provider).id,
                    "payment_method_id": self.payment_method.id,
                    "amount": order.amount_total,
                    "currency_id": order.currency_id.id,
                    "partner_id": order.partner_id.id,
                    "operation": "online_redirect",
                    "sale_order_ids": [Command.set(order.ids)],
                }
            )

    def run_release_cron(self, when):
        """The booking cron of `website_sale_resource_booking`, at `when`."""
        with freeze_time(when):
            self.env["resource.booking"]._cron_cancel_expired()
