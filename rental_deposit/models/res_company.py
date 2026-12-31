# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import Command, api, fields, models
from odoo.exceptions import UserError, ValidationError

DEPOSIT_MODES = [
    ("products", "From the products"),
    ("fixed", "Fixed amount"),
    ("percent", "Percent of the rental"),
    ("none", "No deposit"),
]
DEPOSIT_DUE = [
    ("before_confirmation", "Before the order is confirmed"),
    ("before_pickup", "Before the items are handed over"),
    ("no_block", "No block, warning only"),
]


class ResCompany(models.Model):
    _inherit = "res.company"

    # R92
    rental_deposit_account_id = fields.Many2one(
        "account.account",
        string="Customer deposits account",
        domain="[('account_type', '=', 'liability_current'), ('reconcile', '=', True)]",
        help="Current liability account where the security deposits received "
        "are held until they are applied or returned.",
    )
    # R87
    rental_deposit_mode_default = fields.Selection(
        [mode for mode in DEPOSIT_MODES if mode[0] != "none"],
        string="Default deposit mode",
        default="products",
        required=True,
    )
    # R88
    rental_deposit_due_default = fields.Selection(
        DEPOSIT_DUE,
        string="Deposit collection",
        default="before_pickup",
        required=True,
    )
    # R97
    rental_deposit_product_id = fields.Many2one(
        "product.product",
        string="Product for deposits",
        domain="[('type', '=', 'service')]",
        help="Product of the deposit invoices, when deposits are backed by a "
        "fiscal document.",
    )
    # R102
    rental_deposit_apply_journal_id = fields.Many2one(
        "account.journal",
        string="Deposit application journal",
        domain="[('type', '=', 'general')]",
        help="Journal of the entries that apply deposits to invoices. Empty "
        "means the company's miscellaneous journal.",
    )
    # R103
    rental_deposit_difference_account_id = fields.Many2one(
        "account.account",
        string="Deposit settlement differences account",
        domain="[('account_type', 'in', ('expense', 'expense_other'))]",
        help="Expense account of the part of a deposit that a credit note "
        "does not give back, for example a tax a localisation removed.",
    )
    # R90, R98, R105
    rental_deposit_send_request = fields.Boolean(
        string="Send the deposit request", default=True
    )
    rental_deposit_send_receipt = fields.Boolean(
        string="Send the deposit receipt", default=True
    )
    rental_deposit_send_settlement = fields.Boolean(
        string="Send the settlement", default=True
    )
    # R100
    rental_deposit_settle_days = fields.Integer(
        string="Days to settle the deposit after the return", default=7
    )
    rental_deposit_sequence_id = fields.Many2one(
        "ir.sequence", string="Deposit sequence", readonly=True, copy=False
    )

    _rental_deposit_settle_days_positive = models.Constraint(
        "CHECK(rental_deposit_settle_days >= 0)",
        "The days to settle a deposit cannot be negative.",
    )

    # ------------------------------------------------------------------
    # Set-up
    # ------------------------------------------------------------------

    def _rental_deposit_setup(self):
        """Give each company its deposit sequence (R89) and its deposit
        product (R97)."""
        for company in self.sudo():
            if not company.rental_deposit_sequence_id:
                company.rental_deposit_sequence_id = self.env["ir.sequence"].create(
                    {
                        "name": self.env._(
                            "Security deposits of %(company)s", company=company.name
                        ),
                        "code": "rental.deposit",
                        "prefix": "DEP/%(range_year)s/",
                        "padding": 5,
                        "use_date_range": True,
                        "company_id": company.id,
                    }
                )
            if not company.rental_deposit_product_id:
                company._rental_deposit_create_product()

    def _rental_deposit_create_product(self):
        self.ensure_one()
        langs = [code for code, _name in self.env["res.lang"].get_installed()]
        names = {
            lang: self.with_context(lang=lang).env._("Security deposit")
            for lang in {"en_US", *langs}
        }
        product = (
            self.env["product.product"]
            .sudo()
            .with_context(lang="en_US")
            .create(
                {
                    "name": names["en_US"],
                    "type": "service",
                    "sale_ok": True,
                    "purchase_ok": False,
                    "list_price": 0.0,
                    "company_id": self.id,
                    "taxes_id": [Command.clear()],
                    "supplier_taxes_id": [Command.clear()],
                }
            )
        )
        product.product_tmpl_id.update_field_translations("name", names)
        self.rental_deposit_product_id = product

    @api.model_create_multi
    def create(self, vals_list):
        companies = super().create(vals_list)
        companies._rental_deposit_setup()
        return companies

    # ------------------------------------------------------------------
    # Checks
    # ------------------------------------------------------------------

    @api.constrains(
        "rental_deposit_account_id",
        "rental_deposit_difference_account_id",
        "rental_deposit_apply_journal_id",
        "rental_deposit_product_id",
    )
    def _check_rental_deposit_settings(self):
        """R4, R92: the accounts, the journal and the product of the deposit
        settings belong to the company."""
        for company in self:
            for account in (
                company.rental_deposit_account_id,
                company.rental_deposit_difference_account_id,
            ):
                if account and not account.filtered_domain(
                    self.env["account.account"]._check_company_domain(company)
                ):
                    raise UserError(
                        self.env._(
                            "The account %(account)s does not belong to "
                            "%(company)s.",
                            account=account.display_name,
                            company=company.name,
                        )
                    )
            account = company.rental_deposit_account_id
            if account and (
                account.account_type != "liability_current" or not account.reconcile
            ):
                raise ValidationError(
                    self.env._(
                        "The customer deposits account must be a current "
                        "liability account that allows reconciliation."
                    )
                )
            journal = company.rental_deposit_apply_journal_id
            if journal and journal.company_id != company:
                raise UserError(
                    self.env._(
                        "The journal %(journal)s does not belong to %(company)s.",
                        journal=journal.display_name,
                        company=company.name,
                    )
                )
            product = company.rental_deposit_product_id
            if product and product.company_id not in (company, self.browse()):
                raise UserError(
                    self.env._(
                        "The product %(product)s does not belong to %(company)s.",
                        product=product.display_name,
                        company=company.name,
                    )
                )

    def _rental_deposit_account(self):
        """R92: the deposit account, required before the first deposit."""
        self.ensure_one()
        if not self.rental_deposit_account_id:
            raise UserError(
                self.env._(
                    "Choose the customer deposits account in the rental "
                    "settings of %(company)s first.",
                    company=self.name,
                )
            )
        return self.rental_deposit_account_id

    def _rental_deposit_apply_journal(self):
        """R102: the application journal, by default the miscellaneous
        journal."""
        self.ensure_one()
        journal = self.rental_deposit_apply_journal_id or self.env[
            "account.journal"
        ].sudo().search(
            [("company_id", "=", self.id), ("type", "=", "general")],
            order="sequence, id",
            limit=1,
        )
        if not journal:
            raise UserError(
                self.env._(
                    "%(company)s has no miscellaneous journal to apply "
                    "deposits.",
                    company=self.name,
                )
            )
        return journal
