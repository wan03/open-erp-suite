from odoo import api, models
from odoo.fields import Domain
from odoo.http import request

from ..const import FISCAL_RECEIPT_ROUTE

TERMS_VIEW = "website_sale.accept_terms_and_conditions"


class Website(models.Model):
    _inherit = "website"

    def _l10n_do_ecf_ws_is_do(self):
        """Terms, "DO website": the company's fiscal country is the DR."""
        self.ensure_one()
        return self.sudo().company_id.account_fiscal_country_id.code == "DO"

    def _l10n_do_ecf_ws_is_ecf(self):
        """Terms, "e-CF website": a DO website whose company issues e-CF."""
        self.ensure_one()
        return bool(
            self._l10n_do_ecf_ws_is_do()
            and self.sudo().company_id._l10n_do_ecf_is_active()
        )

    @api.depends("company_id.account_fiscal_country_id")
    def _compute_show_line_subtotals_tax_selection(self):
        # EXTENDS website_sale (R10), as l10n_ar_website_sale does for Argentina.
        res = super()._compute_show_line_subtotals_tax_selection()
        for website in self:
            if website.company_id and website._l10n_do_ecf_ws_is_do():
                website.show_line_subtotals_tax_selection = "tax_included"
        return res

    @api.model_create_multi
    def create(self, vals_list):
        websites = super().create(vals_list)
        # R27: DO websites ask for the terms at the payment step.
        websites.filtered(
            lambda w: w._l10n_do_ecf_ws_is_do()
        )._l10n_do_ecf_ws_activate_terms()
        return websites

    def _l10n_do_ecf_ws_activate_terms(self):
        """R27: activate Community's payment-step terms checkbox, for these websites
        only (a website-specific copy of the view)."""
        for website in self:
            view = website.with_context(website_id=website.id).viewref(TERMS_VIEW)
            if not view.active:
                view.with_context(website_id=website.id).write({"active": True})

    def _l10n_do_ecf_ws_price_currency(self):
        """R14: currency of the website's default pricelist, else the company's."""
        self.ensure_one()
        website = self.sudo().with_company(self.company_id)
        if self.env["res.groups"]._is_feature_enabled(
            "product.group_product_pricelist"
        ):
            pricelists = website.pricelist_ids
            partner_pricelist = website.user_id.partner_id.property_product_pricelist
            pricelist = (
                partner_pricelist
                if partner_pricelist in pricelists
                else pricelists.sorted()[:1]
            )
            if pricelist:
                return pricelist.currency_id
        return website.company_id.currency_id

    def _get_allowed_steps_domain(self):
        # EXTENDS website_sale (R15): the fiscal receipt step is part of the
        # checkout of e-CF websites, for carts billed to a Dominican address.
        domain = super()._get_allowed_steps_domain()
        order = request and getattr(request, "cart", None)
        if not (
            self._l10n_do_ecf_ws_is_ecf()
            and order
            and order._l10n_do_ecf_ws_needs_receipt()
        ):
            domain = Domain.AND([domain, [("step_href", "!=", FISCAL_RECEIPT_ROUTE)]])
        return domain

    def _l10n_do_ecf_ws_show_itbis_notice(self):
        """R11: DO websites showing prices without tax say so."""
        self.ensure_one()
        return bool(
            self._l10n_do_ecf_ws_is_do()
            and self.show_line_subtotals_tax_selection == "tax_excluded"
        )
