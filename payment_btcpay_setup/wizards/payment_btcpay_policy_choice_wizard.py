# Copyright 2026 open-erp-suite contributors
# License GPL-3.0 or later (https://www.gnu.org/licenses/gpl).

from markupsafe import Markup, escape

from odoo import api, fields, models
from odoo.exceptions import UserError

from ..models.payment_btcpay_policy_choice import POLICIES, POLICY_OPTIONS
from ..models.payment_provider import (
    FEE_OPTIONS,
    IDENTIFICATION_OPTIONS,
    NOTICE_OPTIONS,
    REFUND_OPTIONS,
)

OPTION_FIELDS = {
    "crypto_identification": "option_identification",
    "crypto_notice": "option_notice",
    "refund_basis": "option_refund",
    "network_fee": "option_fee",
}


class PaymentBtcpayPolicyChoiceWizard(models.TransientModel):
    """The form in which a company makes one legal or tax choice (R78): no
    option is selected at first, and the options are shown in a fixed order
    with their sources."""

    _name = "payment.btcpay.policy.choice.wizard"
    _description = "Make a legal or tax choice for crypto payments"

    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    currency_id = fields.Many2one(related="company_id.currency_id")
    policy = fields.Selection(POLICIES, string="Decision", required=True)
    option_identification = fields.Selection(
        IDENTIFICATION_OPTIONS, string="Identification option"
    )
    option_notice = fields.Selection(NOTICE_OPTIONS, string="Notice option")
    option_refund = fields.Selection(REFUND_OPTIONS, string="Refund option")
    option_fee = fields.Selection(FEE_OPTIONS, string="Network fee option")
    threshold_amount = fields.Monetary(string="Amount", currency_field="currency_id")
    note = fields.Text()
    sources_html = fields.Html(
        string="Options and their sources", compute="_compute_texts", sanitize=False
    )
    rules_html = fields.Html(
        string="Rules that always apply", compute="_compute_texts", sanitize=False
    )
    current_option = fields.Char(
        string="Current choice", compute="_compute_texts", readonly=True
    )

    @api.depends("policy", "company_id")
    def _compute_texts(self):
        Choice = self.env["payment.btcpay.policy.choice"]
        rules = Markup("<ul>%s</ul>") % Markup("").join(
            Markup("<li>%s</li>") % rule for rule in Choice._built_in_rules()
        )
        for wizard in self:
            wizard.rules_html = rules
            if not wizard.policy:
                wizard.sources_html = False
                wizard.current_option = False
                continue
            blocks = []
            for option in POLICY_OPTIONS[wizard.policy]:
                sources = Markup("").join(
                    Markup("<li>%s</li>") % source
                    for source in Choice._option_sources(wizard.policy, option)
                )
                blocks.append(
                    Markup('<div class="o_btcpay_option_sources mb-2">')
                    + Markup("<strong>%s</strong>") % Choice._option_label(option)
                    + Markup("<ul>%s</ul>") % sources
                    + Markup("</div>")
                )
            wizard.sources_html = Markup("").join(blocks) + (
                Markup('<p class="text-muted fst-italic">%s</p>')
                % escape(
                    self.env._(
                        "These options are not legal advice. Ask your accountant or "
                        "lawyer."
                    )
                )
            )
            current = Choice._current_choices(wizard.company_id).get(wizard.policy)
            wizard.current_option = current._option_text() if current else False

    def _chosen_option(self):
        self.ensure_one()
        return self[OPTION_FIELDS[self.policy]] if self.policy else False

    def action_confirm(self):
        self.ensure_one()
        option = self._chosen_option()
        if not option or option not in POLICY_OPTIONS[self.policy]:
            raise UserError(self.env._("Choose one of the options."))
        self.env["payment.btcpay.policy.choice"].create(
            {
                "company_id": self.company_id.id,
                "policy": self.policy,
                "option": option,
                "threshold_amount": self.threshold_amount
                if option == "threshold"
                else 0.0,
                "note": self.note,
            }
        )
        return {"type": "ir.actions.act_window_close"}
