from odoo import fields, models

POST_POLICIES = [
    ("warn", "Warn only"),
    ("refuse_closed", "Refuse closed suppliers"),
    ("refuse_inactive", "Refuse closed and inactive suppliers"),
]


class ResCompany(models.Model):
    _inherit = "res.company"

    # R67: per company; the registry itself is global (R4).
    l10n_do_rnc_post_policy = fields.Selection(
        POST_POLICIES,
        string="Posting check for vendor documents",
        default="warn",
        required=True,
        help="What happens when a vendor bill is posted while its supplier is not "
        "active in DGII's taxpayer list.",
    )
