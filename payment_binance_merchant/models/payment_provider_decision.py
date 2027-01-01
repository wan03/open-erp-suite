# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError

INTERNAL_WRITE = "payment_provider_decision_internal"


class PaymentProviderDecision(models.Model):
    """R15: a choice made at setup on a question the law or the provider's rules
    leave open. Never edited nor deleted: choosing again adds a record and marks
    the earlier one replaced."""

    _name = "payment.provider.decision"
    _description = "Payment Provider Setup Decision"
    _order = "decided_at desc, id desc"
    _rec_name = "option_label"

    provider_id = fields.Many2one(
        comodel_name="payment.provider",
        required=True,
        ondelete="cascade",
        index=True,
        readonly=True,
    )
    company_id = fields.Many2one(
        comodel_name="res.company", required=True, readonly=True
    )
    topic = fields.Char(required=True, readonly=True, index=True)
    topic_title = fields.Char(string="Question", readonly=True)
    option = fields.Char(required=True, readonly=True)
    option_label = fields.Char(string="Choice", readonly=True)
    sources = fields.Text(readonly=True)
    user_id = fields.Many2one(
        string="Chosen By", comodel_name="res.users", required=True, readonly=True
    )
    decided_at = fields.Datetime(string="Chosen On", required=True, readonly=True)
    superseded_by_id = fields.Many2one(
        string="Replaced By",
        comodel_name="payment.provider.decision",
        readonly=True,
        ondelete="restrict",
    )
    is_superseded = fields.Boolean(string="Replaced", compute="_compute_is_superseded")
    list_date = fields.Date(
        string="List Date Confirmed",
        readonly=True,
        help="For the eligibility acknowledgement: the date of Binance's list of "
        "prohibited countries that was read.",
    )

    def _compute_is_superseded(self):
        for decision in self:
            decision.is_superseded = bool(decision.superseded_by_id)

    @api.model_create_multi
    def create(self, vals_list):
        if not self.env.context.get(INTERNAL_WRITE):
            raise UserError(
                self.env._("Setup decisions are only made through the decision form.")
            )
        return super().create(vals_list)

    def write(self, vals):
        if not self.env.context.get(INTERNAL_WRITE) or set(vals) - {"superseded_by_id"}:
            raise UserError(self.env._("A setup decision cannot be changed."))
        return super().write(vals)

    @api.ondelete(at_uninstall=False)
    def _unlink_never(self):
        raise UserError(self.env._("A setup decision cannot be deleted."))

    @api.model
    def _record(self, provider, topic_key, option_key, **extra):
        """Record a decision chosen by the current user, and mark the decision it
        replaces. Only administrators choose."""
        if not self.env.user.has_group("base.group_system"):
            raise AccessError(self.env._("Only administrators make setup decisions."))
        topic = provider._get_decision_topics().get(topic_key)
        if not topic:
            raise UserError(self.env._("This setup decision is not known."))
        options = {key: (label, sources) for key, label, sources in topic["options"]}
        if option_key not in options:
            raise UserError(self.env._("This option is not one of the topic's."))
        label, sources = options[option_key]
        values = {
            "provider_id": provider.id,
            "company_id": provider.company_id.id,
            "topic": topic_key,
            "topic_title": topic["title"],
            "option": option_key,
            "option_label": label,
            "sources": sources,
            "user_id": self.env.user.id,
            "decided_at": fields.Datetime.now(),
            **extra,
        }
        if topic_key == "binance_eligibility":
            values.setdefault("list_date", provider.binance_prohibited_list_date)
        model = self.sudo().with_context(**{INTERNAL_WRITE: True})
        previous = model.search(
            [
                ("provider_id", "=", provider.id),
                ("topic", "=", topic_key),
                ("superseded_by_id", "=", False),
                *self._record_scope_domain(values),
            ]
        )
        decision = model.create(values)
        previous.write({"superseded_by_id": decision.id})
        provider.invalidate_recordset(["binance_decision_ids"])
        return decision.with_env(self.env)

    @api.model
    def _record_scope_domain(self, values):
        """Hook: narrow which earlier decisions a new one replaces (for example
        per journal)."""
        return []
