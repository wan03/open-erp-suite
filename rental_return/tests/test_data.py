# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo.tests import tagged

from .common import RentalReturnCommon


@tagged("post_install", "-at_install")
class TestCommonData(RentalReturnCommon):
    def test_t0_company_in_dop(self):
        """T0, maintainer's answer 4 on #269: C1's currency is DOP, and so
        are its rental orders, charges and charge invoices."""
        dop = self.env.ref("base.DOP")
        self.assertEqual(self.company.currency_id, dop)
        order, _rental = self._rental_ra()
        self.assertEqual(order.currency_id, dop)
        self.assertEqual(order.amount_total, 9000.0)
