from odoo import fields, models

from ..const import (
    DEFAULT_CARRIED_FORWARD_ACCOUNT,
    DEFAULT_NON_ADMITTED_ACCOUNT,
    DEDUCTIBLE_DESTINATIONS,
)

ACCOUNT_DOMAIN = "[('deprecated', '=', False)]"


class ResCompany(models.Model):
    _inherit = "res.company"

    # R62: settings of the closing entries.
    l10n_do_dgii_returns_journal_id = fields.Many2one(
        "account.journal",
        string="Closing journal (DGII returns)",
        domain="[('type', '=', 'general'), ('company_id', '=', id)]",
        help="Journal of the closing entries. Empty: the company's first "
        "miscellaneous journal.",
    )
    l10n_do_dgii_returns_itbis_payable_account_id = fields.Many2one(
        "account.account",
        string="ITBIS payable account (IT-1 33)",
    )
    l10n_do_dgii_returns_withholding_payable_account_id = fields.Many2one(
        "account.account",
        string="ITBIS withholdings payable account (IT-1 62)",
        help="Empty: the ITBIS payable account.",
    )
    l10n_do_dgii_returns_itbis_carried_account_id = fields.Many2one(
        "account.account",
        string="ITBIS credit carried forward account (IT-1 29, 34)",
        help=f"Empty: account {DEFAULT_CARRIED_FORWARD_ACCOUNT} of the chart.",
    )
    l10n_do_dgii_returns_non_admitted_account_id = fields.Many2one(
        "account.account",
        string="Non-admitted proportional ITBIS account (Anexo 53 - 55)",
        help=f"Empty: account {DEFAULT_NON_ADMITTED_ACCOUNT} of the chart.",
    )
    l10n_do_dgii_returns_difference_account_id = fields.Many2one(
        "account.account",
        string="Return differences account (ITBIS and ISR)",
    )
    l10n_do_dgii_returns_isr_payable_account_id = fields.Many2one(
        "account.account",
        string="ISR withholdings payable account (IR-17)",
    )
    l10n_do_dgii_returns_isr_carried_account_id = fields.Many2one(
        "account.account",
        string="ISR credit carried forward account (IR-17)",
    )
    l10n_do_dgii_returns_complementary_account_id = fields.Many2one(
        "account.account",
        string="Complementary-benefits tax expense account (IR-17)",
    )
    l10n_do_dgii_returns_anexo27_account_id = fields.Many2one(
        "account.account",
        string="Account of Anexo 27 (card acquirers, Norma 08-04)",
    )
    l10n_do_dgii_returns_anexo28_account_id = fields.Many2one(
        "account.account",
        string="Account of Anexo 28 (air tickets, BSP-IATA)",
    )
    l10n_do_dgii_returns_anexo30_account_id = fields.Many2one(
        "account.account",
        string="Account of Anexo 30 (hotel packages)",
    )
    l10n_do_dgii_returns_destination = fields.Selection(
        DEDUCTIBLE_DESTINATIONS,
        string="Default deductible destination (IT-1)",
        default="taxed_goods",
        help="Row of Anexo A section IX of deductible ITBIS whose tax names no "
        "destination.",
    )

    def _l10n_do_dgii_returns_account_by_code(self, code):
        self.ensure_one()
        return self.env["account.account"].search(
            [
                *self.env["account.account"]._check_company_domain(self),
                ("code", "=", code),
            ],
            limit=1,
        )

    def _l10n_do_dgii_returns_setting(self, name):
        """R62: a setting of the closing entries, with its default."""
        self.ensure_one()
        company = self.with_company(self)
        if name == "journal":
            return company.l10n_do_dgii_returns_journal_id or self.env[
                "account.journal"
            ].search(
                [
                    *self.env["account.journal"]._check_company_domain(self),
                    ("type", "=", "general"),
                ],
                limit=1,
            )
        if name == "withholding_payable":
            return (
                company.l10n_do_dgii_returns_withholding_payable_account_id
                or company.l10n_do_dgii_returns_itbis_payable_account_id
            )
        if name == "itbis_carried":
            return company.l10n_do_dgii_returns_itbis_carried_account_id or (
                company._l10n_do_dgii_returns_account_by_code(
                    DEFAULT_CARRIED_FORWARD_ACCOUNT
                )
            )
        if name == "non_admitted":
            return company.l10n_do_dgii_returns_non_admitted_account_id or (
                company._l10n_do_dgii_returns_account_by_code(
                    DEFAULT_NON_ADMITTED_ACCOUNT
                )
            )
        return company[f"l10n_do_dgii_returns_{name}_account_id"]
