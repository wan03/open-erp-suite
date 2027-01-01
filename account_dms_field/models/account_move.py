# Copyright 2027 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).

from odoo import models


class AccountMove(models.Model):
    _name = "account.move"
    _inherit = ["account.move", "dms.field.mixin"]

    def _dms_field_template_records(self):
        """Invoices, credit notes and receipts get a folder; other journal
        entries (payments, statements, closings) do not (issue #323,
        implementer's choice): the tab is for invoices, and a folder and an
        access group per entry would fill the storage."""
        return self.filtered(lambda move: move.is_invoice(include_receipts=True))
