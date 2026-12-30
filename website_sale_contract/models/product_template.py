# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
from odoo import models


class ProductTemplate(models.Model):
    _inherit = "product.template"

    def _website_contract_unit(self, rule_type, count):
        """The name of a recurrence unit, singular when ``count`` is 1. "Month
        last day" reads as month (R39)."""
        units = {
            "daily": (self.env._("day"), self.env._("days")),
            "weekly": (self.env._("week"), self.env._("weeks")),
            "monthly": (self.env._("month"), self.env._("months")),
            "monthlylastday": (self.env._("month"), self.env._("months")),
            "quarterly": (self.env._("quarter"), self.env._("quarters")),
            "semesterly": (self.env._("semester"), self.env._("semesters")),
            "yearly": (self.env._("year"), self.env._("years")),
        }
        singular, plural = units.get(rule_type, ("", ""))
        return singular if count == 1 else plural

    def _website_contract_template(self):
        """The contract template of the product in the current company."""
        self.ensure_one()
        return self.with_company(self.env.company).property_contract_template_id

    def _website_contract_charges_automatically(self):
        self.ensure_one()
        return bool(
            self.is_contract
            and self.sudo()._website_contract_template().charge_automatically
        )

    def _website_contract_recurrence_lines(self):
        """R39: the lines that describe a contract product to shop customers, in
        the language of the context. Empty for other products."""
        self.ensure_one()
        if not self.is_contract:
            return []
        interval = self.recurring_interval
        unit = self._website_contract_unit(self.recurring_rule_type, interval)
        if interval == 1:
            lines = [self.env._("per %(unit)s", unit=unit)]
        else:
            lines = [self.env._("every %(count)s %(unit)s", count=interval, unit=unit)]
        if self.is_auto_renew:
            count = self.auto_renew_interval
            lines.append(
                self.env._(
                    "Renews automatically every %(count)s %(unit)s",
                    count=count,
                    unit=self._website_contract_unit(self.auto_renew_rule_type, count),
                )
            )
        else:
            count = self.recurrence_number
            lines.append(
                self.env._(
                    "Runs for %(count)s %(unit)s",
                    count=count,
                    unit=self._website_contract_unit(self.recurrence_interval, count),
                )
            )
        if self._website_contract_charges_automatically():
            lines.append(
                self.env._(
                    "Later invoices are charged to the payment method you save "
                    "at checkout."
                )
            )
        return lines

    def _website_contract_cart_problem(self, website):
        """R40: why the shop cannot sell this contract product, or an empty
        string when it can."""
        self.ensure_one()
        if not self.is_contract:
            return ""
        if self.recurring_invoicing_type == "post-paid":
            return self.env._(
                "%(product)s is invoiced after each period, which the online shop "
                "does not offer. Please contact us to buy it.",
                product=self.display_name,
            )
        if self.contract_start_date_method not in (False, "manual"):
            return self.env._(
                "%(product)s does not start on the day of purchase, which the "
                "online shop does not offer. Please contact us to buy it.",
                product=self.display_name,
            )
        if website and website.account_on_checkout == "disabled":
            return self.env._(
                "%(product)s needs a customer account to manage it, and this "
                "shop does not offer customer accounts. Please contact us to "
                "buy it.",
                product=self.display_name,
            )
        return ""
