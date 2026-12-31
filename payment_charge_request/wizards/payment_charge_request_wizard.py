# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
"""The charge wizard: data (R2-R8), preview (R9), link (R10) and sharing
(R20, R21).

Steps 2 and 3 add their sources by overriding `_get_source_defaults`,
`_get_document_balance`, `_get_blocking_messages`, `_get_info_messages`,
`_before_create_link` and `_prepare_charge_values`.
"""

from datetime import timedelta

from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools import format_amount
from odoo.tools.image import image_data_uri

from ..models.payment_charge_request import OPEN_STATES

DESCRIPTION_MAX = 200


class PaymentChargeRequestWizard(models.TransientModel):
    _name = "payment.charge.request.wizard"
    _description = "Charge wizard"

    step = fields.Selection(
        [("form", "Data"), ("preview", "Preview"), ("share", "Share")],
        default="form",
        required=True,
    )
    source_model = fields.Char(readonly=True)
    source_id = fields.Integer(readonly=True)
    invoice_id = fields.Many2one("account.move", readonly=True)
    company_id = fields.Many2one(
        "res.company", required=True, default=lambda self: self.env.company
    )
    partner_id = fields.Many2one("res.partner", string="Customer")
    partner_readonly = fields.Boolean(compute="_compute_readonly_flags")
    amount = fields.Monetary(currency_field="currency_id")
    currency_id = fields.Many2one(
        "res.currency",
        string="Currency",
        default=lambda self: self.env.company.currency_id,
        domain="[('active', '=', True)]",
    )
    currency_readonly = fields.Boolean(compute="_compute_readonly_flags")
    description = fields.Char(string="Concept", size=DESCRIPTION_MAX)
    expiry_date = fields.Datetime(string="Expires")
    allow_partial = fields.Boolean(string="Allow partial payments")
    min_partial_amount = fields.Monetary(
        string="Minimum payment", currency_field="currency_id"
    )
    provider_ids = fields.Many2many(
        "payment.provider",
        string="Payment methods",
        domain="[('company_id', '=', company_id),"
        " ('state', 'in', ('enabled', 'test'))]",
        help="Empty: every compatible payment method is offered.",
    )
    no_reminders = fields.Boolean(string="No reminders")

    max_amount = fields.Monetary(
        compute="_compute_max_amount", currency_field="currency_id"
    )
    has_max_amount = fields.Boolean(compute="_compute_max_amount")
    blocking_message = fields.Text(compute="_compute_messages")
    info_html = fields.Html(compute="_compute_messages", sanitize=False)
    open_charge_ids = fields.Many2many(
        "payment.charge.request", compute="_compute_messages"
    )
    preview_html = fields.Html(compute="_compute_preview", sanitize=False)
    method_names = fields.Char(
        string="Payment methods offered", compute="_compute_preview"
    )

    charge_id = fields.Many2one("payment.charge.request", readonly=True)
    public_url = fields.Char(related="charge_id.public_url", string="Link")
    qr_image = fields.Binary(related="charge_id.qr_image")
    partner_has_email = fields.Boolean(compute="_compute_partner_has_email")

    # ------------------------------------------------------------------ opening

    @api.model
    def _action_open(self, source):
        """R1: open the wizard on a source record the user can read."""
        source.check_access("read")
        if not self._user_may_charge():
            raise AccessError(self.env._("You are not allowed to create charges."))
        wizard = self.create(self._get_source_defaults(source))
        return wizard._reopen()

    @api.model
    def _user_may_charge(self):
        user = self.env.user
        return user.has_group("sales_team.group_sale_salesman") or user.has_group(
            "account.group_account_invoice"
        )

    def _reopen(self):
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": self._name,
            "res_id": self.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "new",
            "name": self.env._("Charge"),
        }

    @api.model
    def _get_source_defaults(self, source):
        """R3: defaults from the source."""
        defaults = {
            "source_model": source._name,
            "source_id": source.id,
            "expiry_date": False,
        }
        if source._name == "res.partner":
            company = source.company_id or self.env.company
            defaults.update(
                {
                    "partner_id": source.id,
                    "company_id": company.id,
                    "currency_id": company.currency_id.id,
                    "description": False,
                }
            )
        elif source._name == "account.move":
            if not source.can_charge:
                raise UserError(
                    self.env._(
                        "Only posted customer invoices with an amount due can be "
                        "charged."
                    )
                )
            defaults.update(
                {
                    "invoice_id": source.id,
                    "partner_id": source.partner_id.id,
                    "company_id": source.company_id.id,
                    "currency_id": source.currency_id.id,
                    "description": self.env._(
                        "Invoice %(number)s", number=source.name
                    ),
                }
            )
        company = (
            self.env["res.company"].browse(defaults.get("company_id"))
            or self.env.company
        )
        days = company.charge_default_validity_days
        if days > 0:
            defaults["expiry_date"] = fields.Datetime.now().replace(
                microsecond=0
            ) + timedelta(days=days)
        balance = self._get_document_balance_for(defaults)
        if balance is not None:
            defaults["amount"] = max(balance, 0.0)
        return defaults

    def _get_source_record(self):
        self.ensure_one()
        if not self.source_model or self.source_model not in self.env:
            return None
        return self.env[self.source_model].browse(self.source_id).exists()

    # ------------------------------------------------------------------ R5

    @api.model
    def _get_document_balance_for(self, values):
        """R5: the maximum of a document charge, or None without maximum."""
        invoice = self.env["account.move"].browse(values.get("invoice_id") or [])
        if invoice:
            reserved = self._reserved_amount([("invoice_id", "=", invoice.id)])
            return invoice.currency_id.round(invoice.amount_residual - reserved)
        return None

    @api.model
    def _reserved_amount(self, domain):
        charges = (
            self.env["payment.charge.request"]
            .sudo()
            .search(domain + [("state", "in", OPEN_STATES)])
            .filtered(lambda c: not c.is_expired)
        )
        return sum(charges.mapped("amount_payable"))

    def _get_document_balance(self):
        self.ensure_one()
        return self._get_document_balance_for(
            {"invoice_id": self.invoice_id.id, "source_model": self.source_model}
        )

    def _get_document_name(self):
        self.ensure_one()
        return self.invoice_id.name if self.invoice_id else ""

    @api.depends("invoice_id", "source_model", "source_id")
    def _compute_max_amount(self):
        for wizard in self:
            balance = wizard._get_document_balance()
            wizard.has_max_amount = balance is not None
            wizard.max_amount = balance or 0.0

    @api.depends("invoice_id", "source_model")
    def _compute_readonly_flags(self):
        for wizard in self:
            document = wizard._is_document_source()
            wizard.partner_readonly = document
            wizard.currency_readonly = document

    def _is_document_source(self):
        self.ensure_one()
        return bool(self.invoice_id)

    def _is_invoice_charge(self):
        self.ensure_one()
        return bool(self.invoice_id)

    @api.depends("partner_id.email")
    def _compute_partner_has_email(self):
        for wizard in self:
            wizard.partner_has_email = bool(
                (wizard.charge_id.partner_id or wizard.partner_id).email
            )

    # ------------------------------------------------------------------ R5-R8

    @api.depends(
        "partner_id",
        "amount",
        "currency_id",
        "company_id",
        "expiry_date",
        "allow_partial",
        "min_partial_amount",
        "provider_ids",
        "invoice_id",
    )
    def _compute_messages(self):
        for wizard in self:
            blocking = wizard._get_blocking_messages()
            wizard.blocking_message = "\n".join(blocking) or False
            infos, open_charges = wizard._get_info_messages()
            wizard.open_charge_ids = open_charges
            wizard.info_html = (
                Markup("").join(
                    Markup('<div class="alert alert-info mb-1" role="status">%s</div>')
                    % info
                    for info in infos
                )
                if infos
                else False
            )

    def _get_providers(self, amount=None):
        self.ensure_one()
        if not self.partner_id or not self.currency_id:
            return self.env["payment.provider"]
        return self.env["payment.charge.request"]._get_compatible_providers_for(
            self.company_id,
            self.partner_id,
            self.amount if amount is None else amount,
            self.currency_id,
            self.provider_ids,
        )

    def _get_blocking_messages(self):
        """R5, R7: the messages that block the wizard."""
        self.ensure_one()
        env = self.env
        messages = []
        currency = self.currency_id
        balance = self._get_document_balance()
        if balance is not None and currency:
            document = self._get_document_name()
            if currency.compare_amounts(balance, 0) <= 0:
                messages.append(
                    env._(
                        "Nothing is left to charge on %(document)s.", document=document
                    )
                )
            elif currency.compare_amounts(self.amount, balance) > 0:
                messages.append(
                    env._(
                        "The amount is above the balance due of %(document)s "
                        "(%(balance)s).",
                        document=document,
                        balance=format_amount(env, balance, currency),
                    )
                )
        partner = self.partner_id
        if partner and partner.company_id and partner.company_id != self.company_id:
            messages.append(env._("This contact belongs to another company."))
        if (
            partner
            and currency
            and currency.compare_amounts(self.amount, 0) > 0
            and not self._get_providers()
        ):
            messages.append(
                env._(
                    "No payment method accepts this charge (currency %(currency)s, "
                    "customer from %(country)s). Check the company's payment methods.",
                    currency=currency.name,
                    country=partner.country_id.name or env._("no country"),
                )
            )
        if not self._is_invoice_charge() and not self.company_id.charge_invoice_policy:
            messages.append(
                env._(
                    "Before charging without an invoice, an accounting administrator "
                    "must choose in Settings how charges are invoiced."
                )
            )
        if self.expiry_date and self.expiry_date <= fields.Datetime.now():
            messages.append(env._("The expiry date has already passed."))
        if (
            self.allow_partial
            and currency
            and self.min_partial_amount
            and currency.compare_amounts(self.min_partial_amount, self.amount) > 0
        ):
            messages.append(env._("The minimum payment cannot be above the amount."))
        return messages

    def _get_open_charges_domain(self):
        self.ensure_one()
        domain = [
            ("company_id", "=", self.company_id.id),
            ("state", "in", OPEN_STATES),
        ]
        if self.invoice_id:
            return domain + [
                "|",
                ("invoice_id", "=", self.invoice_id.id),
                (
                    "commercial_partner_id",
                    "=",
                    self.partner_id.commercial_partner_id.id,
                ),
            ]
        return domain + [
            ("commercial_partner_id", "=", self.partner_id.commercial_partner_id.id)
        ]

    def _get_info_messages(self):
        """R8: information lines (not blocking)."""
        self.ensure_one()
        env = self.env
        infos = []
        open_charges = env["payment.charge.request"]
        if self.partner_id:
            open_charges = (
                env["payment.charge.request"]
                .search(self._get_open_charges_domain())
                .filtered(lambda c: not c.is_expired)
            )
            if self.charge_id:
                open_charges -= self.charge_id
            if open_charges:
                infos.append(
                    env._(
                        "There are already %(count)s open charge(s) for this customer.",
                        count=len(open_charges),
                    )
                )
        providers = self._get_providers() if self.amount else env["payment.provider"]
        if any(provider.state == "test" for provider in providers):
            infos.append(
                env._(
                    "Some payment methods are in test mode: they do not take real "
                    "money."
                )
            )
        return infos, open_charges

    def action_view_open_charges(self):
        self.ensure_one()
        action = self.env["ir.actions.act_window"]._for_xml_id(
            "payment_charge_request.action_payment_charge_request"
        )
        action["domain"] = [("id", "in", self.open_charge_ids.ids)]
        action["target"] = "new"
        return action

    # ------------------------------------------------------------------ R9

    @api.model
    def _summary_values(
        self,
        company,
        reference,
        description,
        document,
        amount,
        currency,
        expiry,
        net=None,
        payable=None,
        test_mode=False,
    ):
        """R42 items 1-5, for the page and the preview."""
        return {
            "company": company,
            "logo_src": image_data_uri(company.logo) if company.logo else False,
            "company_email": company.email,
            "company_phone": company.phone,
            "reference": reference,
            "description": description,
            "document": document,
            "amount_text": format_amount(self.env, amount, currency),
            "paid_text": (
                format_amount(self.env, net, currency) if net is not None else False
            ),
            "pending_text": (
                format_amount(self.env, payable, currency) if net is not None else False
            ),
            "expiry_text": expiry,
            "test_mode": test_mode,
        }

    @api.depends(
        "partner_id",
        "amount",
        "currency_id",
        "description",
        "expiry_date",
        "provider_ids",
        "company_id",
        "step",
    )
    def _compute_preview(self):
        for wizard in self:
            if not wizard.currency_id or not wizard.partner_id:
                wizard.preview_html = False
                wizard.method_names = False
                continue
            providers = wizard._get_providers()
            expiry = False
            if wizard.expiry_date:
                preview = self.env["payment.charge.request"].new(
                    {
                        "expiry_date": wizard.expiry_date,
                        "tz": self.env.user.tz,
                        "user_id": self.env.user.id,
                    }
                )
                expiry = preview._format_expiry()
            values = self._summary_values(
                company=wizard.company_id,
                reference=False,
                description=wizard.description,
                document=wizard._get_document_label(),
                amount=wizard.amount,
                currency=wizard.currency_id,
                expiry=expiry,
                test_mode=any(p.state == "test" for p in providers),
            )
            wizard.preview_html = self.env["ir.qweb"]._render(
                "payment_charge_request.charge_summary", values
            )
            wizard.method_names = ", ".join(providers.mapped("name"))

    def _get_document_label(self):
        self.ensure_one()
        if self.invoice_id:
            return self.env._("Invoice %(number)s", number=self.invoice_id.name)
        return False

    # ------------------------------------------------------------------ steps

    def _check_ready(self):
        """Every check of R2, R5 and R7; raises the first problem."""
        self.ensure_one()
        env = self.env
        if self.company_id not in env.user.company_ids:
            raise AccessError(env._("You cannot create a charge in this company."))
        if not self.partner_id:
            raise UserError(env._("Choose the customer."))
        if not self.currency_id:
            raise UserError(env._("Choose the currency."))
        if self.currency_id.compare_amounts(self.amount, 0) <= 0:
            raise UserError(env._("The amount must be above zero."))
        if not (self.description or "").strip():
            raise UserError(env._("Give the concept of the charge."))
        if len(self.description) > DESCRIPTION_MAX:
            raise UserError(
                env._(
                    "The concept is limited to %(max)s characters.", max=DESCRIPTION_MAX
                )
            )
        if self.allow_partial and self.min_partial_amount < 0:
            raise UserError(env._("The minimum payment must be above zero."))
        messages = self._get_blocking_messages()
        if messages:
            raise UserError("\n".join(messages))

    def action_preview(self):
        self.ensure_one()
        if self.currency_id:
            self.amount = self.currency_id.round(self.amount)
        self._check_ready()
        self.step = "preview"
        return self._reopen()

    def action_back(self):
        self.ensure_one()
        self.step = "form"
        return self._reopen()

    def _before_create_link(self):
        """Step 3 creates the opportunity's contact here (R6)."""
        return

    def _prepare_charge_values(self):
        """R10: the values of the new charge."""
        self.ensure_one()
        source = self._get_source_record()
        base_url = source.get_base_url() if source else self.get_base_url()
        return {
            "company_id": self.company_id.id,
            "partner_id": self.partner_id.id,
            "user_id": self.env.user.id,
            "description": self.description.strip(),
            "amount": self.currency_id.round(self.amount),
            "currency_id": self.currency_id.id,
            "expiry_date": self.expiry_date,
            "tz": self.env.user.tz or "UTC",
            "allow_partial": self.allow_partial,
            "min_partial_amount": (
                self.min_partial_amount if self.allow_partial else 0.0
            ),
            "provider_ids": [(6, 0, self.provider_ids.ids)],
            "no_reminders": self.no_reminders,
            "source_model": self.source_model,
            "source_id": self.source_id,
            "invoice_id": self.invoice_id.id,
            "base_url": base_url,
        }

    def action_create_link(self):
        """R10."""
        self.ensure_one()
        if self.charge_id:
            return self._reopen()
        self._before_create_link()
        self._check_ready()
        source = self._get_source_record()
        if source:
            source.check_access("read")
        charge = (
            self.env["payment.charge.request"]
            .with_context(charge_internal_write=True)
            .create(self._prepare_charge_values())
        )
        text = self.env._(
            "Charge %(ref)s created for %(amount)s.",
            ref=charge.name,
            amount=format_amount(self.env, charge.amount, charge.currency_id),
        )
        charge.message_post(body=text, subtype_xmlid="mail.mt_note")
        for record in charge._get_note_records():
            record.sudo().message_post(
                body=text,
                subtype_xmlid="mail.mt_note",
                message_type="comment",
                author_id=self.env.user.partner_id.id,
            )
        self.write({"charge_id": charge.id, "step": "share"})
        return self._reopen()

    def action_link_copied(self):
        self.ensure_one()
        return self.charge_id.action_link_copied()

    def action_show_qr(self):
        self.ensure_one()
        return self.charge_id.action_show_qr()

    def action_send_email(self):
        self.ensure_one()
        return self.charge_id.action_send_email()

    def action_done(self):
        """R20.4: close and open the charge."""
        self.ensure_one()
        return {
            "type": "ir.actions.act_window",
            "res_model": "payment.charge.request",
            "res_id": self.charge_id.id,
            "view_mode": "form",
            "views": [(False, "form")],
            "target": "current",
        }
