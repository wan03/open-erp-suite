from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    # R62
    l10n_do_dgii_returns_journal_id = fields.Many2one(
        related="company_id.l10n_do_dgii_returns_journal_id", readonly=False
    )
    l10n_do_dgii_returns_itbis_payable_account_id = fields.Many2one(
        related="company_id.l10n_do_dgii_returns_itbis_payable_account_id",
        readonly=False,
    )
    l10n_do_dgii_returns_withholding_payable_account_id = fields.Many2one(
        related="company_id.l10n_do_dgii_returns_withholding_payable_account_id",
        readonly=False,
    )
    l10n_do_dgii_returns_itbis_carried_account_id = fields.Many2one(
        related="company_id.l10n_do_dgii_returns_itbis_carried_account_id",
        readonly=False,
    )
    l10n_do_dgii_returns_non_admitted_account_id = fields.Many2one(
        related="company_id.l10n_do_dgii_returns_non_admitted_account_id",
        readonly=False,
    )
    l10n_do_dgii_returns_difference_account_id = fields.Many2one(
        related="company_id.l10n_do_dgii_returns_difference_account_id",
        readonly=False,
    )
    l10n_do_dgii_returns_isr_payable_account_id = fields.Many2one(
        related="company_id.l10n_do_dgii_returns_isr_payable_account_id",
        readonly=False,
    )
    l10n_do_dgii_returns_isr_carried_account_id = fields.Many2one(
        related="company_id.l10n_do_dgii_returns_isr_carried_account_id",
        readonly=False,
    )
    l10n_do_dgii_returns_complementary_account_id = fields.Many2one(
        related="company_id.l10n_do_dgii_returns_complementary_account_id",
        readonly=False,
    )
    l10n_do_dgii_returns_anexo27_account_id = fields.Many2one(
        related="company_id.l10n_do_dgii_returns_anexo27_account_id", readonly=False
    )
    l10n_do_dgii_returns_anexo28_account_id = fields.Many2one(
        related="company_id.l10n_do_dgii_returns_anexo28_account_id", readonly=False
    )
    l10n_do_dgii_returns_anexo30_account_id = fields.Many2one(
        related="company_id.l10n_do_dgii_returns_anexo30_account_id", readonly=False
    )
    l10n_do_dgii_returns_destination = fields.Selection(
        related="company_id.l10n_do_dgii_returns_destination", readonly=False
    )
