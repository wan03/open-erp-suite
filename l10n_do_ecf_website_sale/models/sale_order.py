from markupsafe import Markup

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools import float_compare

from ..const import CONSUMER_THRESHOLD, LEGAL_NAME_MAX, RECEIPT_KINDS


class SaleOrder(models.Model):
    _inherit = "sale.order"

    # R21, R24
    l10n_do_ecf_receipt_kind = fields.Selection(
        selection=RECEIPT_KINDS,
        string="Fiscal receipt",
        copy=False,
        help="The e-CF the customer asked for at checkout. Customer invoices "
        "created from this order get the matching document type.",
    )
    l10n_do_ecf_receipt_vat = fields.Char(
        string="Buyer RNC or cédula",
        readonly=True,
        copy=False,
        help="Buyer ID confirmed at checkout, digits only.",
    )
    l10n_do_ecf_receipt_name = fields.Char(
        string="Buyer legal name",
        size=LEGAL_NAME_MAX,
        readonly=True,
        copy=False,
        help="Buyer name confirmed at checkout.",
    )
    l10n_do_ecf_receipt_partner_id = fields.Many2one(
        comodel_name="res.partner",
        string="Invoice address of the fiscal receipt step",
        readonly=True,
        copy=False,
        index="btree_not_null",
    )
    l10n_do_ecf_receipt_locked = fields.Boolean(
        string="Invoice posted",
        compute="_compute_l10n_do_ecf_receipt_locked",
        help="Technical: an invoice of this order is posted.",
    )

    @api.depends("invoice_ids.state")
    def _compute_l10n_do_ecf_receipt_locked(self):
        for order in self:
            order.l10n_do_ecf_receipt_locked = any(
                move.state == "posted" for move in order.sudo().invoice_ids
            )

    def write(self, vals):
        # R24: the kind may change only while no invoice is posted.
        if "l10n_do_ecf_receipt_kind" in vals:
            locked = self.filtered(
                lambda o: o.l10n_do_ecf_receipt_locked
                and o.l10n_do_ecf_receipt_kind != vals["l10n_do_ecf_receipt_kind"]
            )
            if locked:
                raise UserError(
                    self.env._(
                        "The fiscal receipt of %(orders)s cannot change: an invoice "
                        "of the order is already posted.",
                        orders=", ".join(locked.mapped("name")),
                    )
                )
        return super().write(vals)

    # ------------------------------------------------------------------
    # Checkout (R15-R22)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_ws_needs_receipt(self):
        """R15, R26: website orders of e-CF websites billed to a DO address."""
        self.ensure_one()
        return bool(
            self.website_id
            and self.website_id._l10n_do_ecf_ws_is_ecf()
            and self.partner_invoice_id.country_id.code == "DO"
        )

    def _l10n_do_ecf_ws_total_dop(self):
        """R18: the total in DOP, at the company's rate for the order date."""
        self.ensure_one()
        dop = self.env.ref("base.DOP")
        if self.currency_id == dop:
            return self.amount_total
        return self.currency_id._convert(
            self.amount_total,
            dop,
            self.company_id,
            fields.Date.to_date(self.date_order) or fields.Date.context_today(self),
        )

    def _l10n_do_ecf_ws_needs_buyer_id(self):
        """R18: a consumer invoice at or above the threshold names its buyer."""
        self.ensure_one()
        return (
            float_compare(self._l10n_do_ecf_ws_total_dop(), CONSUMER_THRESHOLD, 2) >= 0
        )

    def _l10n_do_ecf_ws_clear_receipt(self):
        """R15: an order billed abroad keeps no kind (l10n_do_ecf R7 decides)."""
        for order in self:
            if (
                order.l10n_do_ecf_receipt_kind
                and not order._l10n_do_ecf_ws_needs_receipt()
            ):
                order.write(
                    {
                        "l10n_do_ecf_receipt_kind": False,
                        "l10n_do_ecf_receipt_vat": False,
                        "l10n_do_ecf_receipt_name": False,
                        "l10n_do_ecf_receipt_partner_id": False,
                    }
                )

    def _l10n_do_ecf_ws_needs_reconfirmation(self):
        """R22: whether the customer must go back to the fiscal receipt step."""
        self.ensure_one()
        if not self._l10n_do_ecf_ws_needs_receipt():
            return False
        if not self.l10n_do_ecf_receipt_kind:
            return True
        if self.partner_invoice_id != self.l10n_do_ecf_receipt_partner_id:
            return True
        return bool(
            self.l10n_do_ecf_receipt_kind == "32"
            and self._l10n_do_ecf_ws_needs_buyer_id()
            and not self.l10n_do_ecf_receipt_vat
        )

    def _l10n_do_ecf_ws_confirm_tax_credit(self, vat, name):
        """R19, R21, R30: give the order an invoice address whose commercial partner
        carries the buyer ID and legal name. Never search partners by RNC (R19.3).

        :param str vat: a valid buyer ID, digits only
        :param str name: the legal name entered (ignored in R19 case 1)
        """
        self.ensure_one()
        order = self.sudo()
        billing = order.partner_invoice_id
        commercial = billing.commercial_partner_id
        if commercial._l10n_do_ecf_ws_digits(commercial.vat) == vat:
            # Case 1: the customer's own company.
            invoice_partner = billing
            name = commercial.name
        else:
            # Case 2: a new company partner for this RNC.
            invoice_partner = self._l10n_do_ecf_ws_create_buyer_company(vat, name)
            buyer = order.partner_id
            if (
                not buyer.parent_id
                and not buyer.is_company
                and not buyer._l10n_do_ecf_ws_has_posted_invoices()
            ):
                buyer.parent_id = invoice_partner
        order.write(
            {
                "l10n_do_ecf_receipt_kind": "31",
                "l10n_do_ecf_receipt_vat": vat,
                "l10n_do_ecf_receipt_name": name,
                "partner_invoice_id": invoice_partner.id,
                "l10n_do_ecf_receipt_partner_id": invoice_partner.id,
            }
        )

    def _l10n_do_ecf_ws_create_buyer_company(self, vat, name):
        """R19 case 2, R30: the company partner, created as Community creates
        checkout partners (website company, salesperson, website)."""
        self.ensure_one()
        billing = self.partner_invoice_id
        website = self.website_id
        values = {
            "is_company": True,
            "name": name,
            "vat": vat,
            "l10n_do_ecf_fiscal_category": "taxpayer",
            "company_id": website.company_id.id or self.company_id.id,
            "user_id": website.salesperson_id.id,
        }
        for fname in (
            "street",
            "street2",
            "city",
            "state_id",
            "zip",
            "country_id",
            "email",
            "phone",
        ):
            value = billing[fname]
            values[fname] = value.id if isinstance(value, models.BaseModel) else value
        if website.specific_user_account:
            values["website_id"] = website.id
        if billing.lang and billing.lang in website.language_ids.mapped("code"):
            values["lang"] = billing.lang
        return (
            self.env["res.partner"]
            .sudo()
            .with_context(tracking_disable=True)
            .create(values)
        )

    def _l10n_do_ecf_ws_confirm_consumer(self, vat=False, name=False):
        """R18, R20, R21. With a buyer ID (at or above the threshold), write it to
        the commercial partner as a final consumer unless it has a valid one.

        :return: the buyer ID and name stored on the order
        """
        self.ensure_one()
        order = self.sudo()
        commercial = order.partner_invoice_id.commercial_partner_id
        if vat:
            partner_values = {}
            current = commercial._l10n_do_ecf_ws_valid_buyer_id()
            if current:
                vat = current
            else:
                partner_values.update(
                    vat=vat, l10n_do_ecf_fiscal_category="final_consumer"
                )
            if commercial._l10n_do_ecf_ws_has_posted_invoices():
                name = commercial.name
            elif name != commercial.name:
                partner_values["name"] = name
            if partner_values:
                commercial.write(partner_values)
        order.write(
            {
                "l10n_do_ecf_receipt_kind": "32",
                "l10n_do_ecf_receipt_vat": vat or False,
                "l10n_do_ecf_receipt_name": name or False,
                "l10n_do_ecf_receipt_partner_id": order.partner_invoice_id.id,
            }
        )
        return vat, name

    # ------------------------------------------------------------------
    # Display (R25)
    # ------------------------------------------------------------------

    def _l10n_do_ecf_ws_receipt_line(self):
        """R25: one line about the fiscal receipt, in the environment's language."""
        self.ensure_one()
        kind = self.l10n_do_ecf_receipt_kind
        if not kind:
            return ""
        vat = self.l10n_do_ecf_receipt_vat
        id_label = (
            (self.env._("RNC") if len(vat) == 9 else self.env._("cédula"))
            if vat
            else ""
        )
        if kind == "31":
            return self.env._(
                "Fiscal receipt: tax credit invoice (e-CF 31) for %(id_label)s "
                "%(id)s, %(name)s",
                id_label=id_label,
                id=vat,
                name=self.l10n_do_ecf_receipt_name,
            )
        if vat:
            return self.env._(
                "Fiscal receipt: consumer invoice (e-CF 32), for %(id_label)s %(id)s, "
                "%(name)s",
                id_label=id_label,
                id=vat,
                name=self.l10n_do_ecf_receipt_name,
            )
        return self.env._("Fiscal receipt: consumer invoice (e-CF 32)")

    def _l10n_do_ecf_ws_tax_groups(self):
        """R12: (name, amount) per tax group of the order; "ITBIS" 0.00 if none."""
        self.ensure_one()
        groups = [
            (group["group_name"], group["tax_amount_currency"])
            for subtotal in (self.tax_totals or {}).get("subtotals", [])
            for group in subtotal["tax_groups"]
        ]
        return groups or [("ITBIS", 0.0)]

    def _send_order_notification_mail(self, mail_template, allow_deferred_sending=True):
        # EXTENDS sale (R25): the confirmation email carries the receipt line.
        self.ensure_one()
        order = self
        if mail_template and mail_template == self._get_confirmation_template():
            order = self.with_context(l10n_do_ecf_ws_confirmation_mail=True)
        return super(SaleOrder, order)._send_order_notification_mail(
            mail_template, allow_deferred_sending=allow_deferred_sending
        )

    def message_post(self, **kwargs):
        # EXTENDS mail (R25): see _send_order_notification_mail.
        order = self
        if (
            self.env.context.get("l10n_do_ecf_ws_confirmation_mail")
            and len(self) == 1
            and self.l10n_do_ecf_receipt_kind
            and kwargs.get("body")
        ):
            lang = self.partner_id.lang or self.env.lang
            line = self.with_context(lang=lang)._l10n_do_ecf_ws_receipt_line()
            kwargs["body"] = Markup(
                '{}<p class="o_l10n_do_ecf_receipt_line">{}</p>'
            ).format(kwargs["body"], line)
            order = self.with_context(l10n_do_ecf_ws_confirmation_mail=False)
        return super(SaleOrder, order).message_post(**kwargs)

    # ------------------------------------------------------------------
    # Invoices (R23)
    # ------------------------------------------------------------------

    def _prepare_invoice(self):
        # EXTENDS sale (R23): the kind gives the document type of every customer
        # invoice created from the order, down payments included.
        values = super()._prepare_invoice()
        if (
            self.l10n_do_ecf_receipt_kind
            and values.get("move_type") == "out_invoice"
            and self.company_id._l10n_do_ecf_is_active()
        ):
            doc_type = self.env.ref(
                f"l10n_do_ecf.document_type_{self.l10n_do_ecf_receipt_kind}",
                raise_if_not_found=False,
            )
            if doc_type:
                values["l10n_latam_document_type_id"] = doc_type.id
        return values

    def _get_invoice_grouping_keys(self):
        # EXTENDS sale (R23): orders of different kinds are not invoiced together.
        return super()._get_invoice_grouping_keys() + ["l10n_latam_document_type_id"]
