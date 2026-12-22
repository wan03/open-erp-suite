from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    l10n_do_ecf_enabled = fields.Boolean(
        related="company_id.l10n_do_ecf_enabled", readonly=False
    )
    l10n_do_ecf_environment = fields.Selection(
        related="company_id.l10n_do_ecf_environment"
    )
    l10n_do_ecf_certificate_id = fields.Many2one(
        related="company_id.l10n_do_ecf_certificate_id", readonly=False
    )
    l10n_do_ecf_start_date = fields.Date(
        related="company_id.l10n_do_ecf_start_date", readonly=False
    )
    l10n_do_ecf_trade_name = fields.Char(
        related="company_id.l10n_do_ecf_trade_name", readonly=False
    )
    l10n_do_ecf_branch = fields.Char(
        related="company_id.l10n_do_ecf_branch", readonly=False
    )
    l10n_do_ecf_municipality_code = fields.Char(
        related="company_id.l10n_do_ecf_municipality_code", readonly=False
    )
    l10n_do_ecf_economic_activity = fields.Char(
        related="company_id.l10n_do_ecf_economic_activity", readonly=False
    )
    l10n_do_ecf_offline = fields.Boolean(
        related="company_id.l10n_do_ecf_offline", readonly=False
    )
    l10n_do_ecf_send_rate = fields.Integer(
        related="company_id.l10n_do_ecf_send_rate", readonly=False
    )
    l10n_do_ecf_low_range_threshold = fields.Integer(
        related="company_id.l10n_do_ecf_low_range_threshold", readonly=False
    )
    l10n_do_ecf_public_base_url = fields.Char(
        related="company_id.l10n_do_ecf_public_base_url", readonly=False
    )
    l10n_do_ecf_inbound_auth = fields.Boolean(
        related="company_id.l10n_do_ecf_inbound_auth", readonly=False
    )
    l10n_do_ecf_certificate_subject = fields.Char(
        related="company_id.l10n_do_ecf_certificate_subject"
    )
    l10n_do_ecf_certificate_serial = fields.Char(
        related="company_id.l10n_do_ecf_certificate_serial"
    )
    l10n_do_ecf_certificate_expiry = fields.Datetime(
        related="company_id.l10n_do_ecf_certificate_expiry"
    )
    l10n_do_ecf_certificate_warning = fields.Char(
        related="company_id.l10n_do_ecf_certificate_warning"
    )
    l10n_do_ecf_service_urls = fields.Text(
        related="company_id.l10n_do_ecf_service_urls"
    )
    l10n_do_ecf_service_url_warning = fields.Char(
        related="company_id.l10n_do_ecf_service_url_warning"
    )

    l10n_do_ecf_deduction_mode = fields.Selection(
        related="company_id.l10n_do_ecf_deduction_mode", readonly=False
    )
    l10n_do_ecf_deposit_type_check = fields.Selection(
        related="company_id.l10n_do_ecf_deposit_type_check", readonly=False
    )
    l10n_do_ecf_deposit_line_kind = fields.Selection(
        related="company_id.l10n_do_ecf_deposit_line_kind", readonly=False
    )
    l10n_do_ecf_deduction_withholding = fields.Selection(
        related="company_id.l10n_do_ecf_deduction_withholding", readonly=False
    )

    def l10n_do_ecf_action_change_environment(self):
        return self.company_id.l10n_do_ecf_action_change_environment()

    def l10n_do_ecf_action_create_precertification_ranges(self):
        self.company_id.l10n_do_ecf_action_create_precertification_ranges()
        return self.env.ref("l10n_do_ecf.action_l10n_do_ecf_range").read()[0]
