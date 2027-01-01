# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class HrPayslipRun(models.Model):
    _inherit = "hr.payslip.run"

    def _l10n_do_post(self):
        """R8: the payslips that this call posts in their run's entry get their
        net-pay item linked."""
        pending = self.env["hr.payslip"]
        for run in self.sudo():
            pending |= run.slip_ids.filtered(
                lambda slip: slip.state == "done"
                and not slip.move_id
                and slip._l10n_do_applies()
                and slip._l10n_do_posted_by_run()
            )
        res = super()._l10n_do_post()
        pending.filtered("move_id")._l10n_do_link_run_net_pay()
        return res
