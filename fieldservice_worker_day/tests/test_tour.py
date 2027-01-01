# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import freeze_time as clock_at
from odoo.tests import tagged
from odoo.tools import mute_logger

from .common import FROZEN, DayCase


@tagged("post_install", "-at_install")
class TestOfficeTour(DayCase):
    """Tour 59 of specs/fieldservice_worksheet.md (default desktop size)."""

    # The browser's waits need a clock that moves: start at the same
    # instant as the other tests and let it run.
    freeze_time = clock_at(FROZEN, tick=True)

    def test_59_why_not_complete(self):
        """Tour 59 (R25, R95; journey "why is it not complete"): MARTA sees
        the missing answers, the missing signature and ANA's unsent changes,
        and «Completar» refuses with the three blockers."""
        self.sync_one(self.answer(self.o1, self.q(1), "yes"))
        self.sync(
            [],
            device_time="2027-03-15T12:00:00Z",
            pending={
                "total": 2,
                "orders": [
                    {
                        "order_id": self.o1.id,
                        "count": 2,
                        "oldest": "2027-03-15T11:42:00Z",
                    }
                ],
            },
        )
        # «Completar» is refused on purpose: the server logs that refusal.
        with mute_logger("odoo.http"):
            self.start_tour(
                f"/odoo/action-fieldservice.action_fsm_operation_order/{self.o1.id}",
                "fieldservice_worker_day_office_tour",
                login="marta.despacho",
            )
        self.assertFalse(self.o1.is_closed)
