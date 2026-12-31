# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Fictional data of the spec's acceptance tests (T0) for rental_late_fee:
rental_return's data, plus the policies LP-DAY and LP-HOUR."""

from odoo.tests import freeze_time

from odoo.addons.rental_return.tests.common import RentalReturnCommon, local

__all__ = ["RentalLateFeeCommon", "local"]


class RentalLateFeeCommon(RentalReturnCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        Policy = cls.env["rental.late.fee.policy"]
        # T0: LP-DAY on the category "Equipos de energía"
        cls.lp_day = Policy.create(
            {
                "name": "Generadores por día",
                "company_id": cls.company.id,
                "period": "day",
                "rate": 800.0,
                "grace_hours": 2.0,
                "grace_mode": "tolerance",
                "rounding": "started",
                "cap_type": "percent_rental",
                "cap_value": 50.0,
            }
        )
        cls.categ_power.with_company(
            cls.company
        ).rental_late_fee_policy_id = cls.lp_day
        # T0: LP-HOUR on the product AND
        cls.lp_hour = Policy.create(
            {
                "name": "Andamios por hora",
                "company_id": cls.company.id,
                "period": "hour",
                "rate": 100.0,
                "grace_hours": 1.0,
                "grace_mode": "deducted",
                "rounding": "started",
                "cap_type": "amount",
                "cap_value": 1000.0,
            }
        )
        cls.scaffold.product_tmpl_id.with_company(
            cls.company
        ).rental_late_fee_policy_id = cls.lp_hour

    def _rental_rb(self):
        """RB: SO-B, 10 AND, 2027-03-01 -> 2027-03-02, delivered 03-01
        08:00. Due 2027-03-02 18:00."""
        order = self._rental_order(
            service=self.s_scaffold, rental_qty=10, start="2027-03-01", end="2027-03-02"
        )
        self._deliver(order, "2027-03-01 08:00")
        return order, self._rental(order)

    def _return(self, order, moment, good=None, lost=0.0, user=None, **wizard_vals):
        """Return items through the wizard at ``moment`` (local). Returns the
        late-fee charges it created."""
        before = self.env["rental.charge"].search([])
        wizard = self._return_wizard(order, moment, user=user)
        if wizard_vals:
            wizard.write(wizard_vals)
        for line in wizard.line_ids:
            line.qty_good = line.qty_pending if good is None else good
            line.qty_lost = lost
        self._confirm_wizard(wizard, moment)
        return (self.env["rental.charge"].search([]) - before).filtered(
            lambda c: c.kind == "late"
        )

    def _late_charges(self, rental):
        return rental.charge_ids.filtered(lambda c: c.kind == "late").sorted("id")

    def _estimate(self, rental, moment):
        with freeze_time(local(moment)):
            rental.invalidate_recordset(["late_fee_estimate", "is_overdue"])
            return rental.late_fee_estimate
