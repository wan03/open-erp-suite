# Copyright 2026 open-erp-suite contributors
# License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
"""Common fixture of specs/account_bill_receipt_match.md (acceptance tests).

All data is fictional: RNCs in the 199… range, made-up names.
"""

from odoo import Command, fields
from odoo.tests import Form, new_test_user

from odoo.addons.account.tests.common import AccountTestInvoicingCommon

ACTIVITY_XMLID = "account_bill_receipt_match.mail_activity_receipt_mismatch"


class ReceiptMatchCommon(AccountTestInvoicingCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.company = cls.company_data["company"]
        cls.company.write(
            {
                "name": "Ferretería Modelo Demo SRL",
                "vat": "199900049",
                "receipt_match_tolerance": 0.0,
                "receipt_match_check_service": False,
            }
        )
        cls.vendor = cls.env["res.partner"].create(
            {
                "name": "Suministros Ficticios del Caribe SRL",
                "vat": "199900014",
                "is_company": True,
            }
        )
        cls.vendor_2 = cls.env["res.partner"].create(
            {
                "name": "Distribuidora Imaginaria SRL",
                "vat": "199900022",
                "is_company": True,
            }
        )
        company_vals = {
            "company_id": cls.company.id,
            "company_ids": [Command.set(cls.company.ids)],
        }
        cls.ana = new_test_user(
            cls.env,
            login="ana.compras",
            name="Ana Compras",
            groups="purchase.group_purchase_user,stock.group_stock_user",
            **company_vals,
        )
        cls.luis = new_test_user(
            cls.env,
            login="luis.cuentas",
            name="Luis Cuentas",
            groups="account.group_account_invoice",
            **company_vals,
        )
        cls.marta = new_test_user(
            cls.env,
            login="marta.contraloria",
            name="Marta Contraloría",
            groups="account.group_account_manager",
            **company_vals,
        )
        cls.pedro = new_test_user(
            cls.env,
            login="pedro.almacen",
            name="Pedro Almacén",
            groups="stock.group_stock_user",
            **company_vals,
        )
        cls.purchase_manager = new_test_user(
            cls.env,
            login="compras.gerencia",
            name="Gerencia de Compras",
            groups="purchase.group_purchase_manager,stock.group_stock_user",
            **company_vals,
        )
        cls.uom_unit = cls.env.ref("uom.product_uom_unit")
        product_accounts = {
            "property_account_expense_id": cls.company_data[
                "default_account_expense"
            ].id,
            "supplier_taxes_id": [Command.clear()],
            "taxes_id": [Command.clear()],
        }
        cls.p1 = cls.env["product.product"].create(
            {
                "name": "Saco de cemento 42.5 kg",
                "type": "consu",
                "is_storable": True,
                "uom_id": cls.uom_unit.id,
                "purchase_method": "receive",
                "standard_price": 410.0,
                **product_accounts,
            }
        )
        cls.p2 = cls.env["product.product"].create(
            {
                "name": "Tubo PVC 1/2 pulgada",
                "type": "consu",
                "is_storable": True,
                "uom_id": cls.uom_unit.id,
                "purchase_method": "purchase",
                "standard_price": 85.0,
                **product_accounts,
            }
        )
        cls.p3 = cls.env["product.product"].create(
            {
                "name": "Servicio de instalación de tuberías",
                "type": "service",
                "uom_id": cls.uom_unit.id,
                "purchase_method": "purchase",
                "standard_price": 15000.0,
                **product_accounts,
            }
        )
        cls.activity_type = cls.env.ref(ACTIVITY_XMLID)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _end_transaction(self):
        """What happens at commit: recompute, flush and run pre-commit hooks."""
        self.env.cr.flush()
        self.env.invalidate_all()

    def _create_po(
        self, lines, partner=None, buyer=None, company=None, confirm=True, **vals
    ):
        """lines: list of (product, qty[, price[, uom]])."""
        company = company or self.company
        order_lines = []
        for spec in lines:
            product, qty = spec[0], spec[1]
            line_vals = {
                "product_id": product.id,
                "product_qty": qty,
                "price_unit": spec[2] if len(spec) > 2 else product.standard_price,
            }
            if len(spec) > 3:
                line_vals["product_uom_id"] = spec[3].id
            order_lines.append(Command.create(line_vals))
        po = (
            self.env["purchase.order"]
            .with_company(company)
            .create(
                {
                    "partner_id": (partner or self.vendor).id,
                    "user_id": buyer.id if buyer is not None else self.ana.id,
                    "company_id": company.id,
                    "order_line": order_lines,
                    **vals,
                }
            )
        )
        if confirm:
            po.button_confirm()
        return po

    def _validate(self, picking, qty, user=None):
        picking = picking.with_user(user) if user else picking
        for move in picking.move_ids:
            # ``qty`` is in the PO line's unit; the stock move may use another.
            po_uom = move.purchase_line_id.product_uom_id or move.product_uom
            move.quantity = po_uom._compute_quantity(qty, move.product_uom)
        picking.move_ids.picked = True
        res = picking.button_validate()
        if (
            isinstance(res, dict)
            and res.get("res_model") == "stock.backorder.confirmation"
        ):
            Form.from_action(picking.env, res).save().process()
        return picking

    def _receive(self, po, qty, user=None):
        """Validate the pending receipt with done quantity ``qty``."""
        picking = po.picking_ids.filtered(
            lambda p: p.picking_type_code == "incoming"
            and p.state not in ("done", "cancel")
        )[:1]
        self.assertTrue(picking, "no pending receipt")
        self._validate(picking, qty, user=user)
        return picking

    def _return(self, po, qty, user=None):
        """Return ``qty`` units of the last receipt to the vendor (to_refund)."""
        receipt = po.picking_ids.filtered(
            lambda p: p.picking_type_code == "incoming" and p.state == "done"
        ).sorted("id")[-1:]
        env = self.env(user=user) if user else self.env
        wizard = Form(
            env["stock.return.picking"].with_context(
                active_ids=receipt.ids,
                active_id=receipt.id,
                active_model="stock.picking",
            )
        ).save()
        wizard.product_return_moves.write({"quantity": qty, "to_refund": True})
        res = wizard.action_create_returns()
        return_picking = env["stock.picking"].browse(res["res_id"])
        self._validate(return_picking, qty)
        return return_picking

    def _create_bill(
        self, po, qty=None, invoice_date="2026-11-02", post=True, user=None
    ):
        """Create the bill with the order's Create Bill, set ``qty`` on its lines."""
        action = po.action_create_invoice()
        bill = self.env["account.move"].browse(action["res_id"])
        if bill.move_type != "in_invoice":
            # Create Bill makes a credit when everything was billed already;
            # type the bill by hand from the order lines instead.
            bill.unlink()
            bill = self.env["account.move"].create(
                {
                    "move_type": "in_invoice",
                    "partner_id": po.partner_id.id,
                    "company_id": po.company_id.id,
                    "invoice_line_ids": [
                        Command.create(line._prepare_account_move_line())
                        for line in po.order_line
                    ],
                }
            )
        vals = {"invoice_date": fields.Date.to_date(invoice_date)}
        if qty is not None:
            vals["invoice_line_ids"] = [
                Command.update(line.id, {"quantity": qty})
                for line in bill.invoice_line_ids.filtered("purchase_line_id")
            ]
        bill.write(vals)
        if post:
            (bill.with_user(user) if user else bill).action_post()
        return bill

    def _set_quantity(self, bill, qty, line=None):
        """Reset to draft, change the quantity, post again."""
        bill.button_draft()
        line = line or bill.invoice_line_ids.filtered("purchase_line_id")[:1]
        bill.write({"invoice_line_ids": [Command.update(line.id, {"quantity": qty})]})
        bill.action_post()

    def _open_activities(self, move):
        return self.env["mail.activity"].search(
            [
                ("res_model", "=", "account.move"),
                ("res_id", "=", move.id),
                ("activity_type_id", "=", self.activity_type.id),
            ]
        )

    def _notes(self, move):
        return move.message_ids.filtered(
            lambda m: m.subtype_id == self.env.ref("mail.mt_note")
            and m.message_type == "comment"
        )

    def _checked_line(self, bill):
        return bill.line_ids.filtered("receipt_checked")

    def _make_h(self):
        """Test 2: the bill H, P1 x 200 ordered, 150 received, 160 billed."""
        po = self._create_po([(self.p1, 200, 410.0)])
        self._receive(po, 150)
        bill = self._create_bill(po)
        bill.button_draft()
        line = bill.invoice_line_ids.filtered("purchase_line_id")
        bill.write({"invoice_line_ids": [Command.update(line.id, {"quantity": 160})]})
        bill.action_post()
        self._end_transaction()
        return po, bill
