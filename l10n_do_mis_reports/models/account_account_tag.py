# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo import fields, models


class AccountAccountTag(models.Model):
    _inherit = "account.account.tag"

    # R38: "A-1 <box>" or "B-1 <box>" on the tags this module ships; an account
    # carrying such a tag goes to that box of that annex, whatever its code.
    l10n_do_ir2_box = fields.Char(
        string="IR-2 box",
        help="Box of the IR-2 annex A-1 or B-1 that accounts with this tag go to, "
        "written 'A-1 <box>' or 'B-1 <box>'.",
    )
