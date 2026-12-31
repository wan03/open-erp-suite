# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
import re
from decimal import Decimal, InvalidOperation

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError, ValidationError

from .policy_texts import OPTIONS, VALUE_SOURCES

TIME_RE = re.compile(r"^([01]\d|2[0-3]):[0-5]\d:[0-5]\d$")

# every choice of section C.2, in order (P1 to P12)
CHOICES = [
    "cost_method",
    "specific_order",
    "lot_pooling",
    "measurement",
    "impairment_reversal",
    "selling_costs_pct",
    "surplus_transfer",
    "tax_gain_timing",
    "tax_gain_class",
    "long_term_days",
    "closing_price_source",
    "cutoff_time",
]
YES_NO = [("yes", "Yes"), ("no", "No")]


def _source():
    return fields.Text(readonly=True, copy=True)


def _chosen_by():
    return fields.Many2one("res.users", readonly=True, copy=True)


def _chosen_at():
    return fields.Datetime(readonly=True, copy=True)


def _note(label):
    return fields.Char(string=label)


def _help():
    return fields.Html(compute="_compute_options_help", sanitize=False)


class AccountCryptoPolicy(models.Model):
    """A version of a company's accounting and tax choices for crypto
    assets (spec section C)."""

    _name = "account.crypto.policy"
    _description = "Crypto accounting and tax policy"
    _order = "company_id, effective_date desc, id desc"
    _check_company_auto = True

    name = fields.Char(compute="_compute_name", store=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    effective_date = fields.Date(required=True, default=fields.Date.context_today)
    state = fields.Selection(
        [
            ("draft", "Draft"),
            ("confirmed", "Confirmed"),
            ("superseded", "Superseded"),
        ],
        required=True,
        default="draft",
        readonly=True,
        copy=False,
    )
    confirmed_by_id = fields.Many2one("res.users", readonly=True, copy=False)
    confirmed_at = fields.Datetime(readonly=True, copy=False)
    can_confirm = fields.Boolean(compute="_compute_can_confirm")
    missing_text = fields.Text(compute="_compute_can_confirm")

    # P1 to P12 -------------------------------------------------------------
    cost_method = fields.Selection(
        [
            ("fifo", "First in, first out"),
            ("average", "Weighted average cost"),
            ("specific", "Specific identification"),
        ],
        string="Cost method",
    )
    specific_order = fields.Selection(
        [
            ("fifo", "Oldest first"),
            ("lifo", "Newest first"),
            ("hifo", "Highest cost first"),
            ("lofo", "Lowest cost first"),
        ],
        string="Standing order for specific identification",
    )
    lot_pooling = fields.Selection(
        [
            ("place", "By place (wallet or account)"),
            ("company", "By company (all places together)"),
        ],
        string="Lot pooling",
    )
    measurement = fields.Selection(
        [
            ("cost", "Cost, with no period-end adjustment"),
            ("cost_impairment", "Cost less impairment"),
            ("revaluation", "Revaluation with surplus in equity"),
            ("fair_value_pl", "Fair value through profit or loss"),
            (
                "inventory_nrv",
                "Inventory at the lower of cost and net realisable value",
            ),
            (
                "broker_fv_less_costs",
                "Broker-trader inventory at fair value less costs to sell",
            ),
        ],
        string="Subsequent measurement",
    )
    impairment_reversal = fields.Selection(
        YES_NO, string="Reverse impairments up to cost"
    )
    selling_costs_pct = fields.Char(
        string="Estimated costs to sell, %",
        help="A percentage from 0 to 10 with up to 2 decimals, for example 0.50.",
    )
    surplus_transfer = fields.Selection(
        YES_NO,
        string="On a sale under revaluation, move the surplus to retained earnings",
    )
    tax_gain_timing = fields.Selection(
        [
            ("each_disposal", "On each disposal (sale, swap, payment or fee)"),
            ("on_money", "Only when converted into money"),
        ],
        string="When the tax gain arises",
    )
    tax_gain_class = fields.Selection(
        [
            ("capital", "Capital gain"),
            ("ordinary", "Ordinary income"),
            ("undecided", "Not decided (ask your accountant)"),
        ],
        string="Tax classification of the gain",
    )
    long_term_days = fields.Char(
        string="Days for long term",
        help="Whole number of days; a holding longer than this is long term. "
        "Suggestion: 365.",
    )
    closing_price_source = fields.Selection(
        [
            ("connector_ticker", "Exchange price at the cut-off time"),
            ("manual", "Price typed by the user"),
        ],
        string="Closing price",
    )
    cutoff_time = fields.Char(
        string="Cut-off time",
        help="Time of day in the company's time zone, HH:MM:SS. Suggestion: 23:59:59.",
    )

    # who chose each option, when, from which source (R11) -----------------
    cost_method_source = _source()
    cost_method_chosen_by = _chosen_by()
    cost_method_chosen_at = _chosen_at()
    cost_method_note = _note("Note on the cost method")
    cost_method_help = _help()
    specific_order_source = _source()
    specific_order_chosen_by = _chosen_by()
    specific_order_chosen_at = _chosen_at()
    specific_order_note = _note("Note on the standing order")
    specific_order_help = _help()
    lot_pooling_source = _source()
    lot_pooling_chosen_by = _chosen_by()
    lot_pooling_chosen_at = _chosen_at()
    lot_pooling_note = _note("Note on lot pooling")
    lot_pooling_help = _help()
    measurement_source = _source()
    measurement_chosen_by = _chosen_by()
    measurement_chosen_at = _chosen_at()
    measurement_note = _note("Note on the measurement")
    measurement_help = _help()
    impairment_reversal_source = _source()
    impairment_reversal_chosen_by = _chosen_by()
    impairment_reversal_chosen_at = _chosen_at()
    impairment_reversal_note = _note("Note on impairment reversals")
    impairment_reversal_help = _help()
    selling_costs_pct_source = _source()
    selling_costs_pct_chosen_by = _chosen_by()
    selling_costs_pct_chosen_at = _chosen_at()
    selling_costs_pct_note = _note("Note on the costs to sell")
    selling_costs_pct_help = _help()
    surplus_transfer_source = _source()
    surplus_transfer_chosen_by = _chosen_by()
    surplus_transfer_chosen_at = _chosen_at()
    surplus_transfer_note = _note("Note on the surplus transfer")
    surplus_transfer_help = _help()
    tax_gain_timing_source = _source()
    tax_gain_timing_chosen_by = _chosen_by()
    tax_gain_timing_chosen_at = _chosen_at()
    tax_gain_timing_note = _note("Note on the tax gain timing")
    tax_gain_timing_help = _help()
    tax_gain_class_source = _source()
    tax_gain_class_chosen_by = _chosen_by()
    tax_gain_class_chosen_at = _chosen_at()
    tax_gain_class_note = _note("Note on the tax classification")
    tax_gain_class_help = _help()
    long_term_days_source = _source()
    long_term_days_chosen_by = _chosen_by()
    long_term_days_chosen_at = _chosen_at()
    long_term_days_note = _note("Note on the long term")
    long_term_days_help = _help()
    closing_price_source_source = _source()
    closing_price_source_chosen_by = _chosen_by()
    closing_price_source_chosen_at = _chosen_at()
    closing_price_source_note = _note("Note on the closing price")
    closing_price_source_help = _help()
    cutoff_time_source = _source()
    cutoff_time_chosen_by = _chosen_by()
    cutoff_time_chosen_at = _chosen_at()
    cutoff_time_note = _note("Note on the cut-off time")
    cutoff_time_help = _help()

    # accounts and journal (R15) --------------------------------------------
    gain_account_id = fields.Many2one(
        "account.account",
        string="Realised gain account",
        check_company=True,
        domain="[('account_type', '=', 'income_other')]",
    )
    loss_account_id = fields.Many2one(
        "account.account",
        string="Realised loss account",
        check_company=True,
        domain="[('account_type', '=', 'expense_other')]",
    )
    fee_account_id = fields.Many2one(
        "account.account",
        string="Fees paid in crypto account",
        check_company=True,
        domain="[('account_type', '=', 'expense')]",
    )
    adjustment_account_id = fields.Many2one(
        "account.account",
        string="Remeasurement adjustment account",
        check_company=True,
        domain="[('account_type', 'in', ('asset_current', 'asset_non_current'))]",
    )
    remeasure_loss_account_id = fields.Many2one(
        "account.account",
        string="Remeasurement loss account",
        check_company=True,
        domain="[('account_type', '=', 'expense_other')]",
    )
    remeasure_gain_account_id = fields.Many2one(
        "account.account",
        string="Remeasurement gain or reversal account",
        check_company=True,
        domain="[('account_type', '=', 'income_other')]",
    )
    surplus_account_id = fields.Many2one(
        "account.account",
        string="Revaluation surplus account",
        check_company=True,
        domain="[('account_type', '=', 'equity')]",
    )
    retained_account_id = fields.Many2one(
        "account.account",
        string="Retained earnings account",
        check_company=True,
        domain="[('account_type', '=', 'equity')]",
    )
    refund_difference_account_id = fields.Many2one(
        "account.account",
        string="Crypto refund difference account",
        check_company=True,
    )
    surcharge_account_id = fields.Many2one(
        "account.account",
        string="Network-fee surcharge income account",
        check_company=True,
    )
    journal_id = fields.Many2one(
        "account.journal",
        string="Journal for crypto entries",
        check_company=True,
        domain="[('type', '=', 'general')]",
        help="Left empty, confirming creates or reuses the journal Criptoactivos "
        "(CRIP).",
    )
    movement_ids = fields.One2many("account.crypto.movement", "policy_id")

    # ----------------------------------------------------------------------
    @api.depends("company_id", "effective_date")
    def _compute_name(self):
        for policy in self:
            company = policy.company_id.name or ""
            policy.name = f"{company} {policy.effective_date or ''}"

    def _crypto_needed_choices(self):
        """The choices this version must have, given its other choices."""
        self.ensure_one()
        needed = ["cost_method"]
        if self.cost_method == "specific":
            needed.append("specific_order")
        needed += ["lot_pooling", "measurement"]
        if self.measurement == "cost_impairment":
            needed.append("impairment_reversal")
        if self.measurement in ("inventory_nrv", "broker_fv_less_costs"):
            needed.append("selling_costs_pct")
        if self.measurement == "revaluation":
            needed.append("surplus_transfer")
        needed += [
            "tax_gain_timing",
            "tax_gain_class",
            "long_term_days",
            "closing_price_source",
            "cutoff_time",
        ]
        return needed

    def _crypto_needed_accounts(self):
        self.ensure_one()
        needed = [
            "gain_account_id",
            "loss_account_id",
            "fee_account_id",
            "refund_difference_account_id",
            "surcharge_account_id",
        ]
        if self.measurement and self.measurement != "cost":
            needed += [
                "adjustment_account_id",
                "remeasure_loss_account_id",
                "remeasure_gain_account_id",
            ]
        if self.measurement == "revaluation":
            needed.append("surplus_account_id")
            if self.surplus_transfer == "yes":
                needed.append("retained_account_id")
        return needed

    @api.depends(*CHOICES, *[f"{c}_chosen_at" for c in CHOICES])
    def _compute_can_confirm(self):
        for policy in self:
            missing = [
                policy._fields[name].get_description(self.env)["string"]
                for name in policy._crypto_needed_choices()
                if not policy[name]
            ]
            policy.missing_text = "\n".join(missing) or False
            policy.can_confirm = policy.state == "draft" and not missing

    @api.depends_context("lang")
    def _compute_options_help(self):
        for policy in self:
            for choice in CHOICES:
                policy[f"{choice}_help"] = policy._crypto_options_html(choice)

    def _crypto_options_html(self, choice):
        if choice in OPTIONS:
            labels = dict(
                self._fields[choice]._description_selection(self.env)
            )
            items = Markup()
            for value, (explanation, sources) in OPTIONS[choice].items():
                items += Markup(
                    "<li><strong>%s</strong>: %s<br/>"
                    "<small class='text-muted'>%s</small>"
                    "</li>"
                ) % (
                    labels.get(value, value),
                    self.env._(explanation),
                    " ".join(self.env._(source) for source in sources),
                )
            return Markup("<ul class='mb-0'>%s</ul>") % items
        sources = VALUE_SOURCES.get(choice, [])
        return Markup("<small class='text-muted'>%s</small>") % escape(
            " ".join(self.env._(source) for source in sources)
        )

    def _crypto_source_text(self, choice, value):
        if not value:
            return False
        if choice in OPTIONS:
            sources = OPTIONS[choice].get(value, (None, []))[1]
        else:
            sources = VALUE_SOURCES.get(choice, [])
        return "\n".join(self.env._(source) for source in sources)

    @api.onchange(*CHOICES)
    def _onchange_crypto_sources(self):
        """R11: show the source of the option as soon as it is picked; the
        stamp written on save stays the record of it."""
        for choice in CHOICES:
            self[f"{choice}_source"] = self._crypto_source_text(choice, self[choice])

    def _crypto_choice_vals(self, vals):
        """Who chose, when and from which source, for each choice in vals."""
        stamp = {}
        now = fields.Datetime.now()
        for choice in CHOICES:
            if choice in vals and vals[choice]:
                stamp[f"{choice}_source"] = self._crypto_source_text(
                    choice, vals[choice]
                )
                stamp[f"{choice}_chosen_by"] = self.env.user.id
                stamp[f"{choice}_chosen_at"] = now
            elif choice in vals:
                stamp[f"{choice}_source"] = False
                stamp[f"{choice}_chosen_by"] = False
                stamp[f"{choice}_chosen_at"] = False
        return stamp

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get("crypto_policy_copy"):
            for vals in vals_list:
                vals.update(self._crypto_choice_vals(vals))
        policies = super().create(vals_list)
        policies._crypto_check_values()
        return policies

    def write(self, vals):
        frozen = set(vals) - {"state", "confirmed_by_id", "confirmed_at", "name"}
        if frozen and self.filtered(lambda p: p.state != "draft"):
            raise UserError(
                self.env._(
                    "A confirmed policy version cannot be changed. Create a new "
                    "version from a later date."
                )
            )
        changed = {
            choice: value
            for choice, value in vals.items()
            if choice in CHOICES and any(p[choice] != value for p in self)
        }
        vals = dict(vals, **self._crypto_choice_vals(changed))
        result = super().write(vals)
        if set(vals) & set(CHOICES):
            self._crypto_check_values()
        return result

    def _crypto_check_values(self):
        for policy in self:
            if policy.selling_costs_pct:
                pct = policy._crypto_selling_costs()
                if pct is None or not Decimal(0) <= pct <= Decimal(10) or (
                    pct != pct.quantize(Decimal("0.01"))
                ):
                    raise ValidationError(
                        self.env._(
                            "The estimated costs to sell are a percentage from 0 to "
                            "10 with at most 2 decimals."
                        )
                    )
            if policy.long_term_days and (
                not policy.long_term_days.strip().isdigit()
                or int(policy.long_term_days) <= 0
            ):
                raise ValidationError(
                    self.env._("The days for long term are a positive whole number.")
                )
            if policy.cutoff_time and not TIME_RE.match(policy.cutoff_time.strip()):
                raise ValidationError(
                    self.env._("The cut-off time is written HH:MM:SS, like 23:59:59.")
                )

    def _crypto_selling_costs(self):
        self.ensure_one()
        try:
            return Decimal((self.selling_costs_pct or "0").strip().replace(",", "."))
        except InvalidOperation:
            return None

    def _crypto_long_term_days(self):
        self.ensure_one()
        return int(self.long_term_days or 365)

    def _crypto_cutoff(self):
        """The cut-off as (hour, minute, second)."""
        self.ensure_one()
        text = (self.cutoff_time or "23:59:59").strip()
        hour, minute, second = (int(part) for part in text.split(":"))
        return hour, minute, second

    # confirmation ----------------------------------------------------------
    def _crypto_protected_change(self, action):
        """Extension point for the two-person rule (R13, R62). Return a
        record (for example a change request) when the change must wait for
        a second person; a falsy value applies it at once."""
        return False

    def action_confirm(self):
        for policy in self:
            if policy.state != "draft":
                raise UserError(self.env._("Only a draft version can be confirmed."))
            policy._crypto_check_complete()
            pending = policy._crypto_protected_change("confirm")
            if pending:
                return pending
            policy._crypto_do_confirm()
        return True

    def _crypto_check_complete(self):
        self.ensure_one()
        if not self.can_confirm:
            raise UserError(
                self.env._(
                    "Choose an option for every choice before confirming:\n%s",
                    self.missing_text or "",
                )
            )
        missing = [
            self._fields[name].get_description(self.env)["string"]
            for name in self._crypto_needed_accounts()
            if not self[name]
        ]
        if missing:
            raise UserError(
                self.env._(
                    "Set these accounts before confirming:\n%s", "\n".join(missing)
                )
            )
        if self.lot_pooling == "company":
            Place = self.env["account.crypto.place"].with_context(active_test=False)
            places = Place.search(
                [("company_id", "=", self.company_id.id)]
            )
            for coin, coin_places in places.grouped("coin_id").items():
                if len(coin_places.account_id) > 1:
                    raise UserError(
                        self.env._(
                            "Lots pooled by company need every place of %s to use "
                            "the same holding account.",
                            coin.code,
                        )
                    )
        later = self.search(
            [
                ("company_id", "=", self.company_id.id),
                ("state", "in", ("confirmed", "superseded")),
                ("effective_date", ">=", self.effective_date),
                ("id", "!=", self.id),
            ],
            limit=1,
        )
        if later:
            raise UserError(
                self.env._(
                    "A new version must start after the version in force from %s.",
                    later.effective_date,
                )
            )

    def _crypto_do_confirm(self):
        self.ensure_one()
        if not self.journal_id:
            self.sudo().journal_id = self.company_id._crypto_default_journal()
        previous = self.search(
            [("company_id", "=", self.company_id.id), ("state", "=", "confirmed")]
        )
        previous.sudo().state = "superseded"
        self.sudo().write(
            {
                "state": "confirmed",
                "confirmed_by_id": self.env.user.id,
                "confirmed_at": fields.Datetime.now(),
            }
        )
        self.env["account.crypto.log"]._crypto_log(
            "setting_change",
            self.env._("Policy version from %s confirmed.", self.effective_date),
            record=self,
            company=self.company_id,
        )

    def action_new_version(self):
        """A new draft version from the next day, with the same choices
        (R11)."""
        self.ensure_one()
        latest = self.search(
            [("company_id", "=", self.company_id.id)],
            order="effective_date desc",
            limit=1,
        )
        start = max(
            fields.Date.context_today(self),
            fields.Date.add(latest.effective_date, days=1),
        )
        new = self.copy({"effective_date": start, "state": "draft"})
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": new.id,
            "view_mode": "form",
        }

    def copy(self, default=None):
        # a new version keeps who chose each option and when (R11)
        return super(
            AccountCryptoPolicy, self.with_context(crypto_policy_copy=True)
        ).copy(default)

    @api.ondelete(at_uninstall=False)
    def _unlink_only_draft(self):
        if self.filtered(lambda p: p.state != "draft"):
            raise UserError(self.env._("A confirmed policy version cannot be deleted."))

    @api.model
    def _crypto_policy_at(self, company, date, raise_if_none=True):
        """The version in force for a company on a date (R11, R12)."""
        policy = self.sudo().search(
            [
                ("company_id", "=", company.id),
                ("state", "in", ("confirmed", "superseded")),
                ("effective_date", "<=", date),
            ],
            order="effective_date desc, id desc",
            limit=1,
        )
        if not policy and raise_if_none:
            raise UserError(
                self.env._(
                    "Before recording crypto asset movements, the company must "
                    "choose its accounting and tax policy (Accounting ‣ "
                    "Configuration ‣ Crypto assets ‣ Policy)."
                )
            )
        return policy.with_env(self.env)
