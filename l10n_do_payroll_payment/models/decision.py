# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, models
from odoo.exceptions import ValidationError

from .common import AGREEMENT, DB1


class PayrollDecisionAnswer(models.Model):
    _inherit = "l10n_do.payroll.decision.answer"

    @api.constrains("decision_id", "option_id", "note")
    def _check_l10n_do_db1_reference(self):
        """R46: the answer “collective agreement” gives the agreement's or the
        award's reference in its notes."""
        for answer in self:
            if (
                answer.decision_id.code == DB1
                and answer.option_id.code == AGREEMENT
                and not (answer.note or "").strip()
            ):
                raise ValidationError(
                    self.env._(
                        "Give the reference of the collective agreement or of the "
                        "arbitral award in the notes."
                    )
                )
