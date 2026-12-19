# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl.html).

from odoo import api, models
from odoo.exceptions import ValidationError

IR2_ANNEXES = ("A-1", "B-1")


class AccountAccount(models.Model):
    _inherit = "account.account"

    @api.constrains("tag_ids")
    def _check_l10n_do_ir2_box_tags(self):
        """R39: at most one A-1 box tag and at most one B-1 box tag."""
        for account in self:
            boxes = account.tag_ids.filtered("l10n_do_ir2_box").mapped(
                "l10n_do_ir2_box"
            )
            for annex in IR2_ANNEXES:
                annex_boxes = sorted(b for b in boxes if b.startswith(annex + " "))
                if len(annex_boxes) > 1:
                    raise ValidationError(
                        self.env._(
                            "Account %(account)s can go to only one box of IR-2 "
                            "annex %(annex)s, but it carries the tags of boxes "
                            "%(boxes)s. Remove all but one of them.",
                            account=account.with_company(account.company_ids[:1]).code
                            or account.display_name,
                            annex=annex,
                            boxes=", ".join(annex_boxes),
                        )
                    )
