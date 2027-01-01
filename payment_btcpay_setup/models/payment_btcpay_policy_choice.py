# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).
"""Legal and tax choices of a company for crypto payments (spec section 8)."""

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError
from odoo.tools import format_amount

# R71-R74, in the fixed order in which they are listed everywhere.
POLICIES = [
    ("crypto_identification", "Identification of the customer in crypto payments"),
    ("crypto_notice", "Notice about crypto currencies"),
    ("refund_basis", "Basis of the refunds of accepted payments"),
    ("network_fee", "Network fee charged to the customer"),
]
POLICY_OPTIONS = {
    "crypto_identification": ("none", "threshold"),
    "crypto_notice": ("show", "hide"),
    "refund_basis": ("document_amount", "crypto_amount"),
    "network_fee": ("never", "btcpay"),
}
OPTIONS = [
    ("none", "Ask for no additional data"),
    (
        "threshold",
        "Ask for the full name and the ID card number or RNC when the payment is "
        "above an amount",
    ),
    ("show", "Show the notice under the coins"),
    ("hide", "Do not show the notice"),
    (
        "document_amount",
        "The amount of the document in its currency, converted to crypto at the "
        "rate of the day of the refund",
    ),
    ("crypto_amount", "The same quantity of crypto the customer paid"),
    ("never", "Do not charge it"),
    ("btcpay", "Let BTCPay charge it according to its settings"),
]
# R73: the BTCPay refund variant that each refund basis sets.
REFUND_VARIANTS = {"document_amount": "Fiat", "crypto_amount": "RateThen"}
# The provider field that shows each policy (and whose label the change log uses).
PROVIDER_FIELDS = {
    "crypto_identification": "btcpay_crypto_identification",
    "crypto_notice": "btcpay_crypto_notice",
    "refund_basis": "btcpay_refund_basis",
    "network_fee": "btcpay_network_fee",
}
# Fields a choice keeps unchanged once made (R76: a new choice adds a row).
FROZEN_FIELDS = {
    "company_id",
    "policy",
    "option",
    "threshold_amount",
    "user_id",
    "chosen_at",
    "sources",
}


