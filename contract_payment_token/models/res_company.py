# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import api, fields, models
from odoo.exceptions import ValidationError

# R18: (field, lowest, highest)
CHARGE_SETTING_RANGES = (
    ("contract_charge_retries", 0, 10),
    ("contract_charge_retry_days", 1, 30),
    ("contract_charge_stop_days", 0, 365),
)


class ResCompany(models.Model):
    _inherit = "res.company"

    contract_charge_retries = fields.Integer(
        string="Automatic retries after a declined charge",
        default=3,
        help="How many more times a declined automatic charge is tried (0 to 10).",
    )
    contract_charge_retry_days = fields.Integer(
        string="Days between retries",
        default=3,
        help="Days to wait after a declined charge before trying again (1 to 30).",
    )
    contract_charge_stop_days = fields.Integer(
        string="Stop unpaid contracts after (days)",
        default=0,
        help="Terminate a contract whose automatic charges have run out and whose "
        "invoice is still unpaid this many days after the last try (0 to 365). "
        "0 never stops contracts.",
    )
    contract_charge_send_invoice = fields.Boolean(
        string="Email the paid invoice after a successful charge",
        default=True,
    )

    @api.constrains(*(name for name, __, __ in CHARGE_SETTING_RANGES))
    def _check_contract_charge_settings(self):
        for company in self:
            for name, low, high in CHARGE_SETTING_RANGES:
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
