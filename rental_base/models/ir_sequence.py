# Part of rental-vertical See LICENSE file for full copyright and licensing details.

from odoo import api, models


class IrSequence(models.Model):
    _inherit = "ir.sequence"

    @api.model
    def next_by_code(self, sequence_code, sequence_date=None):
        if sequence_code != "sale.order":
            return super().next_by_code(sequence_code, sequence_date)
        type_id = self.env.context.get("default_type_id")
        if type_id:
            order_type = self.env["sale.order.type"].browse(type_id)
            if order_type.sequence_id:
                return order_type.sequence_id._next(sequence_date=sequence_date)
        # The rental sequences have the code of ordinary orders, because
        # sale_order_type asks for it. Odoo would take whichever of them the
        # database returns first, so leave the rental ones out.
        rental_sequences = self._get_rental_only_sequences()
        if rental_sequences:
            sequence = self.search(
                [
                    ("code", "=", sequence_code),
                    ("company_id", "in", [self.env.company.id, False]),
                    ("id", "not in", rental_sequences.ids),
                ],
                order="company_id, id",
                limit=1,
            )
            if sequence:
                return sequence._next(sequence_date=sequence_date)
        return super().next_by_code(sequence_code, sequence_date)

    @api.model
    def _get_rental_only_sequences(self):
        """The sequences only rental order types use, and the one this module
        ships even if no type uses it any more."""
        types = (
            self.env["sale.order.type"]
            .sudo()
            .with_context(active_test=False)
            .search([("sequence_id", "!=", False)])
        )
        rental_types = types.filtered("is_rental_type")
        shipped = self.env.ref("rental_base.seq_rental_order", raise_if_not_found=False)
        sequences = rental_types.sequence_id | (shipped or self.browse()).sudo()
        ordinary = self.env.ref("sale.seq_sale_order", raise_if_not_found=False)
        return (
            sequences
            - (types - rental_types).sequence_id
            - (ordinary or self.browse()).sudo()
        )
