"""Supplier layouts (R28, R29) and acceptance test 26."""

from odoo import Command
from odoo.exceptions import AccessError, ValidationError
from odoo.tests import tagged

from .common import ODD_RNC, SUPPLIER_RNC, BillReadingCommon

ODD_RULES = (
    ("taxable_18", r"Base:\s*([\d.,]+)"),
    ("itbis_18", r"Imp\. 18:\s*([\d.,]+)"),
    ("total", r"Neto a cobrar:\s*([\d.,]+)"),
)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestLayouts(BillReadingCommon):
    def make_layout(self, name="Servicios Raros", rules=ODD_RULES, **values):
        values.setdefault("partner_id", self.odd_supplier.id)
        return self.as_user(self.env["l10n_do_bill.layout"], self.marta).create(
            {
                "name": name,
                "rule_ids": [
                    Command.create({"key": key, "expression": expression})
                    for key, expression in rules
                ],
                **values,
            }
        )

    def test_26_supplier_layout(self):
        """Test 26."""
        reading, _bill = self.upload("ODD")
        current = self.current(reading)
        self.assertEqual(current["fiscal_number"], ("B0100000999", "text", "low"))
        self.assertEqual(current["supplier_rnc"], (ODD_RNC, "text", "high"))
        for key in ("taxable_18", "itbis_18", "total"):
            self.assertNotIn(key, current)

        layout = self.make_layout()
        wizard = self.as_user(self.env["l10n_do_bill.layout.test"], self.marta).create(
            {"layout_id": layout.id, "reading_id": reading.id}
        )
        self.assertEqual(
            [
                (row["key"], row["value"], row["line"])
                for row in wizard._l10n_do_bill_results()
            ],
            [
                ("taxable_18", "500.00", "Base: 500.00"),
                ("itbis_18", "90.00", "Imp. 18: 90.00"),
                ("total", "590.00", "Neto a cobrar: 590.00"),
            ],
        )
        for text in ("500.00", "Imp. 18: 90.00", "Neto a cobrar: 590.00", "Total"):
            self.assertIn(text, wizard.result_html)

        self.as_user(reading).action_read_again()
        current = self.current(reading)
        self.assertEqual(current["taxable_18"], ("500.00", "layout", "high"))
        self.assertEqual(current["itbis_18"], ("90.00", "layout", "high"))
        self.assertEqual(current["total"], ("590.00", "layout", "high"))
        self.assertEqual(current["supplier_rnc"], (ODD_RNC, "layout", "high"))
        self.assertEqual(
            self.values(reading)["total"].detail,
            "Plantilla «Servicios Raros», regla de Total",
        )
        # The text still gave the supplier's RNC: kept as an alternative.
        self.assertEqual(
            [
                (alternative["value"], alternative["source"])
                for alternative in self.values(reading)["supplier_rnc"].alternatives
            ],
            [(ODD_RNC, "text")],
        )

        with self.assertRaises(ValidationError) as caught:
            layout.with_context(lang="es_DO").with_user(self.marta).write(
                {"rule_ids": [Command.create({"key": "total", "expression": "(a)(b)"})]}
            )
        self.assertEqual(
            caught.exception.args[0],
            "La regla de Total debe ser una expresión regular válida con exactamente "
            "un grupo (máximo 500 caracteres).",
        )

    def test_r28_expressions(self):
        """R28: each expression compiles, has exactly one group and at most
        500 characters."""
        layout = self.make_layout(rules=[])
        for expression in ("(", "Total", "(a)(b)", "(" + "a" * 500 + ")"):
            with self.subTest(expression), self.assertRaises(ValidationError):
                layout.with_user(self.marta).write(
                    {
                        "rule_ids": [
                            Command.create({"key": "total", "expression": expression})
                        ]
                    }
                )
        layout.with_user(self.marta).write(
            {
                "rule_ids": [
                    Command.create(
                        {"key": "total", "expression": r"(?:Neto|Total):\s*([\d.,]+)"}
                    )
                ]
            }
        )
        self.assertEqual(len(layout.rule_ids), 1)

    def test_r4_layout_rights(self):
        """R4: invoicing users read layouts; only managers change them."""
        layout = self.make_layout()
        self.assertEqual(layout.with_user(self.luis).name, "Servicios Raros")
        with self.assertRaises(AccessError):
            self.env["l10n_do_bill.layout"].with_user(self.luis).create(
                {"name": "Otra", "partner_id": self.odd_supplier.id}
            )
        with self.assertRaises(AccessError):
            layout.with_user(self.luis).write({"name": "Otra"})
        with self.assertRaises(AccessError):
            layout.rule_ids[:1].with_user(self.luis).write({"expression": "(x)"})

    def test_r29_which_layout(self):
        """R29: company before all companies, then the most recently changed;
        inactive layouts and other companies' layouts do not apply; the
        detection text applies a layout without the RNC."""
        other = self.setup_other_company(name="Otra Ficticia SRL")["company"]
        self.make_layout(
            "De todas", rules=[("total", r"Base:\s*([\d.,]+)")], company_id=False
        )
        older = self.make_layout(
            "Anterior", rules=[("total", r"Imp\. 18:\s*([\d.,]+)")]
        )
        newer = self.make_layout(
            "Reciente", rules=[("total", r"Neto a cobrar:\s*([\d.,]+)")]
        )
        self.env["l10n_do_bill.layout"].sudo().create(
            {
                "name": "De otra empresa",
                "partner_id": self.odd_supplier.id,
                "company_id": other.id,
                "rule_ids": [Command.create({"key": "total", "expression": r"(\d)"})],
            }
        )
        self.env.cr.execute(
            "UPDATE l10n_do_bill_layout SET write_date = now() - interval '1 day' "
            "WHERE id = %s",
            [older.id],
        )
        reading, _bill = self.upload("ODD")
        self.assertEqual(self.current(reading)["total"][:2], ("590.00", "layout"))
        self.assertIn("Reciente", self.values(reading)["total"].detail)

        newer.with_user(self.marta).active = False
        self.as_user(reading).action_read_again()
        self.assertEqual(self.current(reading)["total"][:2], ("90.00", "layout"))
        (older | newer).with_user(self.marta).write({"active": False})
        self.as_user(reading).action_read_again()
        self.assertEqual(self.current(reading)["total"][:2], ("500.00", "layout"))

        # The detection text, for a supplier whose RNC the text does not give.
        self.make_layout(
            "Por texto",
            rules=[("total", r"Total a pagar: RD\$ ([\d.,]+)")],
            partner_id=self.supplier.id,
            detection_text="FACTURA DE CREDITO FISCAL",
        )
        reading, _bill = self.upload_lines(
            ["FACTURA DE CRÉDITO FISCAL", "Total a pagar: RD$ 3,950.00"]
        )
        current = self.current(reading)
        self.assertEqual(current["total"][:2], ("3950.00", "layout"))
        self.assertEqual(current["supplier_rnc"], (SUPPLIER_RNC, "layout", "high"))

    def test_r29_several_matches_and_kind(self):
        """R29: an expression that matches more than once gives medium; the
        layout's default kind of purchase is a layout value."""
        self.make_layout(
            rules=[("total", r"(\d+\.\d\d)")],
            purchase_kind="goods",
        )
        reading, _bill = self.upload("ODD")
        current = self.current(reading)
        self.assertEqual(current["total"], ("500.00", "layout", "medium"))
        self.assertEqual(current["purchase_kind"], ("goods", "layout", "high"))

    def test_r29_formats(self):
        """R28: dates in the rule's format, amounts with the rule's decimal
        separator."""
        layout = self.make_layout(rules=[])
        layout.with_user(self.marta).write(
            {
                "rule_ids": [
                    Command.create(
                        {
                            "key": "invoice_date",
                            "expression": r"Emitida (\S+)",
                            "date_format": "dd.mm.yyyy",
                        }
                    ),
                    Command.create(
                        {
                            "key": "total",
                            "expression": r"Neto: ([\d.,]+)",
                            "decimal_separator": ",",
                        }
                    ),
                ]
            }
        )
        reading, _bill = self.upload_lines(
            [
                "Servicios Raros SRL",
                "RNC 1-99-00905-3",
                "Emitida 15.01.2027",
                "Neto: 1.500,00",
            ]
        )
        current = self.current(reading)
        self.assertEqual(current["invoice_date"][:2], ("2027-01-15", "layout"))
        self.assertEqual(current["total"][:2], ("1500.00", "layout"))

    def test_r29_rule_failed(self):
        """A value a rule cannot read gives layout_rule_failed; the other
        rules and the text still give their values."""
        layout = self.make_layout()
        layout.with_user(self.marta).write(
            {
                "rule_ids": [
                    Command.create(
                        {
                            "key": "invoice_date",
                            "expression": r"Base:\s*(\S+)",
                            "date_format": "dd/mm/yyyy",
                        }
                    )
                ]
            }
        )
        reading, _bill = self.upload("ODD")
        current = self.current(reading)
        self.assertEqual(current["total"][:2], ("590.00", "layout"))
        self.assertNotIn("invoice_date", current)
        check = self.open_checks(reading)["layout_rule_failed"]
        self.assertEqual(check.severity, "warning")
        self.assertEqual(
            check.message,
            "Falló la regla de Fecha de emisión de la plantilla «Servicios Raros»: "
            "«500.00» no es un valor válido para este campo.",
        )
