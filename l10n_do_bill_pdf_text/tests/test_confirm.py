"""Confirmation and posting (R46-R49, R13) and acceptance tests 2, 3, 4, 8
and 27: every way a bill can be posted is tried on a read bill."""

from datetime import date

from odoo import Command
from odoo.exceptions import UserError, ValidationError
from odoo.tests import tagged

from .common import SUPPLIER_RNC
from .test_bill import BillCommon

NOT_CONFIRMED = "Confirme los valores leídos del documento antes de contabilizar."
P3_NAME = "Registro de la verificación de validez en la DGII (NCF serie B y anteriores)"
NEEDS_CHECK = (
    "Registre una verificación válida de este comprobante en la página de la DGII "
    "antes de contabilizar."
)
EXPIRED = (
    "El NCF se emitió después del vencimiento de su secuencia; la empresa no "
    "contabiliza esos comprobantes."
)


@tagged("post_install_l10n", "post_install", "-at_install")
class TestConfirm(BillCommon):
    def test_02_confirm_and_post(self):
        """Test 2."""
        reading, bill = self.upload("B01")
        # R47: the message names each cause, the missing confirmation first.
        self.assertEqual(
            self.post_error(bill).splitlines(),
            [
                NOT_CONFIRMED,
                f"Elija la configuración «{P3_NAME}» antes de contabilizar.",
            ],
        )
        self.assertIsNone(self.confirm(bill))
        self.assertEqual(reading.state, "confirmed")
        self.assertEqual(
            {value.state for value in reading.value_ids if value.value},
            {"confirmed"},
        )
        self.assertEqual(
            self.post_error(bill),
            f"Elija la configuración «{P3_NAME}» antes de contabilizar.",
        )
        self.set_setting("l10n_do_bill_p3_check_record", "required")
        log = self.env["l10n_do_bill.setting_log"].search(
            [("company_id", "=", self.company.id), ("setting", "=", "p3_check_record")]
        )
        self.assertEqual(len(log), 1)
        self.assertFalse(log.old_value)
        self.assertEqual(log.new_value, "required")
        self.assertEqual(log.user_id, self.marta)
        self.assertTrue(log.create_date)
        self.assertEqual(self.post_error(bill), NEEDS_CHECK)
        self.record_check(bill, "valid")
        self.post_bill(bill)
        self.assertEqual(bill.state, "posted")
        report = self.env["l10n_do_dgii.report"].create(
            {"company_id": self.company.id, "format": "606", "period": "202701"}
        )
        report.action_generate()
        row = report.line_ids.filtered(lambda line: line.move_id == bill)
        self.assertEqual(row.ncf, "B0100000123")
        self.assertEqual(float(row.f606_11), 450.0)

        self.set_setting("l10n_do_bill_p3_check_record", "not_recorded")
        _reading, bill = self.upload("B01-124")
        self.confirm(bill)
        self.post_bill(bill)
        self.assertEqual(bill.state, "posted")

    def test_03_edits(self):
        """Test 3."""
        reading, bill = self.upload("B01")
        self.as_user(bill).write({"invoice_date": "2027-01-16"})
        value = self.values(reading)["invoice_date"]
        self.assertEqual(value.value, "2027-01-16")
        self.assertEqual(value.state, "edited")
        self.assertEqual(value.source, "user")
        self.assertIn("Luis Cuentas", value.detail)

        exempt = self.values(reading)["exempt"]
        self.as_user(exempt).write({"edit_value": "900.00"})
        self.assertEqual(
            [line[1] for line in self.lines(bill)],
            [2500.0, 900.0],
        )
        self.assertEqual(
            self.open_checks(reading)["total_mismatch"].message,
            "Los montos suman 3,850.00, pero el total del documento es 3,950.00.",
        )
        self.assertFalse(bill.l10n_do_bill_lines_changed)

        line = bill.invoice_line_ids.sorted("sequence")[0]
        other_account = self.env["account.account"].search(
            [
                ("company_ids", "in", self.company.ids),
                ("account_type", "=", "expense"),
                ("id", "!=", line.account_id.id),
            ],
            limit=1,
        )
        self.as_user(bill).write(
            {
                "invoice_line_ids": [
                    Command.update(line.id, {"account_id": other_account.id})
                ]
            }
        )
        self.assertTrue(bill.l10n_do_bill_lines_changed)
        self.as_user(exempt).write({"edit_value": "1,000.00"})
        self.assertEqual([line[1] for line in self.lines(bill)], [2500.0, 900.0])
        self.assertNotIn("total_mismatch", self.open_checks(reading))
        self.assertIn("bill_differs", self.open_checks(reading))

        self.as_user(bill).action_l10n_do_bill_rebuild_lines()
        self.assertEqual([line[1] for line in self.lines(bill)], [2500.0, 1000.0])
        self.assertFalse(bill.l10n_do_bill_lines_changed)
        self.assertNotIn("bill_differs", self.open_checks(reading))

    def test_r46_value_edits(self):
        """R46.3: a value that is not a value of its type is refused; an edit
        on the tab shows the user and time; confirming one value."""
        reading, bill = self.upload("B01")
        value = self.values(reading)["invoice_date"]
        with self.assertRaises(UserError):
            self.as_user(value).write({"edit_value": "32/01/2027"})
        self.as_user(value).write({"edit_value": "14/01/2027"})
        self.assertEqual(bill.invoice_date, date(2027, 1, 14))
        self.assertEqual(value.changed_by_id, self.luis)
        self.assertTrue(value.changed_at)
        total = self.values(reading)["total"]
        self.as_user(total).action_confirm()
        self.assertEqual(total.state, "confirmed")
        self.assertEqual(reading.state, "to_review")
        self.as_user(self.values(reading)["fiscal_number"]).write(
            {"edit_value": "b01-00000124"}
        )
        self.assertEqual(bill.l10n_do_dgii_fiscal_number, "B0100000124")
        self.assertEqual(bill.ref, "B0100000124")
        self.as_user(bill).write({"ref": "B0100000125"})
        self.assertEqual(self.values(reading)["fiscal_number"].value, "B0100000125")

    def test_04_tax_does_not_add_up(self):
        """Test 4."""
        reading, bill = self.upload("B01-ITBIS")
        checks = self.open_checks(reading)
        self.assertEqual(
            checks["itbis_mismatch"].message,
            "ITBIS al 18 %: el documento dice 460.00; el 18 % de 2,500.00 es 450.00.",
        )
        differs = checks["bill_differs"].message
        self.assertTrue(differs.startswith("La factura no coincide con el documento:"))
        self.assertIn("Impuestos: factura 450.00, documento 460.00", differs)
        self.assertIn("Total: factura 3,950.00, documento 3,960.00", differs)
        with self.assertRaises(UserError) as caught:
            self.confirm(bill)
        self.assertIn(checks["itbis_mismatch"].message, caught.exception.args[0])
        self.assertIn(differs, caught.exception.args[0])
        self.as_user(self.values(reading)["itbis_18"]).write({"edit_value": "450.00"})
        self.as_user(self.values(reading)["total"]).write({"edit_value": "3,950.00"})
        checks = self.open_checks(reading)
        self.assertNotIn("itbis_mismatch", checks)
        self.assertNotIn("bill_differs", checks)
        closed = reading.check_ids.filtered(lambda c: c.code == "itbis_mismatch")
        self.assertFalse(closed.is_open)
        self.assertEqual(closed.closed_by_id, self.luis)

        # B01-TOTAL has the same supplier and NCF (R56: one bill per document).
        bill.unlink()
        reading, bill = self.upload("B01-TOTAL")
        self.assertEqual(
            self.open_checks(reading)["total_mismatch"].message,
            "Los montos suman 3,950.00, pero el total del documento es 3,905.00.",
        )

    def test_r46_edits_saved_from_the_form(self):
        """R46.3, R46.5: the bill form saves value edits through the bill;
        two amounts edited in one save rebuild the lines and close both
        errors of test 4."""
        reading, bill = self.upload("B01-ITBIS")
        values = self.values(reading)
        self.as_user(bill).write(
            {
                "l10n_do_bill_value_ids": [
                    Command.update(values["itbis_18"].id, {"edit_value": "450.00"}),
                    Command.update(values["total"].id, {"edit_value": "3,950.00"}),
                ]
            }
        )
        checks = self.open_checks(reading)
        self.assertNotIn("itbis_mismatch", checks)
        self.assertNotIn("bill_differs", checks)
        self.assertEqual(bill.amount_tax, 450.0)
        self.assertEqual(bill.amount_total, 3950.0)
        self.assertFalse(bill.l10n_do_bill_lines_changed)

    def test_08_expired_sequence(self):
        """Test 8."""
        reading, bill = self.upload("B01-EXPIRED")
        checks = self.open_checks(reading)
        self.assertEqual(
            checks["ncf_expired"].message,
            "El NCF se emitió el 15/01/2027, después del vencimiento de su secuencia "
            "el 31/12/2026.",
        )
        self.assertEqual(checks["ncf_expired"].severity, "error")
        self.assertIn("setting_needed", checks)
        with self.assertRaises(UserError):
            self.confirm(bill)

        self.set_setting("l10n_do_bill_p2_expired", "warn")
        checks = self.open_checks(reading)
        self.assertEqual(checks["ncf_expired"].severity, "warning")
        self.assertNotIn("setting_needed", checks)
        self.set_setting("l10n_do_bill_p3_check_record", "not_recorded")
        wizard = self.confirm(bill)
        self.assertIn(checks["ncf_expired"].message, wizard.warnings_html)
        self.assertEqual(reading.state, "confirmed")
        self.assertEqual(reading.acknowledged_by_id, self.luis)
        self.assertTrue(reading.acknowledged_at)
        self.assertEqual(reading.acknowledged_codes, "ncf_expired")
        self.post_bill(bill)
        self.assertEqual(bill.state, "posted")

        self.set_setting("l10n_do_bill_p2_expired", "block")
        reading, bill = self.upload_lines(
            [
                line.replace("B0100000123", "B0100000130")
                for line in self.fixture_lines("B01-EXPIRED")
            ]
        )
        self.assertEqual(self.open_checks(reading)["ncf_expired"].severity, "error")
        self.assertIn(EXPIRED, self.post_error(bill))

        reading, _bill = self.upload("B02-OLD")
        self.assertNotIn("ncf_expired", self.open_checks(reading))

    def test_r46_4_back_to_review(self):
        """R46.4: an edit that opens an error puts a confirmed reading back to
        review."""
        reading, bill = self.upload("B01")
        self.confirm(bill)
        self.assertEqual(reading.state, "confirmed")
        self.as_user(self.values(reading)["itbis_18"]).write({"edit_value": "500.00"})
        self.assertEqual(reading.state, "to_review")
        self.assertIn("itbis_mismatch", self.open_checks(reading))

    def test_r48_every_way_to_post(self):
        """R48: an unconfirmed read bill is not posted by the button, by the
        bulk posting wizard, by a direct _post, or by the scheduled action;
        it cannot be set to post automatically."""
        _reading, bill = self.upload("B01")
        _reading2, bill2 = self.upload("B01-124")
        self.set_setting("l10n_do_bill_p3_check_record", "not_recorded")
        with self.assertRaises(UserError):
            self.as_user(bill | bill2).action_post()
        wizard = (
            self.env["validate.account.move"]
            .with_user(self.luis)
            .with_context(active_model="account.move", active_ids=(bill | bill2).ids)
            .create({"force_post": True})
        )
        with self.assertRaises(UserError):
            wizard.validate_move()
        for soft in (False, True):
            with self.assertRaises(UserError):
                bill._post(soft=soft)
        with self.assertRaises(ValidationError):
            bill.write({"auto_post": "at_date"})
        self.env.cr.execute(
            "UPDATE account_move SET auto_post = 'at_date', date = '2027-01-15' "
            "WHERE id IN %s",
            [tuple((bill | bill2).ids)],
        )
        self.env.invalidate_all()
        # The scheduled action commits: run it the way Community's own tests
        # do, in registry test mode.
        cron = self.env.ref("account.ir_cron_auto_post_draft_entry")
        with self.enter_registry_test_mode():
            cron.sudo().method_direct_trigger()
        self.env.invalidate_all()
        self.assertEqual((bill | bill2).mapped("state"), ["draft", "draft"])
        self.assertEqual((bill | bill2).mapped("auto_post"), ["no", "no"])
        self.assertEqual((bill | bill2).mapped("state"), ["draft", "draft"])
        # Once confirmed, a person's Post works, also for both at once.
        self.confirm(bill)
        self.confirm(bill2)
        self.as_user(bill | bill2).action_post()
        self.assertEqual((bill | bill2).mapped("state"), ["posted", "posted"])

    def test_27_auto_post(self):
        """Test 27."""
        self.company.autopost_bills = True
        self.supplier.autopost_bills = "always"
        reading, bill = self.upload("B01")
        self.assertEqual(bill.state, "draft")
        self.assertEqual(reading.state, "to_review")
        self.assertIn(
            "Se omitió la contabilización automática: una factura leída de un "
            "documento solo la contabiliza una persona.",
            self.notes(bill),
        )

    def test_r47_partner_edit_is_a_value_edit(self):
        """R46.3: the partner set on the bill is the supplier RNC value."""
        reading, bill = self.upload("B01-DIGIT")
        self.as_user(bill).write({"partner_id": self.supplier.id})
        value = self.values(reading)["supplier_rnc"]
        self.assertEqual((value.value, value.state), (SUPPLIER_RNC, "edited"))
        self.assertNotIn("supplier_not_found", self.open_checks(reading))