class PaymentBtcpayPolicyChoice(models.Model):
    """One legal or tax choice of a company (R76). A new choice adds a row;
    the latest row of a company and policy is the current one."""

    _name = "payment.btcpay.policy.choice"
    _description = "Legal or tax choice for crypto payments"
    _order = "is_current desc, chosen_at desc, id desc"
    _rec_name = "policy"

    company_id = fields.Many2one(
        "res.company",
        required=True,
        readonly=True,
        default=lambda self: self.env.company,
        index=True,
        ondelete="cascade",
    )
    policy = fields.Selection(POLICIES, required=True, readonly=True)
    option = fields.Selection(OPTIONS, required=True, readonly=True)
    threshold_amount = fields.Monetary(
        string="Amount", currency_field="currency_id", readonly=True
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    user_id = fields.Many2one(
        "res.users",
        string="Chosen by",
        required=True,
        readonly=True,
        default=lambda self: self.env.user,
    )
    chosen_at = fields.Datetime(
        string="Chosen on", required=True, readonly=True, default=fields.Datetime.now
    )
    sources = fields.Text(
        string="Sources shown",
        readonly=True,
        help="The sources of every option, as they were shown when the choice "
        "was made.",
    )
    note = fields.Text()
    is_current = fields.Boolean(string="Current", readonly=True, default=True)

    # === TEXTS === #

    @api.model
    def _policy_label(self, policy):
        return dict(self._fields["policy"]._description_selection(self.env))[policy]

    @api.model
    def _option_label(self, option):
        return dict(self._fields["option"]._description_selection(self.env))[option]

    @api.model
    def _option_sources(self, policy, option):
        """The sources shown with an option (R71-R74), in our words."""
        law_155 = self.env._(
            "Law 155-17, articles 32 and 33: the list of the persons who must apply "
            "anti-money-laundering checks. Ordinary merchants are not on it; some "
            "trades are, such as dealers in precious metals and in vehicles, and "
            "real-estate agents."
        )
        notice = self.env._(
            "Central Bank of the Dominican Republic, communiqué of 30 September 2021, "
            "which repeats the one of 27 June 2017: crypto currencies are not legal "
            "tender, the Central Bank does not back them, nobody is obliged to accept "
            "them, and whoever accepts them does so at their own risk."
        )
        refund = self.env._(
            "Law 358-05, article 62: sales at a distance, including over the "
            "internet, are returned through the same channel as the sale; the law "
            "does not say in which currency or by which means a refund is paid. "
            "Article 87: prices in national currency. BTCPay Server's documentation "
            "on refunds, which describes the ways of computing a refund."
        )
        sources = {
            ("crypto_identification", "none"): [law_155],
            ("crypto_identification", "threshold"): [
                self.env._("Law 155-17, articles 32, 33 and 45."),
                self.env._(
                    "GAFILAT, guide on the regulation of virtual assets and their "
                    "service providers (2023), which repeats the threshold of USD or "
                    "EUR 1,000 that the FATF sets for virtual-asset service "
                    "providers."
                ),
            ],
            ("crypto_notice", "show"): [notice],
            ("crypto_notice", "hide"): [notice],
            ("refund_basis", "document_amount"): [refund],
            ("refund_basis", "crypto_amount"): [refund],
            ("network_fee", "never"): [
                self.env._(
                    "Law 358-05, article 87: a price must not change with the means "
                    "of payment."
                )
            ],
            ("network_fee", "btcpay"): [
                self.env._(
                    "BTCPay Server's frequently asked questions: the fee covers the "
                    "business's later cost of spending many small payments; by "
                    "default BTCPay adds it only after a first partial payment."
                )
            ],
        }
        return sources[(policy, option)]

    @api.model
    def _sources_text(self, policy):
        """The options of a policy in their fixed order, each with its sources,
        as plain text (what the choice form shows, R78)."""
        blocks = []
        for option in POLICY_OPTIONS[policy]:
            lines = [self._option_label(option)]
            lines += [f"- {source}" for source in self._option_sources(policy, option)]
            blocks.append("\n".join(lines))
        return "\n\n".join(blocks)

    @api.model
    def _built_in_rules(self):
        """R75: the rules that are not a choice."""
        return [
            self.env._(
                "Prices and the amount to pay stay in the currency of the document "
                "(Law 358-05, articles 46 and 87)."
            ),
            self.env._(
                "Paying in crypto adds no surcharge and gives no discount (Law "
                "358-05, article 87)."
            ),
            self.env._(
                "Taxes and fiscal documents do not change: an order or invoice paid "
                "in crypto keeps its taxes, its currency and its e-CF. How the crypto "
                "received is valued and taxed belongs to the accounting of the "
                "crypto held."
            ),
        ]

    # === QUERIES === #

    @api.model
    def _current_choices(self, company):
        """The current choice of each policy of ``company``: {policy: choice}."""
        rows = (
            self.sudo()
            .with_context(active_test=False)
            .search(
                [("company_id", "=", company.id), ("is_current", "=", True)],
                limit=len(POLICIES) * 2,
            )
        )
        current = {}
        for row in rows.sorted(lambda r: (r.chosen_at, r.id), reverse=True):
            current.setdefault(row.policy, row)
        return current

    @api.model
    def _missing_policies(self, company):
        """The policies of ``company`` without a choice, in their fixed order."""
        current = self._current_choices(company)
        return [policy for policy, _label in POLICIES if policy not in current]

    @api.model
    def _missing_labels(self, company):
        return ", ".join(self._policy_label(p) for p in self._missing_policies(company))

    def _option_text(self):
        """The option of this choice as the change log shows it."""
        self.ensure_one()
        text = self._option_label(self.option)
        if self.option == "threshold":
            amount = format_amount(self.env, self.threshold_amount, self.currency_id)
            text = f"{text}: {amount}"
        return text

    # === CONSTRAINTS === #

    @api.constrains("policy", "option", "threshold_amount")
    def _check_option(self):
        for choice in self:
            if choice.option not in POLICY_OPTIONS[choice.policy]:
                raise ValidationError(
                    self.env._("This option does not belong to this decision.")
                )
            if choice.option == "threshold" and choice.threshold_amount <= 0:
                raise ValidationError(
                    self.env._(
                        "Enter the amount above which the customer's full name and "
                        "ID card number or RNC are asked for."
                    )
                )

    # === CRUD === #

    @api.model_create_multi
    def create(self, vals_list):
        for vals in vals_list:
            if not vals.get("sources") and vals.get("policy") in POLICY_OPTIONS:
                vals["sources"] = self._sources_text(vals["policy"])
            vals["is_current"] = True
            if vals.get("option") != "threshold":
                vals["threshold_amount"] = 0.0
        choices = self.browse()
        for vals in vals_list:
            company = self.env["res.company"].browse(
                vals.get("company_id") or self.env.company.id
            )
            previous = self._current_choices(company).get(vals.get("policy"))
            choice = super().create([vals])
            if previous:
                previous.sudo().with_context(btcpay_policy_internal=True).write(
                    {"is_current": False}
                )
            choice._apply_to_providers(previous)
            choices |= choice
        return choices

    def write(self, vals):
        if FROZEN_FIELDS & set(vals) or (
            "is_current" in vals and not self.env.context.get("btcpay_policy_internal")
        ):
            raise UserError(
                self.env._(
                    "A legal or tax choice cannot be changed. Make a new choice: the "
                    "old one is kept."
                )
            )
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        raise UserError(
            self.env._(
                "Legal and tax choices are kept. Make a new choice instead of "
                "deleting one."
            )
        )

    def _apply_to_providers(self, previous):
        """R73: the refund basis sets the BTCPay refund variant. R76: the choice
        is written to the change log of every BTCPay provider of the company."""
        self.ensure_one()
        providers = (
            self.env["payment.provider"]
            .sudo()
            .search(
                [("code", "=", "btcpayserver"), ("company_id", "=", self.company_id.id)]
            )
        )
        if not providers:
            return
        if self.policy == "refund_basis":
            providers.with_context(
                btcpay_policy_internal=True, btcpay_skip_webhook_sync=True
            ).write({"btcpay_refund_variant": REFUND_VARIANTS[self.option]})
        providers.invalidate_recordset()
        Audit = self.env["payment.btcpay.audit"].sudo()
        old = previous._option_text() if previous else ""
        new = self._option_text()
        for provider in providers:
            Audit._log(
                provider, "payment.provider", PROVIDER_FIELDS[self.policy], old, new
            )
