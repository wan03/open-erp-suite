# Copyright 2026 open-erp-suite contributors
# License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).
from odoo import api, fields, models


class MrpScheduleAddProduct(models.TransientModel):
    """R5: put products, and optionally their components, on a schedule."""

    _name = "mrp.schedule.add.product"
    _description = "Add products to a demand schedule"

    mrp_area_id = fields.Many2one(
        comodel_name="mrp.area", string="MRP Area", required=True
    )
    product_ids = fields.Many2many(
        comodel_name="product.product",
        string="Products",
        domain=[("type", "=", "consu"), ("is_storable", "=", True)],
    )
    with_components = fields.Boolean(
        help="Also add the components of the products' bills of materials, at "
        "every level. Components of kits are added in the kit's place.",
    )
    added_count = fields.Integer(readonly=True)
    skipped_names = fields.Char(readonly=True)

    @api.model
    def _is_storable(self, product):
        return product.type == "consu" and product.is_storable

    def _find_or_create_row(self, product):
        area = self.mrp_area_id
        Pma = self.env["product.mrp.area"]
        row = Pma.with_context(active_test=False).search(
            [("product_id", "=", product.id), ("mrp_area_id", "=", area.id)],
            limit=1,
        )
        if row:
            return row, False
        return Pma.create({"product_id": product.id, "mrp_area_id": area.id}), True

    def _components(self, product):
        bom = self.env["mrp.bom"]._bom_find(
            product, company_id=self.mrp_area_id.company_id.id
        )[product]
        return bom, bom.bom_line_ids.product_id

    def _add(self):
        """Return (records whose flag was turned on, refused picked products)."""
        self.ensure_one()
        self.env["mrp.area"]._schedule_check_planner()
        turned_on = self.env["product.mrp.area"]
        changed = False
        refused = self.env["product.product"]
        seen = set()
        queue = []
        for product in self.product_ids:
            seen.add(product.id)
            if not self._is_storable(product):
                refused |= product
                continue
            row, created = self._find_or_create_row(product)
            changed |= created
            if row._schedule_refusal():
                refused |= product
                continue
            queue.append((product, row))
        while queue:
            product, row = queue.pop(0)
            if not row.active:
                row.active = True
                changed = True
            if not row.schedule_active and row.supply_method != "phantom":
                row.schedule_active = True
                turned_on |= row
            if not self.with_components:
                continue
            _bom, components = self._components(product)
            for component in components:
                if component.id in seen or not self._is_storable(component):
                    continue
                seen.add(component.id)
                row, created = self._find_or_create_row(component)
                changed |= created
                queue.append((component, row))
        if turned_on or changed:
            self.mrp_area_id._schedule_mark_needs_run()
        return turned_on, refused

    def action_apply(self):
        self.ensure_one()
        turned_on, refused = self._add()
        self.write(
            {
                "added_count": len(turned_on),
                "skipped_names": ", ".join(refused.mapped("display_name")),
            }
        )
        message = self.env._(
            "%(count)s row(s) put on the demand schedule.", count=len(turned_on)
        )
        if refused:
            message += " " + self.env._(
                "Not added (not storable, or a kit): %(names)s.",
                names=self.skipped_names,
            )
        return self.env["mrp.area"]._schedule_notification(
            message, kind="warning" if refused else "success"
        )
