from odoo import api, fields, models

from ..const import (
    FAILURE_LIMIT_DEFAULT,
    FAILURE_LIMIT_PARAM,
    GLOBAL_LIMIT_DEFAULT,
    GLOBAL_LIMIT_PARAM,
    RATE_LIMIT_DEFAULTS,
    RATE_LIMIT_PARAM,
)


def _limit_field(service, period, label):
    index = 0 if period == "minute" else 1
    return fields.Integer(
        string=label,
        config_parameter=RATE_LIMIT_PARAM % (service, period),
        default=RATE_LIMIT_DEFAULTS[service][index],
        groups="account.group_account_manager",
    )


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # R1-R3
    l10n_do_ecf_rcv_enabled = fields.Boolean(
        related="company_id.l10n_do_ecf_rcv_enabled", readonly=False
    )
    l10n_do_ecf_rcv_journal_id = fields.Many2one(
        related="company_id.l10n_do_ecf_rcv_journal_id", readonly=False
    )
    l10n_do_ecf_rcv_responsible_id = fields.Many2one(
        related="company_id.l10n_do_ecf_rcv_responsible_id", readonly=False
    )
    l10n_do_ecf_rcv_expense_type = fields.Selection(
        related="company_id.l10n_do_ecf_rcv_expense_type", readonly=False
    )
    l10n_do_ecf_rcv_proxy_warning = fields.Char(
        related="company_id.l10n_do_ecf_rcv_proxy_warning"
    )

    # R23: the rate limits, as system parameters.
    l10n_do_ecf_rcv_limit_seed_minute = _limit_field(
        "seed", "minute", "Seed requests per IP per minute"
    )
    l10n_do_ecf_rcv_limit_seed_hour = _limit_field(
        "seed", "hour", "Seed requests per IP per hour"
    )
    l10n_do_ecf_rcv_limit_validate_minute = _limit_field(
        "validate", "minute", "Seed validations per IP per minute"
    )
    l10n_do_ecf_rcv_limit_validate_hour = _limit_field(
        "validate", "hour", "Seed validations per IP per hour"
    )
    l10n_do_ecf_rcv_limit_reception_minute = _limit_field(
        "reception", "minute", "Receptions per IP per minute"
    )
    l10n_do_ecf_rcv_limit_reception_hour = _limit_field(
        "reception", "hour", "Receptions per IP per hour"
    )
    l10n_do_ecf_rcv_limit_approval_minute = _limit_field(
        "approval", "minute", "Approvals per IP per minute"
    )
    l10n_do_ecf_rcv_limit_approval_hour = _limit_field(
        "approval", "hour", "Approvals per IP per hour"
    )
    l10n_do_ecf_rcv_limit_all_minute = fields.Integer(
        string="Requests to all services per minute",
        config_parameter=GLOBAL_LIMIT_PARAM,
        default=GLOBAL_LIMIT_DEFAULT,
        groups="account.group_account_manager",
    )
    l10n_do_ecf_rcv_limit_failures = fields.Integer(
        string="Failed requests per IP per 10 minutes",
        config_parameter=FAILURE_LIMIT_PARAM,
        default=FAILURE_LIMIT_DEFAULT,
        groups="account.group_account_manager",
    )

    # Issue #256: the R23 limits are for accounting administrators. Saving the
    # settings reads every system-parameter field, so a system administrator
    # without accounting rights would get an access error; for that user the
    # limits are left out, neither read nor written.
    @api.model
    def _get_classified_fields(self, fnames=None):
        classified = super()._get_classified_fields(fnames)
        classified["config"] = [
            (name, param)
            for name, param in classified["config"]
            if not name.startswith("l10n_do_ecf_rcv_limit_")
            or self._has_field_access(self._fields[name], "read")
        ]
        return classified
