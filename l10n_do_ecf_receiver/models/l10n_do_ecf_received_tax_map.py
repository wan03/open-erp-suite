from odoo import api, fields, models

from odoo.addons.l10n_do_ecf.const import BILLING_INDICATORS

from ..const import GOODS_SERVICES

# R36: defaults from the l10n_do purchase-tax templates.
DEFAULT_MAPPING = (
    ("1", "1", "tax_18_purch"),
    ("1", "2", "tax_18_purch_serv"),
    ("2", "any", "tax_16_purch"),
    ("4", "any", "tax_0_purch"),
)


class L10nDoEcfReceivedTaxMap(models.Model):
    """R36 (our design): (billing indicator, goods/services) -> purchase tax."""

    _name = "l10n_do_ecf.received.tax_map"
    _description = "Tax mapping of received e-CF"
    _order = "company_id, indicator, goods_services"
    _check_company_auto = True

    company_id = fields.Many2one(
        "res.company",
        required=True,
        default=lambda self: self.env.company,
        ondelete="cascade",
    )
    indicator = fields.Selection(
        BILLING_INDICATORS, string="Billing indicator", required=True
    )
    goods_services = fields.Selection(
        GOODS_SERVICES, string="Goods or services", required=True, default="any"
    )
    tax_id = fields.Many2one(
        "account.tax",
        string="Purchase tax",
        required=True,
        check_company=True,
        domain="[('type_tax_use', '=', 'purchase')]",
    )

    _unique_row = models.Constraint(
        "UNIQUE(company_id, indicator, goods_services)",
        "This billing indicator and kind already have a tax.",
    )

    @api.model
    def _fill_defaults(self, companies):
        """R36: add the default rows whose l10n_do tax exists and whose key has no
        row yet."""
        for company in companies:
            Template = self.env["account.chart.template"].with_company(company)
            existing = {
                (row.indicator, row.goods_services)
                for row in self.sudo().search([("company_id", "=", company.id)])
            }
            for indicator, kind, xmlid in DEFAULT_MAPPING:
                if (indicator, kind) in existing:
                    continue
                tax = Template.ref(xmlid, raise_if_not_found=False)
                if tax:
                    self.sudo().create(
                        {
                            "company_id": company.id,
                            "indicator": indicator,
                            "goods_services": kind,
                            "tax_id": tax.id,
                        }
                    )

    @api.model
    def _find(self, company, indicator, kind):
        """R36: the most specific row for (indicator, kind): the row of the kind,
        else the "any" row. `kind` "any" (R43 step 4: a global discount or
        surcharge with no line of its indicator) takes only the "any" row."""
        rows = self.sudo().search(
            [("company_id", "=", company.id), ("indicator", "=", indicator)]
        )
        order = ("any",) if kind == "any" else (kind, "any")
        for key in order:
            row = rows.filtered(lambda r, key=key: r.goods_services == key)[:1]
            if row:
                return row.tax_id
        return self.env["account.tax"]
