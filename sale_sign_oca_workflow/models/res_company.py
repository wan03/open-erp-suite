# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import fields, models


class ResCompany(models.Model):
    _inherit = "res.company"

    # R122, R127, R145: the quotation settings (open question Q6: confirm on,
    # company signature off).
    sign_workflow_sale_company_signs = fields.Boolean(
        string="The company also signs quotations",
        help="When sending a quotation to sign, the salesperson signs for the "
        "company after the customer.",
    )
    sign_workflow_sale_confirm = fields.Boolean(
        string="Confirm the order when signing is complete",
        default=True,
        help="When the last signer signs, the quotation is confirmed, unless it is "
        "past its expiration date or it must be paid first.",
    )
