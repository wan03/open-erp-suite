# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError

# (field, lowest, highest); our design: 0 turns a reminder off.
LINK_SETTING_RANGES = (
    ("contract_link_reminder_days_1", 0, 365),
    ("contract_link_reminder_days_2", 0, 365),
    ("contract_link_unpaid_days", 1, 365),
)


class ResCompany(models.Model):
    _inherit = "res.company"

    # R125
    contract_link_reminder_days_1 = fields.Integer(
        string="First payment link reminder (days after sending)",
        default=3,
        help="0 sends no first reminder.",
    )
    contract_link_reminder_days_2 = fields.Integer(
        string="Second payment link reminder (days after sending)",
        default=7,
        help="0 sends no second reminder.",
    )
    # R126
    contract_link_unpaid_days = fields.Integer(
        string="Consider the invoice unpaid after (days)",
        default=15,
        help="Days after the payment link was sent after which an invoice that "
        "is still open counts as unpaid, as a declined last charge does.",
    )

    @api.constrains(*(name for name, __, __ in LINK_SETTING_RANGES))
    def _check_contract_link_settings(self):
        for company in self:
            for name, low, high in LINK_SETTING_RANGES:
                value = company[name]
                if not low <= value <= high:
                    raise ValidationError(
                        self.env._(
                            "%(setting)s must be between %(low)s and %(high)s "
                            "(%(value)s was given).",
                            setting=self._fields[name].get_description(self.env)[
                                "string"
                            ],
                            low=low,
                            high=high,
                            value=value,
                        )
                    )
            first = company.contract_link_reminder_days_1
            second = company.contract_link_reminder_days_2
            if first and second and second <= first:
                raise ValidationError(
                    self.env._(
                        "The second payment link reminder must come after the first."
                    )
                )
            if max(first, second) >= company.contract_link_unpaid_days:
                raise ValidationError(
                    self.env._(
                        "Payment link reminders must come before the invoice "
                        "counts as unpaid."
                    )
                )
